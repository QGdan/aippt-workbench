"""Project-owned design packs; the upstream vendor and agent tools stay independent."""
from pathlib import Path
import base64,json,re
from hashlib import sha256
from .runtime import APP,read_json
from .contracts import contained

PACKS=APP/'template-packs'
PRIVATE_PACKS=APP.parent/'.aippt/template-packs'
LEGACY={'presentation_core','editorial_bleed'}


def pack_folder(id):
    if not re.fullmatch(r'[a-z][a-z0-9-]{0,63}',id):raise ValueError('模板包ID无效')
    return PACKS/id if (PACKS/id/'pack.json').is_file() else PRIVATE_PACKS/id


def public_folder(id):
    folder=pack_folder(id)
    return APP/'web/template-library'/id if folder.parent==PACKS else folder/'public'


def manifests():
    values=[]
    seen=set()
    for file in [*sorted(PACKS.glob('*/pack.json')),*sorted(PRIVATE_PACKS.glob('*/pack.json'))]:
        value=read_json(file)
        if value['id']!=file.parent.name or not re.fullmatch(r'[a-z][a-z0-9-]{0,63}',value['id']):raise ValueError('模板包ID应与目录一致，使用小写字母、数字和连字符')
        if value['id'] in seen:raise ValueError('模板包ID重复：'+value['id'])
        seen.add(value['id']);values.append(value)
    return values


def catalog():
    values=[]
    for pack in manifests():
        public=public_folder(pack['id'])
        if not (public/'preview.json').is_file():continue
        preview=read_json(public/'preview.json')
        values.append(dict(id=pack['id'],title=pack['title'],description=pack['description'],kind='design',
            revision=pack['revision'],categories=pack['categories'],colors=pack['theme']['colors'],
            pages=len(preview['slides']),cover=preview['slides'][0]['image'],slides=preview['slides'],
            overview=f'/template-library/{pack["id"]}/overview.png',download=f'/template-library/{pack["id"]}/template.pptx',
            renderer=preview['renderer'],editable=True,mode=pack.get('mode','design'),
            supportedDrivers=['codex'] if pack.get('adaptation') else ['studio'] if pack.get('mode')=='native-pptx' else ['codex','studio'],
            private=pack_folder(pack['id']).parent==PRIVATE_PACKS))
    return dict(templates=values+read_json(APP/'web/template-library/catalog.json')['templates'])


def public_file(path):
    parts=Path(path.lstrip('/')).parts
    if len(parts)!=3 or parts[0]!='template-library':raise ValueError('模板资源路径无效')
    pack=next((p for p in catalog()['templates'] if p['id']==parts[1]),None)
    if not pack:raise ValueError('模板包未发布')
    allowed={pack['overview'],pack['download'],*[s['image'] for s in pack['slides']]}
    if path not in allowed:raise ValueError('模板资源未发布')
    return contained(public_folder(pack['id']),parts[2])


def snapshot(selected='auto',query=''):
    if selected in LEGACY:return []
    packs=manifests()
    if selected!='auto':
        packs=[p for p in packs if p['id']==selected]
        if not packs:raise ValueError('所选模板不存在，请刷新模板库')
    else:
        packs=[p for p in packs if p.get('mode')!='native-pptx']
    if selected=='auto' and query:
        from .planning.pages import terms
        wanted=terms(query)
        packs=sorted(packs,key=lambda p:len(wanted & terms(' '.join([p['title'],p['description'],*p['categories']]))),reverse=True)[:3]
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
