"""按源文件及原页核对对象树、制作包槽位和指定跨套组件。"""
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image
from pptx import Presentation
from pptx.oxml.ns import qn

from pptflow.agent import components
from pptflow.agent.native_art import BLUE_GOLD, inventory as native_art
from pptflow.contracts import contained
from pptflow.office_bridge import walk_native_shapes
from pptflow.template_library import bind_local_foreground, catalog, manifests, pack_folder

def compact(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':'))


def check(condition,message):
    if not condition:
        raise ValueError(message)


def available_packs(decks):
    live = {p['id'] for p in catalog()['templates'] if p['productionReady'] and
            p['sourceKind']=='native-adapted' and 'codex' in p.get('supportedDrivers',[])}
    by_hash, selected = defaultdict(list), []
    for pack in manifests():
        if pack['id'] not in live:
            continue
        proof = pack['provenance']
        source = proof.get('sourceOriginalSha256') or proof.get('sourceSha256')
        if source not in decks:
            continue
        file = contained(pack_folder(pack['id']),pack['nativePptx'])
        data = file.read_bytes()
        check(proof.get('originalUnmodified') and sha256(data).hexdigest()==proof['sourceSha256']
              and pack['adaptation'].get('sourceSha256',proof['sourceSha256'])==proof['sourceSha256'],
              f"原版包哈希不符 {pack['id']}")
        if 'sourceOriginalSha256' not in proof:
            by_hash[source].append(pack['id'])
            decks[source].setdefault('pack_title',pack['title'])
        selected.append((source,bind_local_foreground(pack,data),data))
    return by_hash,selected


def _inventory(db,catalog_db,snapshot,decks):
    for row in catalog_db.execute("""
        SELECT a.resource_id,a.source_sha256,a.source_bytes,a.slide_count,a.width_pt,a.height_pt,
               p.page,p.slide_id,p.profile_json
        FROM native_adaptation_profiles a JOIN native_adaptation_pages p USING(snapshot,resource_id)
        WHERE a.snapshot=? AND a.status='inventory-ready'""",(snapshot,)):
        rid,src,size,n,w,h,p,slide_id,raw = row
        deck = decks.get(src)
        if not deck:
            continue
        known = db.execute('SELECT primary_rid FROM sources WHERE rid=? AND source_hash=?',(rid,src)).fetchone()
        check(known and known[0]==deck['rid'] and size==deck['source_bytes'] and n==deck['count']
              and 1<=p<=n and deck['slide_ids'][p-1]==slide_id, f'原生清单来源或页标识不符 {rid} / {p}')
        data = json.loads(raw)
        check(data['page']==p and data['slideId']==slide_id, '原生页内容不符')
        data.update(canvasPt=[w,h],paths='shape-index',sourceHash=src)
        db.execute('INSERT INTO native_pages VALUES(?,?,?,?,?)',
                   (deck['rid'],p,'inventory',slide_id,compact(data)))


def _objects(slide):
    rows = []
    for shape, path, _, box in walk_native_shapes(slide.shapes):
        fonts,sizes = set(),set()
        if shape.has_text_frame:
            for paragraph in shape.text_frame.paragraphs:
                for run in paragraph.runs:
                    if run.font.name:
                        fonts.add(run.font.name)
                    if run.font.size:
                        sizes.add(run.font.size.pt)
        rows.append(dict(shapeId=shape.shape_id,path='/'.join(map(str,path)),
                         name=shape.name,kind=str(shape.shape_type).split(' ')[0],
                         boxPt=[round(x,3) for x in box] if box else None,
                         hasText=bool(shape.has_text_frame and shape.text.strip()),
                         hasPicture=bool(shape._element.xpath('.//a:blip')),
                         hasChart=shape.has_chart,hasTable=shape.has_table,fonts=sorted(fonts),
                         explicitSizesPt=sorted(sizes)))
    return rows


