"""Project-owned design packs; the upstream vendor and agent tools stay independent."""
from pathlib import Path
from functools import lru_cache
import base64,json,math,re
from hashlib import sha256
from .runtime import APP,read_json
from .contracts import contained
from .production_scope import local_folders

PACKS=APP/'template-packs'
PRIVATE_PACKS=APP.parent/'.aippt/template-packs'
RETIRED_ROOT=APP.parent/'archive/retired-svg-templates'
LEGACY={'presentation_core','editorial_bleed'}
RETIRED_SVG_PACKS=frozenset({'business-review','product-proposal','research-defense','editorial-story'})


def local_content_box(profile, canvas):
    """Return a declared in-bounds sub-rectangle, never the whole slide."""
    box = profile.get('contentBox')
    if not isinstance(box, (tuple, list)) or len(box) != 4:
        return None
    if not all(type(v) in (int, float) and math.isfinite(v) for v in box):
        return None
    x, y, w, h = box; width, height = canvas
    if x < 0 or y < 0 or w <= 0 or h <= 0 or x+w > width or y+h > height:
        return None
    return None if w == width and h == height else list(box)


def pack_folder(id):
    if not re.fullmatch(r'[a-z][a-z0-9-]{0,63}',id):raise ValueError('模板包ID无效')
    archived=RETIRED_ROOT/'app/template-packs'/id
    if id in RETIRED_SVG_PACKS and (archived/'pack.json').is_file():return archived
    if (PACKS/id/'pack.json').is_file():return PACKS/id
    for local in local_folders():
        if id.startswith('quark-') and (local/id/'pack.json').is_file():return local/id
    return PRIVATE_PACKS/id


def public_folder(id):
    folder=pack_folder(id)
    archived=RETIRED_ROOT/'app/web/template-library'/id
    if id in RETIRED_SVG_PACKS and (archived/'preview.json').is_file():return archived
    if folder.parent==RETIRED_ROOT/'app/template-packs':return archived
    return APP/'web/template-library'/id if folder.parent==PACKS else folder/'public'


@lru_cache(maxsize=8)
def _native_digest(path, stamp, size):
    return sha256(path.read_bytes()).hexdigest()


def _register_photo_profile(pack, folder):
    # Attach only to the exact original. The extracted text-only package stays separate.
    if pack.get('adaptation') or pack.get('mode') != 'native-pptx':
        return
    profile = read_json(APP/'template-packs/green-gold-photo.json')
    if pack['id'] != profile['family'] or pack['revision'] != profile['revision']:
        return
    path = contained(folder, pack['nativePptx'])
    if not path.is_file():
        return
    stat = path.stat()
    if _native_digest(path, stat.st_mtime_ns, stat.st_size) != profile['sha256']:
        return
    for page in profile['pages']:
        roles = {str(page['title']): 'short-title'}
        for i, (heading, body) in enumerate(page['pairs'], 1):
            roles[str(heading)] = f'heading-{i}'
            roles[str(body)] = f'body-{i}'
        for i, number in enumerate(page.get('numbers', []), 1):
            roles[str(number)] = f'number-{i}'
        page.update(role=page['layout'], textRoles=roles,
            titleGuide=f"主标题提炼为四字短题，保留原意。{len(page['pairs'])}组标题和正文，每组正文约{page['bodyLines']}行。{page.get('headingGuide','')}保留全部数据与事实，长说明入讲稿。")
    pack.update(adaptation=dict(schemaVersion=1, canvas=[1280,720], pages=profile['pages'],
                                sourceSha256=profile['sha256']),
                description='原版图文适配。第 4、7、12 页支持按大纲选择原页、换字和替换指定照片。',
                rules=['按声明填充全部文字，仅 pictureSlots 内的图片可换。保护原生分组、底板和母版。'])


def manifests():
    values=[]
    seen=set()
    files={file.parent.name:file for file in PACKS.glob('*/pack.json')}
    for id in RETIRED_SVG_PACKS:
        archived=RETIRED_ROOT/'app/template-packs'/id/'pack.json'
        if archived.is_file():files[id]=archived
    private={p.parent.name:p for p in PRIVATE_PACKS.glob('*/pack.json')}
    for local in reversed(local_folders()):
        for file in local.glob('quark-*/pack.json'):
            if file.parent.name not in files:private[file.parent.name]=file
    for file in [*sorted(files.values()),*sorted(private.values())]:
        value=read_json(file)
        if value['id']!=file.parent.name or not re.fullmatch(r'[a-z][a-z0-9-]{0,63}',value['id']):raise ValueError('模板包ID应与目录一致，使用小写字母、数字和连字符')
        if value['id'] in seen:raise ValueError('模板包ID重复：'+value['id'])
        _register_photo_profile(value, file.parent)
        seen.add(value['id']);values.append(value)
    return values


