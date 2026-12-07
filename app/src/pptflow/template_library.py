"""Project-owned design packs; the upstream vendor and agent tools stay independent."""
from pathlib import Path
import base64,json,re
from hashlib import sha256
from .runtime import APP,read_json
from .contracts import contained

PACKS=APP/'template-packs'
PRIVATE_PACKS=APP.parent/'.aippt/template-packs'
RETIRED_ROOT=APP.parent/'archive/retired-svg-templates'
LEGACY={'presentation_core','editorial_bleed'}
RETIRED_SVG_PACKS=frozenset({'business-review','product-proposal','research-defense','editorial-story'})


def pack_folder(id):
    if not re.fullmatch(r'[a-z][a-z0-9-]{0,63}',id):raise ValueError('模板包ID无效')
    archived=RETIRED_ROOT/'app/template-packs'/id
    if id in RETIRED_SVG_PACKS and (archived/'pack.json').is_file():return archived
    return PACKS/id if (PACKS/id/'pack.json').is_file() else PRIVATE_PACKS/id


def public_folder(id):
    folder=pack_folder(id)
    archived=RETIRED_ROOT/'app/web/template-library'/id
    if id in RETIRED_SVG_PACKS and (archived/'preview.json').is_file():return archived
    if folder.parent==RETIRED_ROOT/'app/template-packs':return archived
    return APP/'web/template-library'/id if folder.parent==PACKS else folder/'public'


def manifests():
    values=[]
    seen=set()
    files={file.parent.name:file for file in PACKS.glob('*/pack.json')}
    for id in RETIRED_SVG_PACKS:
        archived=RETIRED_ROOT/'app/template-packs'/id/'pack.json'
        if archived.is_file():files[id]=archived
    for file in [*sorted(files.values()),*sorted(PRIVATE_PACKS.glob('*/pack.json'))]:
        value=read_json(file)
        if value['id']!=file.parent.name or not re.fullmatch(r'[a-z][a-z0-9-]{0,63}',value['id']):raise ValueError('模板包ID应与目录一致，使用小写字母、数字和连字符')
        if value['id'] in seen:raise ValueError('模板包ID重复：'+value['id'])
        seen.add(value['id']);values.append(value)
    return values


def catalog(*,include_retired=False):
    values=[]
    for pack in manifests():
        if not include_retired and pack['id'] in RETIRED_SVG_PACKS:continue
        public=public_folder(pack['id'])
        if not (public/'preview.json').is_file():continue
        preview=read_json(public/'preview.json')
        values.append(dict(id=pack['id'],title=pack['title'],description=pack['description'],kind='design',
            revision=pack['revision'],categories=pack['categories'],colors=pack['theme']['colors'],
            pages=len(preview['slides']),cover=preview['slides'][0]['image'],slides=preview['slides'],
            overview=f'/template-library/{pack["id"]}/overview.png',download=f'/template-library/{pack["id"]}/template.pptx',
            renderer=preview['renderer'],editable=True,mode=pack.get('mode','design'),
            supportedDrivers=['codex'] if pack.get('mode')!='native-pptx' or pack.get('adaptation') else [],
            previewDrivers=['studio'] if pack.get('mode')=='native-pptx' and not pack.get('adaptation') else [],
            private=pack_folder(pack['id']).parent==PRIVATE_PACKS))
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


def snapshot(selected='auto',query=''):
    if selected in RETIRED_SVG_PACKS:raise ValueError('所选自制 SVG 模板包已退役，请使用自动自由 SVG 或手选夸克原版模板')
    if selected in LEGACY:return []
    if selected=='auto':return []
    packs=[p for p in manifests() if p['id']==selected]
    if not packs:raise ValueError('所选模板不存在，请刷新模板库')
    result=[]
    for pack in packs:
        value={**pack,'layouts':[]}
        for layout in pack['layouts']:
            svg=contained(pack_folder(pack['id']),layout['file']).read_text(encoding='utf-8')
            value['layouts'].append({**layout,'path':f'workbench/{pack["id"]}/{layout["file"]}','svg':svg})
        if pack.get('mode')=='native-pptx':
            value['nativePptxData']=base64.b64encode(contained(pack_folder(pack['id']),pack['nativePptx']).read_bytes()).decode()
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
    ns='http://schemas.openxmlformats.org/drawingml/2006/main';colors=theme['colors']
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