def _native_previews(db,catalog_db,snapshot,decks):
    base = Path(catalog_db.execute('PRAGMA database_list').fetchone()[2]).parent/'native-previews'
    for rid,src,p,identifier,digest,w,h,raw in catalog_db.execute("""
            SELECT s.resource_id,f.source_sha256,v.page,p.slide_id,v.hash,v.width,v.height,v.evidence
            FROM family_sources s JOIN deck_families f USING(family_id)
            JOIN visual_assets v USING(family_id) JOIN deck_pages p USING(family_id,page)
            WHERE s.snapshot=? AND v.kind='powerpoint'""",(snapshot,)):
        if src not in decks:
            continue
        deck = decks[src]
        row = db.execute('SELECT primary_rid FROM sources WHERE rid=? AND source_hash=?',(rid,src)).fetchone()
        evidence = json.loads(raw)
        check(row and row[0]==deck['rid'] and 1<=p<=deck['count'] and
              deck['slide_ids'][p-1]==identifier==evidence['slideId'] and evidence['page']==p
              and evidence['renderer']=='PowerPoint','原生导图与原件或原页标识不符')
        path = contained(base,digest+'.png')
        data = path.read_bytes()
        check(sha256(data).hexdigest()==digest,'原生导图内容不符')
        with Image.open(BytesIO(data)) as image:
            check(image.format=='PNG' and image.size==(w,h),'原生导图规格不符')
            image.verify()
        db.execute('INSERT INTO native_previews VALUES(?,?,?,?,?,?,?)',(deck['rid'],p,rid,digest,w,h,raw))


def _register_slots(db,deck,pack,slide,objects,profile,p):
    roles = {int(k):v for k,v in profile.get('textRoles',{}).items()}
    for override in profile.get('textBoxOverrides',[]):
        roles.setdefault(override['shapeId'],override.get('name','text'))
    actions = {}
    for row in profile.get('foregroundText',[]):
        ident = row['shapeId']
        path = '/'.join(map(str,[*row['groupPath'],ident]))
        check(any(o['path']==path and o['hasText'] for o in objects) and
              row['action'] in ('rewrite','rewrite-or-clear','clear'),f'前景文字路径或权限不符 {p} / {path}')
        roles[ident] = row['role']
        actions[ident] = row['action']
    pictures = {int(v['shapeId']) for v in profile.get('pictureSlots',[])}
    replaceable = set(profile.get('replaceableShapeIds',[]))
    check(replaceable.issubset({s.shape_id for s in slide.shapes}) and
          not replaceable.intersection(profile.get('protectedTopLevelShapeIds',[])),
          f"可替换对象与受保护对象冲突或已变化 {pack['id']} / {p}")
    selected = [o for o in objects if o['shapeId'] in roles or o['shapeId'] in pictures]
    ids = [o['shapeId'] for o in selected]
    check(len(ids)==len(roles)+len(pictures) and set(ids)==set(roles)|pictures and ids and
          all(o['boxPt'] and (o['hasText'] if o['shapeId'] in roles else o['hasPicture'])
              for o in selected),f"适配槽位失配 {pack['id']} 第 {p} 页")
    proof = pack['provenance']
    detail = dict(profile=profile,slots=[dict(o,slotRole=roles.get(o['shapeId'],'picture'),
                  action=actions.get(o['shapeId'],'picture' if o['shapeId'] in pictures else 'rewrite'))
                  for o in selected],
                  packageSlideId=slide.slide_id,slidePart=str(slide.part.partname),
                  packageHash=proof['sourceSha256'],originalSlideId=deck['slide_ids'][p-1],
                  operations=(['text'] if roles else [])+(['picture'] if pictures else [])+
                             (['contentBox'] if profile.get('contentBox') else []))
    if any(action=='clear' for action in actions.values()):
        detail['operations'].append('clear')
    content = profile.get('nativeContentSlot')
    if content:
        matches = [o for o in objects if o['shapeId']==content['shapeId'] and
                   (o['hasChart'] if content['sourceKind']=='chart' else o['hasTable'])]
        check(len(matches)==1 and matches[0]['boxPt'],f'原生内容对象不符 {p}')
        detail['slots'].append(dict(matches[0],slotRole=content['sourceKind'],action='nativeContent'))
        detail['operations'].extend(content['allowedOutputs'])
    if profile.get('narrativeSlot'):
        binding = dict(profile['narrativeSlot'],sourceSha256=proof['sourceSha256'],sourceSlide=p)
        art = native_art(pack,dict(sourceSlide=p,narrativeBinding=binding))
        if art:
            for group in art['groups']:
                check(all(any(o['path'].startswith(str(group['groupId'])+'/') and o['shapeId']==i
                              for o in objects) for i in group['fixed']),f'受保护的前景组合不符 {p}')
            for optional in art['optional']:
                check(all(any(o['shapeId']==i for o in objects) for i in optional['shapeIds']),
                      f'可隐藏的前景对象不符 {p}')
            detail['artwork'] = art
            detail['operations'].append('keep-hide')
    db.execute('INSERT INTO modules VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
               (deck['rid'],p,pack['id'],pack['revision'],profile['sourceSlide'],'declared-slots',
                proof.get('sourceOriginalSha256',proof['sourceSha256']),profile['role'],
                compact(profile.get('contentBox')),'same-family-only',None,compact(detail)))
    db.executemany('INSERT INTO slots VALUES(?,?,?,?,?,?,?,?)',
                   [(pack['id'],profile['sourceSlide'],'declared-slots',o['path'],o['shapeId'],
                     o['slotRole'],o['action'] if o['action'] in ('clear','picture','nativeContent') else 'text',
                     compact(o['boxPt']))
                    for o in detail['slots']])