def _native_preview(pack,slides):
    profiles={page['sourceSlide']:page for page in (pack.get('adaptation') or {}).get('pages',[])}
    original=pack.get('provenance',{}).get('sourceOriginalSlide') if len(slides)==1 else None
    # Native previews are published in pack order. Extracted pages keep a separate original number.
    pages=[]
    for index,slide in enumerate(slides,1):
        number=slide.get('sourceSlide',index)
        profile=profiles.get(number,{})
        source=profile.get('sourceOriginalSlide') or slide.get('sourceOriginalSlide') or original
        pages.append(dict(slide,sourceSlide=number,sourceOriginalSlide=source,
            adapted=bool(profile),canReplacePicture=bool(profile.get('pictureSlots')),hasContentBox=bool(profile.get('contentBox'))))
    return dict(slides=pages,adaptedPages=sum(page['adapted'] for page in pages),
        contentBoxPages=sum(page['hasContentBox'] for page in pages))


def catalog(*,include_retired=False):
    values=[]
    for pack in manifests():
        if not include_retired and pack['id'] in RETIRED_SVG_PACKS:continue
        public=public_folder(pack['id'])
        if not (public/'preview.json').is_file():continue
        preview=read_json(public/'preview.json')
        details=_native_preview(pack,preview['slides']) if pack.get('mode')=='native-pptx' else dict(slides=preview['slides'])
        values.append(dict(id=pack['id'],title=pack['title'],description=pack['description'],kind='design',
            revision=pack['revision'],categories=pack['categories'],colors=pack['theme']['colors'],
            pages=len(preview['slides']),cover=preview['slides'][0]['image'],**details,
            overview=f'/template-library/{pack["id"]}/overview.png',download=f'/template-library/{pack["id"]}/template.pptx',
            renderer=preview['renderer'],editable=True,mode=pack.get('mode','design'),
            supportedDrivers=['codex'] if pack.get('mode')!='native-pptx' or pack.get('adaptation') else [],
            previewDrivers=['studio'] if pack.get('mode')=='native-pptx' and not pack.get('adaptation') else [],
            private=pack_folder(pack['id']).parent in (PRIVATE_PACKS,*local_folders())))
    values+=read_json(APP/'web/template-library/catalog.json')['templates']
    if not include_retired:values=[p for p in values if p['id'] not in RETIRED_SVG_PACKS]
    for value in values:
        native=value.get('mode')=='native-pptx'
        if value['kind']!='design':value.update(supportedDrivers=[],previewDrivers=['studio'])
        value['sourceKind']='native-adapted' if native and 'codex' in value.get('supportedDrivers',[]) else 'native-legacy' if native else 'builtin-svg' if value['kind']=='design' else 'legacy-layout'
        value['productionReady']='codex' in value.get('supportedDrivers',[])
    values.sort(key=lambda value:{'native-adapted':0,'builtin-svg':1,'legacy-layout':2,'native-legacy':3}[value['sourceKind']])
    return dict(templates=values)


def public_file(path):
    parts=Path(path.lstrip('/')).parts
    if len(parts)!=3 or parts[0]!='template-library':raise ValueError('模板资源路径无效')
    # Historical tasks may still reference retired public previews and downloads.
    pack=next((p for p in catalog(include_retired=True)['templates'] if p['id']==parts[1]),None)
    if not pack:raise ValueError('模板包未发布')
    allowed={pack['overview'],pack['download'],*[s['image'] for s in pack['slides']]}
    if path not in allowed:raise ValueError('模板资源未发布')
    return contained(public_folder(pack['id']),parts[2])


