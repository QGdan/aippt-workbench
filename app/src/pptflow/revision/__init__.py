"""Apply explicit object patches to a new project revision, retaining the reviewed build."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from ..contracts import Project, RevisionPatch, Box, ClaimLedger, Asset, TextStyle, contained, load_project
from ..layouts import ELEMENT, LayoutCatalog, compose, check_capacity
from ..planning.evidence import resolve_ledger
from ..runtime import APP, read_json, write_json, sha256
from ..agent.mutation import project_write, commit_project, encoded
from hashlib import sha256 as hash_bytes


def fields(value, allowed, at):
    if not isinstance(value, dict) or not value or set(value) - set(allowed):
        raise ValueError(at + ': expected fields ' + ', '.join(allowed))
    return value


def prepare_revision(spec, patch, catalog=None):
    """Pure patch validation; shared datasets are the only supported shared mutation."""
    spec = Project.model_validate(spec).model_dump(mode='json')
    patch = RevisionPatch.model_validate(patch)
    if patch.baseRevision != spec['deck']['revision']:
        raise ValueError('Patch baseRevision does not match current project')
    result = deepcopy(spec)
    catalog = LayoutCatalog.model_validate(catalog or read_json(APP/'layouts/research-editorial.json'))
    compatible = catalog.themeRef == spec['deck']['themeRef'] and catalog.canvas.model_dump() == spec['deck']['canvas']
    if not compatible and any(op.op == 'replaceSlide' for op in patch.operations):
        raise ValueError('Revision catalog must match the current theme and canvas')
    slides = {s['slideId']: s for s in result['deck']['slides']}
    datasets = {d['datasetId']: d for d in result['datasets']}
    assets = {a['assetId']: a for a in result['assetManifest']['assets']}
    changes = []
    layout_ids = {}
    cascaded=set()
    for op in patch.operations:
        page = slides.get(op.slideId)
        element = next((e for e in (page or {}).get('elements', []) if e['id'] == op.elementId), None)
        if element is None and op.op=='removeElement' and (op.slideId,op.elementId) in cascaded:continue
        at = op.slideId + '/' + op.elementId
        if page is None or (element is None and op.op != 'addElement'):
            raise ValueError('Patch references unknown object: ' + at)
        if spec.get('officeSource'):
            chart_labels=op.op=='setStyle' and element['type']=='chart' and isinstance(op.value,dict) and set(op.value)=={'showValues'}
            if op.op in ('addElement','replaceAsset','replaceSlide','setOrder') or op.op=='setStyle' and element['type']!='text' and not chart_labels:
                raise ValueError('导入稿的新增、替换和复杂格式请在PowerPoint/WPS中完成后再导入；当前稿未改变')
            if op.op=='updateData' and element['type']=='table' and isinstance(op.value,dict) and (len(op.value.get('rows',[]))!=len(element['rows']) or any(len(r)!=len(element['rows'][0]) for r in op.value.get('rows',[]))):
                raise ValueError('导入稿的表格结构请在PowerPoint/WPS中调整后再导入；当前稿未改变')
        before = deepcopy(element)
        typography_changed=False
        affected = [op.slideId]
        if op.op == 'addElement':
            if element is not None or not isinstance(op.value, dict) or 'id' in op.value:
                raise ValueError(at + ': addElement requires an unused ID and element fields without an id')
            value=deepcopy(op.value)
            if value.get('type')=='chart' and 'dataset' in value:
                from ..contracts import Dataset
                data=Dataset.model_validate(value.pop('dataset')).model_dump(mode='json')
                if data['datasetId'] in datasets:raise ValueError('数据集ID已存在')
                datasets[data['datasetId']]=data;result['datasets'].append(data)
                value['dataRef']=data['datasetId']
            element = ELEMENT.validate_python({**value, 'id': op.elementId}).model_dump(mode='json')
            page['elements'].append(element)
        elif op.op == 'removeElement':
            if op.value != {}:
                raise ValueError(at + ': removeElement requires an empty value object')
            page['elements'].remove(element)
            for connected in list(page['elements']):
                if connected['type']=='connector' and op.elementId in (connected['sourceElementId'],connected['targetElementId']):
                    page['elements'].remove(connected);cascaded.add((op.slideId,connected['id']))
            element = None
        elif op.op == 'setText':
            if not isinstance(op.value, str) or element['type'] not in ('text', 'shape'):
                raise ValueError(at + ': setText requires text/shape and a string')
            element.update(text=op.value)
            if element['type'] == 'text': element['textFrom'] = None
            if element['id'] == 'headline' or before.get('textFrom') == 'headline':
                page['headline'] = op.value
                for other in page['elements']:
                    if other.get('textFrom') == 'headline': other['text'] = None
        elif op.op == 'setStyle':
            value=deepcopy(op.value)
            typography={'fontFamily','fontSize','color','bold','italic','underline','align'}
            if isinstance(value,dict) and element['type'] in ('text','shape') and typography.intersection(value):
                old_style=deepcopy(result['theme']['textStyles'][element['style']])
                style={**old_style,**{key:value.pop(key) for key in list(value) if key in typography}}
                name='edit_'+op.slideId+'_'+element['id']
                result['theme']['textStyles'][name]=TextStyle.model_validate(style).model_dump(mode='json')
                typography_changed=old_style!=result['theme']['textStyles'][name]
                value['style']=name
            allowed = {'text': ('style',), 'shape': ('style', 'fill', 'line'),
                       'connector': ('color', 'widthPt'), 'image': ('fit',),
                       'table': ('fontSize',), 'chart': ('chartType','showValues')}
            if isinstance(value,dict) and 'showValues' in value and type(value['showValues']) is not bool:raise ValueError(at + ': showValues must be a boolean')
            element.update(fields(value, allowed.get(element['type'], ()), at))
        elif op.op == 'setOrder':
            if not isinstance(op.value,dict) or set(op.value)!={'index'} or type(op.value['index']) is not int:
                raise ValueError('setOrder 需要整数 index')
            before={'index':page['elements'].index(element)}
            page['elements'].remove(element)
            page['elements'].insert(max(0,min(op.value['index'],len(page['elements']))),element)
        elif op.op == 'setBox':
            if 'boxPt' not in element: raise ValueError(at + ': bound connector geometry follows its nodes')
            delta = fields(op.value, ('x', 'y', 'w', 'h'), at)
            box = Box.model_validate({**element['boxPt'], **delta}).model_dump(mode='json')
            if element['type'] == 'table' and element.get('columnWidths'):
                ratio = box['w']/element['boxPt']['w']
                element['columnWidths'] = [v*ratio for v in element['columnWidths']]
            element['boxPt'] = box
        elif op.op == 'replaceAsset':
            if element['type'] not in ('image', 'svg'): raise ValueError(at + ': replaceAsset requires image/svg')
            value = {'assetRef': op.value} if isinstance(op.value, str) else fields(op.value, ('assetRef', 'conversionRef'), at)
            asset = assets.get(value.get('assetRef'))
            if not asset or asset['kind'] != element['type']: raise ValueError(at + ': asset kind mismatch or unknown asset')
            if element['type'] == 'image' and set(value) != {'assetRef'}: raise ValueError(at + ': image does not accept conversionRef')
            if element['type'] == 'svg' and 'conversionRef' not in value: raise ValueError(at + ': SVG requires a fixed conversionRef')
            element.update(value)
        elif op.op == 'updateData':
            if element['type'] == 'chart':
                data = datasets[element['dataRef']]
                before = deepcopy(data)
                data.update(fields(op.value, ('categories', 'series'), at))
                affected = [s['slideId'] for s in result['deck']['slides'] if any(e.get('dataRef') == element['dataRef'] for e in s['elements'])]
            elif element['type'] == 'table':
                element.update(fields(op.value, ('rows',), at))
            else: raise ValueError(at + ': updateData requires chart/table')
        else:
            value = fields(op.value, ('layoutId', 'slots'), at)
            if set(value) != {'layoutId', 'slots'}: raise ValueError(at + ': replaceSlide requires layoutId and slots')
            before = deepcopy(page)
            objects = {e['id']: e for e in page['elements']}
            def text(name):
                e = objects.get(name)
                if not e or e['type'] != 'text': raise ValueError(at + ': replacement requires existing ' + name)
                return e.get('text') or ''
            content = dict(catalogRef=f'{catalog.catalogId}@{catalog.revision}', slides=[dict(
                slideId=page['slideId'], headline=page['headline'], label=text('label'), footer=text('footer'),
                notes=page['notes'], claimIds=page['claimIds'], **value)])
            replacement = compose(result, content, result['theme'], catalog.model_dump(mode='json'))['deck']['slides'][0]
            index = next(i for i, s in enumerate(result['deck']['slides']) if s['slideId'] == op.slideId)
            next(e for e in replacement['elements'] if e['id'] == 'page')['text'] = f'{index+1:02d} / {len(slides):02d}'
            result['deck']['slides'][index] = replacement
            slides[op.slideId] = replacement
            page = replacement
            layout_ids[op.slideId] = value['layoutId']
        if op.op == 'updateData' and element['type'] == 'chart': after = deepcopy(datasets[element['dataRef']])
        elif op.op == 'replaceSlide': after = deepcopy(page)
        elif op.op=='setOrder':after={'index':page['elements'].index(element)}
        else: after = deepcopy(element)
        if before == after and not typography_changed: raise ValueError(at + ': operation makes no change')
        changes.append(dict(slideId=op.slideId, elementId=op.elementId, op=op.op, before=before, after=after, affectedSlides=affected))
    result['deck']['revision'] += 1
    result = Project.model_validate(result).model_dump(mode='json')
    # Numeric edits must remain consistent with already reviewed claim bindings and formulas.
    if not patch.manual:
        resolved = resolve_ledger(result, ClaimLedger.model_validate(result['ledger']))
        if resolved != spec['ledger']: raise ValueError('Patch would change the reviewed claim ledger; use ingest/plan for new evidence')
    elif any(op.op in ('setText','updateData','removeElement') for op in patch.operations):
        edited={op.slideId for op in patch.operations}
        claim_ids={claim for page in result['deck']['slides'] if page['slideId'] in edited for claim in page['claimIds']}
        for claim in result['ledger']['claims']:
            if claim['claimId'] in claim_ids and claim['status']=='verified':
                claim.update(status='unverified',reviewNote='人工编辑后未重新核对。')
    affected = [s['slideId'] for s in result['deck']['slides'] if any(s['slideId'] in c['affectedSlides'] for c in changes)]
    for page in result['deck']['slides']:
        if page['slideId'] not in affected: continue
        layout_id = layout_ids.get(page['slideId'], page.get('layoutId') or page['role'])
        layout = catalog.layouts.get(layout_id) if compatible else None
        if layout and not patch.manual:
            for e in page['elements']:
                if e['id'] in layout.slots: check_capacity(e, layout.slots[e['id']], datasets, page['slideId']+'/'+e['id'])
    for page, old in zip(result['deck']['slides'], spec['deck']['slides']):
        if page['slideId'] not in affected and page != old: raise ValueError('Non-target slide changed unexpectedly')
    return result, dict(schemaVersion=1, baseRevision=patch.baseRevision, revision=result['deck']['revision'],
                        affectedSlides=affected, changes=changes)


@project_write
def revise_project(project, patch_path, catalog_path=None, dry_run=False, *, new_assets=None):
    root = Path(project).resolve()
    spec = load_project(root).model_dump(mode='json')
    expected = sha256(root/'project.json')
    patch = read_json(patch_path)
    catalog = read_json(catalog_path or APP/'layouts/research-editorial.json')
    base=deepcopy(spec)
    added=[Asset.model_validate(a).model_dump(mode='json') for a in (new_assets or [])]
    base['assetManifest']['assets'].extend(added)
    candidate, receipt = prepare_revision(base, patch, catalog)
    if added: receipt['assetsAdded']=added
    for item in [*candidate['sources'], *candidate['assetManifest']['assets']]:
        file = contained(root, item['path'])
        if item.get('sha256') and sha256(file) != item['sha256'].lower(): raise ValueError('Resource hash mismatch: '+item['path'])
    for page in candidate['deck']['slides']:
        for e in page['elements']:
            if e.get('conversionRef'):
                ref = e['conversionRef']
                if sha256(contained(root, ref['path'])) != ref['sha256']: raise ValueError('SVG conversion hash mismatch')
    if dry_run: return dict(status='validated', published=False, **receipt)
    dest = root/'revisions'/f"{candidate['deck']['revision']:04d}"
    if dest.exists(): raise ValueError('Revision already exists: '+str(dest))
    if sha256(root/'project.json') != expected: raise ValueError('Project changed during revision; retry')
    documents = dict([('base-project.json', spec), ('project.json', candidate), ('patch.json', patch), ('layouts.json', catalog), ('changes.json', deepcopy(receipt))])
    receipt.update(createdAt=datetime.now(timezone.utc).isoformat(),files={name:hash_bytes(encoded(value)).hexdigest() for name,value in documents.items()},
                   implementationSha256=sha256(Path(__file__)))
    documents['revision.json'] = receipt
    result = dict(status='revised', published=True, revision=candidate['deck']['revision'], affectedSlides=receipt['affectedSlides'],receipt=str(dest/'revision.json'))
    commit_project(root, expected, candidate,
                   {str((dest/name).relative_to(root)):value for name,value in documents.items()}, result, update_manifest=True)
    return result