def _register_groups(db,decks,pack,raw):
    if components.SOURCE not in decks or BLUE_GOLD not in decks:
        return
    target_profile = db.execute("""SELECT declaration FROM modules WHERE source_hash=? AND page=6
                                   AND pack_id='blue-gold-sail'""",(BLUE_GOLD,)).fetchone()
    if not target_profile:
        return
    slot = json.loads(target_profile[0])['profile'].get('narrativeSlot',{})
    if slot.get('kind')!='decision-requests' or len(slot.get('groups',[]))!=3:
        return
    from lxml import etree as ET
    with ZipFile(BytesIO(raw)) as archive:
        for key,rule in components.CATALOG.items():
            p = rule['page']
            blob = archive.read(f'ppt/slides/slide{p}.xml')
            check(sha256(blob).hexdigest()==rule['digest'],f'供体页面已变化 {key}')
            xml = ET.fromstring(blob)
            profile = next(d for d in pack['adaptation']['pages'] if d['sourceSlide']==p)
            check(profile.get('relation')=='parallel' and len(profile['pairs'])==len(rule['groups']),
                  f'供体内容关系不符 {key}')
            paths = []
            for group in rule['groups']:
                nodes = [node for node in xml.iter(qn('p:grpSp'))
                         if node.find(qn('p:nvGrpSpPr')+'/'+qn('p:cNvPr')).get('id')==str(group)]
                check(len(nodes)==1 and not any(k.startswith('{'+qn('r:id')[1:].split('}')[0]+'}')
                      for el in nodes[0].iter() for k in el.attrib), f'供体组或外部依赖不符 {key}')
                paths.append([group,[int(node.get('id')) for node in nodes[0].iter(qn('p:cNvPr'))]])
            target = dict(pack='blue-gold-sail',source=BLUE_GOLD,page=6,relation='parallel',
                          demand='decision-requests',groups=len(paths))
            detail = dict(layout=rule['layout'],groups=paths,xmlSha256=rule['digest'],
                          operations=['declared-groups'],palette='inherit-target')
            db.execute('INSERT INTO modules VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                       (decks[components.SOURCE]['rid'],p,pack['id'],pack['revision'],p,key,
                        components.SOURCE,rule['layout'],compact(rule['groups']),'independent',
                        compact(target),compact(detail)))


def _page_record(ppt,slide,source,page,objects):
    layout = slide.slide_layout
    return dict(sourceHash=source,paths='shape-id',slideId=slide.slide_id,page=page,
                canvasPt=[ppt.slide_width.pt,ppt.slide_height.pt],objects=objects,
                slidePart=str(slide.part.partname),layout=str(layout.part.partname),
                master=str(layout.slide_master.part.partname))