def _quark_source_colors(data, number, wanted):
    """Read only the selected slide's theme chain; do not decode media or open Office."""
    from io import BytesIO
    from zipfile import ZipFile
    from lxml import etree as E
    from .compiler import NS, related_part, relationships

    with ZipFile(BytesIO(data)) as package:
        def read(part):
            return E.fromstring(package.read(part),E.XMLParser(resolve_entities=False,no_network=True))

        pres='ppt/presentation.xml'
        ids=read(pres).findall('p:sldIdLst/p:sldId',NS)
        if not 1 <= number <= len(ids):
            return {}
        slide=relationships(package,pres).get(ids[number-1].get('{'+NS['r']+'}id'))
        if not slide: return {}
        layout=related_part(package,slide,'slideLayout')
        master=related_part(package,layout,'slideMaster') if layout else None
        if not master: return {}
        palette=related_part(package,master,'theme')
        if not palette: return {}
        scheme=read(palette).find('a:themeElements/a:clrScheme',NS)
        master_map=read(master).find('p:clrMap',NS)
        mapping=master_map
        for part in (layout,slide):
            override=related_part(package,part,'themeOverride')
            if override:
                override_scheme=read(override).find('a:clrScheme',NS)
                if override_scheme is not None: scheme=override_scheme
            rules=read(part).find('p:clrMapOvr',NS)
            if rules is not None:
                explicit=rules.find('a:overrideClrMapping',NS)
                mapping=explicit if explicit is not None else master_map
        if scheme is None: return {}
        colors={}
        for role,token,default in [('tertiary','accent3','accent3'),('soft','bg2','lt2')]:
            if role not in wanted: continue
            slot=mapping.get(token,default) if mapping is not None else default
            entry=next((e for e in scheme if e.tag=='{'+NS['a']+'}'+slot),None)
            if entry is None or len(entry)!=1: continue
            node=entry[0]
            if len(node): continue  # Do not report an untransformed swatch as the actual color.
            value=(node.get('val') if node.tag=='{'+NS['a']+'}srgbClr' else
                   node.get('lastClr') if node.tag=='{'+NS['a']+'}sysClr' else None)
            if value and re.fullmatch(r'[A-Fa-f0-9]{6}',value): colors[role]='#'+value.upper()
        return colors


def _freeze_quark_theme(pack,data,selected_numbers):
    theme=pack['theme']; colors=theme['colors']
    missing={'tertiary','soft'}-colors.keys()
    if not missing: return theme
    # The frozen family has one palette, anchored to the first selected original page.
    number=min(selected_numbers or [p['sourceSlide'] for p in pack['adaptation']['pages']],default=1)
    from lxml.etree import XMLSyntaxError
    try:
        derived=_quark_source_colors(data,number,missing)
    except (KeyError, XMLSyntaxError):
        # No silent default palette. Leave the native source usable on its own.
        derived={}
    result=dict(theme,colors={**colors,**derived})
    unresolved=sorted(missing-derived.keys())
    if unresolved: result['unresolvedSourceColors']=unresolved
    return result


def render_colors(theme,*roles):
    """Only a consumer of the frozen palette needs these roles; native fill does not."""
    unresolved=set(roles).intersection(theme.get('unresolvedSourceColors',()))
    if unresolved:
        raise ValueError('原页主题无法解析配色角色：'+', '.join(sorted(unresolved)))
    return theme['colors']


def bind_local_foreground(pack,data,selected_numbers=None):
    """Use the exact same source-bound sidecar for candidate inspection and the frozen job."""
    if pack['id']!='blue-gold-sail' or not pack.get('adaptation'):return pack
    extra=read_json(APP/'template-packs/blue-gold-sail-foreground.json')
    additions={p['sourceSlide']:p for p in extra['pages']}
    if pack['revision']!=extra['packRevision'] or (selected_numbers and not set(selected_numbers).intersection(additions)):return pack
    if sha256(data).hexdigest()!=extra['sourceSha256']:
        raise ValueError('已声明前景角色的蓝金原页与绑定原件哈希不符，请重新适配；不沿用旧对象编号。')
    return dict(pack,adaptation=dict(pack['adaptation'],sourceSha256=extra['sourceSha256'],
        pages=[dict(p,**{key:val for key,val in additions.get(p['sourceSlide'],{}).items() if key in
              ('foregroundText','nativeChartSlot','nativeContentSlot','applyDeclaredTextWidths','preservedBusinessForegroundIds','reflowTextGroups','narrativeSlot','contentBox')}) for p in pack['adaptation']['pages']]))

def snapshot(selected='auto',query='',*,selected_numbers=None):
    if selected in RETIRED_SVG_PACKS:raise ValueError('所选自制 SVG 模板包已退役，请使用自动自由 SVG 或手选夸克原版模板')
    if selected in LEGACY:return []
    if selected=='auto':return []
    packs=[p for p in manifests() if p['id']==selected]
    if not packs:raise ValueError('所选模板不存在，请刷新模板库')
    result=[]
    for pack in packs:
        value={**pack,'layouts':[]}
        if selected_numbers and pack.get('provenance',{}).get('runtime'):
            # Freeze only used rules and previews. Never send the entire deck's object map to the CLI.
            profiles = [p for p in pack['adaptation']['pages'] if p['sourceSlide'] in selected_numbers]
            value['adaptation'] = dict(pack['adaptation'], pages=profiles)
        for layout in pack['layouts']:
            svg=contained(pack_folder(pack['id']),layout['file']).read_text(encoding='utf-8')
            value['layouts'].append({**layout,'path':f'workbench/{pack["id"]}/{layout["file"]}','svg':svg})
        if pack.get('mode')=='native-pptx':
            data = contained(pack_folder(pack['id']), pack['nativePptx']).read_bytes()
            value=bind_local_foreground(value,data,selected_numbers)
            expected = (pack.get('adaptation') or {}).get('sourceSha256')
            if expected and sha256(data).hexdigest() != expected:
                raise ValueError('模板原件已变化，请刷新选版')
            provenance=pack.get('provenance',{})
            if pack['id'].startswith('quark-') and provenance.get('runtime') and provenance.get('sourceResourceId'):
                value['theme']=_freeze_quark_theme(value,data,selected_numbers)
            value['nativePptxData'] = base64.b64encode(data).decode()
        overview=public_folder(pack['id'])/'overview.png'
        value['overviewData']='data:image/png;base64,'+base64.b64encode(overview.read_bytes()).decode()
        value['resourceHash']=sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        result.append(value)
    return result


def summary(pack):
    return {**{k:pack[k] for k in ('id','revision','title','description','categories','theme','rules')},
        'layouts':[{k:v for k,v in layout.items() if k not in ('svg','file')} for layout in pack['layouts']]}


def prototype(path,packs=()):
    if path.startswith('workbench/'):
        for pack in packs:
            for layout in pack['layouts']:
                if layout['path']==path:return layout['svg']
        raise ValueError('模板不在本次冻结的设计包中')
    return contained(APP/'vendor/ppt-master',path).read_text(encoding='utf-8')


def install_theme(pptx,theme):
    """Install the pack's Office palette and fonts without changing slide objects."""
    from io import BytesIO
    from zipfile import ZipFile,ZIP_DEFLATED
    from lxml import etree as E
    from .runtime import write_bytes
    ns='http://schemas.openxmlformats.org/drawingml/2006/main';colors=render_colors(theme,'tertiary','soft')
    roles=dict(dk1='ink',lt1='surface',dk2='dark',lt2='paper',accent1='accent',accent2='secondary',accent3='tertiary',accent4='line',accent5='dark',accent6='soft',hlink='accent',folHlink='secondary')
    output=BytesIO()
    with ZipFile(pptx) as source,ZipFile(output,'w',ZIP_DEFLATED) as target:
        for entry in source.infolist():
            data=source.read(entry.filename)
            if re.fullmatch(r'ppt/theme/theme[0-9]+\.xml',entry.filename):
                root=E.fromstring(data);scheme=root.find('.//{'+ns+'}clrScheme');scheme.set('name','AIPPT template')
                for key,role in roles.items():
                    node=scheme.find('{'+ns+'}'+key)
                    for child in list(node):node.remove(child)
                    E.SubElement(node,'{'+ns+'}srgbClr',val=colors[role].lstrip('#').upper())
                for key,font in [('majorFont',theme['typography']['heading']),('minorFont',theme['typography']['body'])]:
                    node=root.find('.//{'+ns+'}'+key)
                    for child in node:
                        if E.QName(child).localname in ('latin','ea','cs') or child.get('script') in ('Hans','Hant'):child.set('typeface',font)
                data=E.tostring(root,encoding='utf-8',xml_declaration=True)
            target.writestr(entry,data)
    write_bytes(pptx,output.getvalue())