def _packs(db,decks,selected):
    for src,pack,data in selected:
        deck = decks[src]
        proof = pack['provenance']
        extracted = 'sourceOriginalSha256' in proof
        ppt = Presentation(BytesIO(data))
        if extracted:
            parent = proof.get('sourcePack','')
            check(len(ppt.slides)==1 and any(s==src and f"{m['id']}@{m['revision']}"==parent
                  and m['provenance']['sourceSha256']==src for s,m,_ in selected),
                  '独立单页缺少来源包或原页依据')
        else:
            check(deck['slide_ids']==[s.slide_id for s in ppt.slides],f"制作包原页顺序不符 {pack['id']}")
        profiles = {item['sourceSlide']:item for item in pack['adaptation']['pages']}
        check(len(profiles)==len(pack['adaptation']['pages']) and all(1<=p<=len(ppt.slides) for p in profiles),
              '适配页号不唯一或超界')
        for index,slide in enumerate(ppt.slides,1):
            p = proof['sourceOriginalSlide'] if extracted else index
            objects = _objects(slide)
            if not extracted:
                info = _page_record(ppt,slide,src,p,objects)
                db.execute('INSERT OR REPLACE INTO native_pages VALUES(?,?,?,?,?)',
                           (deck['rid'],p,'pptx',slide.slide_id,compact(info)))
            if index in profiles:
                profile = profiles[index]
                check(profile.get('sourceOriginalSlide',p)==p, '提取包原页号不符')
                _register_slots(db,deck,pack,slide,objects,profile,p)
    for src,pack,data in selected:
        if src==components.SOURCE and pack['id']==components.FAMILY:
            _register_groups(db,decks,pack,data)


def _save_objects(db,rid,p,objects):
    db.executemany('INSERT INTO native_objects VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   [(rid,p,o['path'],o['shapeId'],o['name'],o['kind'],compact(o.get('boxPt')),
                     compact(o.get('fonts',[])),compact(o.get('explicitSizesPt')),
                     o['hasText'],o['hasPicture'],o['hasChart'],o['hasTable']) for o in objects])


def _index(db,source=None):
    query = 'SELECT rid,page,data FROM native_pages'
    args = ()
    if source:
        query += ' WHERE rid=?'
        args = (source,)
    for rid,p,raw in db.execute(query,args):
        _save_objects(db,rid,p,json.loads(raw)['objects'])
    where = ' WHERE rid=?' if source else ''
    db.execute("""UPDATE pages SET
        native=(rid,page) IN (SELECT rid,page FROM native_pages),
        ready=(rid,page) IN (SELECT rid,page FROM modules WHERE dependency='same-family-only'),
        component=(rid,page) IN (SELECT rid,page FROM modules WHERE dependency='independent')"""+where,args)


def ingest(db,catalog_db,snapshot,decks,selected,previous=None):
    _inventory(db,catalog_db,snapshot,decks)
    _native_previews(db,catalog_db,snapshot,decks)
    _packs(db,decks,selected)
    if previous is not None:
        for rid,p,slide_id,raw in previous.execute(
                "SELECT rid,page,slide_id,data FROM native_pages WHERE kind='inspection'"):
            info = json.loads(raw)
            d = decks.get(info['sourceHash'])
            if (d and d['rid']==rid and 1<=p<=d['count'] and d['slide_ids'][p-1]==slide_id
                    and info['page']==p and info['slideId']==slide_id):
                db.execute('INSERT OR IGNORE INTO native_pages VALUES(?,?,?,?,?)',(rid,p,'inspection',slide_id,raw))
    _index(db)
    db.commit()


def attach_pack(rid,source,path,pack,config=None):
    """In one transaction, publish the actual declarations of the newly adapted Quark source."""
    from .resource_library import _open, WRITE_LOCK, update_counts
    proof = pack['provenance']
    check(pack['id']=='quark-'+rid[:16] and proof.get('originalUnmodified') and
          proof.get('sourceResourceId')==rid and proof['sourceSha256']==source and
          source==pack['adaptation']['sourceSha256'],'制作包不属于该保留原件。')
    with WRITE_LOCK, _open(config,True) as db,db:
        db.execute('BEGIN IMMEDIATE')
        row = db.execute("""SELECT pack_id,page_count FROM decks
                          WHERE rid=? AND source_hash=? AND kind='template'""",(rid,source)).fetchone()
        check(row,'制作包的原件与现有资源库不一致。')
        if row[0] and row[0]!=pack['id']:
            # Do not supersede a specialist pack, even when the original is identical.
            return False
        data = path.read_bytes()
        check(sha256(data).hexdigest()==source,'已取回的原件与登记版本不一致。')
        ids = [x for x, in db.execute('SELECT slide_id FROM pages WHERE rid=? ORDER BY page',(rid,))]
        check(len(ids)==row[1],'原件页码不完整。')
        db.execute('DELETE FROM slots WHERE pack_id=?',(pack['id'],))
        db.execute('DELETE FROM modules WHERE pack_id=?',(pack['id'],))
        db.execute('DELETE FROM native_objects WHERE rid=?',(rid,))
        _packs(db,{source:dict(rid=rid,count=row[1],slide_ids=ids)},
               [(source,bind_local_foreground(pack,data),data)])
        _index(db,rid)
        db.execute('UPDATE decks SET pack_id=?,pack_title=? WHERE rid=?',(pack['id'],pack['title'],rid))
        update_counts(db)
    return True


def inspect_page(config,code,page,source):
    """Only the selected native page is indexed. No image extraction and no inferred editing rights."""
    from .quark_runtime import read_component_source
    from .resource_library import _open, _resolve, WRITE_LOCK, update_counts
    from .resource_labels import metadata
    from zipfile import BadZipFile
    if not isinstance(code,str) or type(page)!=int or page<1 or not isinstance(source,str):
        raise ValueError('请选择一张已登记的原页。')
    with _open(config) as db:
        rid = _resolve(db,code)
        snapshot = metadata(db)['snapshot']
        row = db.execute("""SELECT p.native,p.slide_id,d.page_count FROM pages p JOIN decks d USING(rid)
                         WHERE p.rid=? AND p.page=? AND d.source_hash=? AND d.adaptable
                         AND d.kind IN ('collection','template') AND (NOT p.excluded OR p.asset_only)""",
                         (rid,page,source)).fetchone()
        check(row,'原件版本或页码不符，或该页不可按需读取。')
        if row[0]:
            return dict(reused=True,page=page)
    from .production_scope import local_folders
    from .runtime import read_json
    for folder in local_folders():
        cached=folder/'inspections'/source/f'{page}.json'
        if cached.is_file():
            info=read_json(cached)
            if (info.get('sourceHash'),info.get('slideId'),info.get('page'))==(source,row[1],page):
                return dict(reused=True,page=page,objects=len(info['objects']),localStructure=info)
    raw,notice = read_component_source(rid,source,snapshot)
    check(sha256(raw).hexdigest()==source,'当前原件与页面来源不同。')
    try:
        ppt = Presentation(BytesIO(raw))
        check(len(ppt.slides)==row[2],'原件页数发生变化。')
        slide = ppt.slides[page-1]
        check(slide.slide_id==row[1],'原生页标识与登记不符。')
        objects = _objects(slide)
        info = _page_record(ppt,slide,source,page,objects)
    except (BadZipFile,KeyError,IndexError) as exc:
        raise ValueError('指定的原生页面无法解析。') from exc
    from .production_scope import local_output
    local=local_output()
    if local:
        from .runtime import write_json
        write_json(local/'inspections'/source/f'{page}.json',info)
        return dict(reused=False,page=page,objects=len(objects),notice=notice,localStructure=info)
    with WRITE_LOCK,_open(config,True) as db,db:
        db.execute('BEGIN IMMEDIATE')
        current = db.execute("""SELECT native FROM pages JOIN decks USING(rid)
            WHERE rid=? AND page=? AND slide_id=? AND source_hash=?""",(rid,page,row[1],source)).fetchone()
        check(current and metadata(db)['snapshot']==snapshot,'原件已更新，请重新选择。')
        if current[0]:
            return dict(reused=True,page=page,notice=notice)
        db.execute('INSERT INTO native_pages VALUES(?,?,?,?,?)',(rid,page,'inspection',row[1],compact(info)))
        _save_objects(db,rid,page,objects)
        db.execute('UPDATE pages SET native=1 WHERE rid=? AND page=?',(rid,page))
        update_counts(db)
    return dict(reused=False,page=page,objects=len(objects),notice=notice)
