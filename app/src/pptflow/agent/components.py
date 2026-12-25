"""Frozen cross-family native groups. Donor previews inform selection, never appear on the slide."""
import base64
import io
import zipfile
from copy import deepcopy
from hashlib import sha256

from lxml import etree as E
from pydantic import Field

from ..template_library import public_folder, snapshot
from .native_art import AssetPlan, AssetBlueprint, AssetPage, AssetDirection, BLUE_GOLD
from .native_template import NS
from .template_adaptation import TemplateView

FAMILY='green-gold-report'
SOURCE='9d94dfcd85579a6cdc12a4d08b9b16c5ce36fd01be813e65e008f45ea280cc85'
# Source order is visual order, not shape-tree order. Each module is an intact group.
CATALOG={
    'green-cards':dict(page=4,groups=[44,43,42],layout='三张并列圆角卡片，中栏深色强调，电脑图标改为原生序号。适合短文案、有中心重点。',
                      digest='fd7e38a864f6b62c0150ecb6fce73ffd9877080e535d38111ea490f789d5ea2f'),
    'green-rows':dict(page=12,groups=[19,20,25],layout='三组纵排渐变圆形编号、标题和说明。移除奖杯照片，扩展文字区，适合长责任主体与条件。',
                     digest='18f94c1630aa9ed0d57bd89645e83d3e7c34932b2133b332167f8f9cb05233d3'),
}

class CandidateView(TemplateView):
    componentId:str|None=Field(default=None,description='Optional frozen donor ID. sourceSlide is the target template slide.')

class CandidatePlan(AssetPlan):
    componentId:str|None=Field(default=None,exclude_if=lambda x:x is None,
        description='Choose one previewed component from componentCandidates or omit to keep target artwork. Imported components replace the original card sets; optionalArtwork must be empty.')

class CandidateBlueprint(AssetBlueprint):
    assetPlan:CandidatePlan

class CandidatePage(AssetPage):
    blueprint:CandidateBlueprint

class CandidateDirection(AssetDirection):
    pages:list[CandidatePage]


def freeze(metadata,outline,*,adaptive=False,live_preview=False,whole=False,refine=False,priority=False,density=False,budget=False,regroup=False):
    """Join by source family, semantic relation and slot count before reading any page payload."""
    targets={sid:s for sid,s in metadata.get('layoutSelections',{}).items()
             if s.get('decisionTextFit')==1 and (s.get('narrativeBinding') or {}).get('sourceSha256')==BLUE_GOLD}
    if not targets:return
    try:
        donor=snapshot(FAMILY,selected_numbers={c['page'] for c in CATALOG.values()})[0]
    except (ValueError,FileNotFoundError,IndexError):
        return  # Private donor packs need not be installed for native-only creation.
    raw=base64.b64decode(donor['nativePptxData'])
    if sha256(raw).hexdigest()!=SOURCE:return
    profiles={p['sourceSlide']:p for p in donor['adaptation']['pages']}
    library={}
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for key,c in CATALOG.items():
            number=c['page']
            profile=profiles.get(number,{})
            preview=public_folder(FAMILY)/f'{number:02d}.jpg'
            if profile.get('relation')!='parallel' or len(profile.get('pairs',[]))!=len(c['groups']) or not preview.is_file():continue
            xml=archive.read(f'ppt/slides/slide{number}.xml')
            if sha256(xml).hexdigest()!=c['digest']:continue
            image=preview.read_bytes()
            library[key]=dict(xml=base64.b64encode(xml).decode(),data=base64.b64encode(image).decode(),
                              sha256=sha256(image).hexdigest())
    for page in outline.get('pages',[]):
        selection=targets.get(page['slideId'])
        if not selection:continue
        demand=selection['narrativeDemand']
        if demand['kind']!='decision-requests':continue
        lengths=[len(page['bullets'][i]) for i in demand['primaryBullets']]
        preferred='green-rows' if max(lengths,default=0)>28 else 'green-cards'
        options=[dict(componentId=key,family=FAMILY,sourceSlide=c['page'],groupIds=c['groups'],layout=c['layout'],
                      longestItem=max(lengths,default=0),previewSha256=library[key]['sha256'])
                 for key,c in CATALOG.items() if key in library and len(c['groups'])==demand['primaryCount']]
        if options and adaptive:
            from .component_fit import preflight
            preflight(options,[page['bullets'][i] for i in demand['primaryBullets']],live_preview)
            selection['componentCandidates']=options
            if priority:selection['decisionFocus']=True
            if density:selection['densityAware']=True
            if budget:selection['spaceBudget']=True
            if regroup:selection['regroup']=True
            selection['componentFitVersion']=4 if refine else 3 if whole else 2 if live_preview else 1
        elif options:selection['componentCandidates']=sorted(options,key=lambda o:o['componentId']!=preferred)
    if library:metadata['componentLibrary']=library


def preview(folder,library,key):
    from ..runtime import write_bytes
    record=library.get(key)
    if key not in CATALOG or not record:raise ValueError('未冻结该组件候选')
    buf=base64.b64decode(record['data'],validate=True)
    if sha256(buf).hexdigest()!=record['sha256']:raise ValueError('候选预览不匹配')
    path=folder/'original-pages'/f"{key}-{record['sha256'][:16]}.jpg"
    path.parent.mkdir(exist_ok=True,parents=True)
    if not path.exists():write_bytes(path,buf)
    if sha256(path.read_bytes()).hexdigest()!=record['sha256']:raise ValueError('已保存的预览被修改')
    return path


def validate_choice(plan,selection,folder):
    key=plan.componentId
    option=next((x for x in selection.get('componentCandidates',[]) if x['componentId']==key),None)
    if key not in CATALOG or not option or plan.mainSource!='native' or plan.optionalArtwork:
        raise ValueError('移植须选本页 native 候选，省略旧组件 optionalArtwork')
    digest=option['previewSha256']
    path=folder/'original-pages'/f'{key}-{digest[:16]}.jpg'
    if not path.is_file() or sha256(path.read_bytes()).hexdigest()!=digest:
        raise ValueError('请先用 ppt_template_view 查看所选组件的实际预览')


def frame(node,x,y,w,h):
    group=node.tag==P+'grpSp'
    xf=node.find('p:grpSpPr/a:xfrm' if group else 'p:spPr/a:xfrm',NS)
    for tag,values in [('off',dict(x=x,y=y)),('ext',dict(cx=w,cy=h))]:
        xf.find(A+tag).attrib.update({k:str(round(v*12700)) for k,v in values.items()})
    if group:
        xf.find(A+'chOff').attrib.update({'x':'0','y':'0'})
        xf.find(A+'chExt').attrib.update(dict(xf.find(A+'ext').attrib))


P='{'+NS['p']+'}'
A='{'+NS['a']+'}'


def textbox(shape,host,size,color,align,bold=False):
    # Rebind content only. Keep the donor's native outline, fill and shape type.
    old=shape.find(P+'txBody')
    if old is not None:shape.remove(old)
    body=E.SubElement(shape,P+'txBody')
    props=E.SubElement(body,A+'bodyPr',anchor='ctr',lIns='0',rIns='0',tIns='0',bIns='0',wrap='square')
    E.SubElement(props,A+'noAutofit')
    E.SubElement(body,A+'lstStyle')
    for src in host.findall('p:txBody/a:p',NS):
        p=E.SubElement(body,A+'p')
        pp=E.SubElement(p,A+'pPr',algn=align)
        E.SubElement(E.SubElement(pp,A+'lnSpc'),A+'spcPct',val='110000')
        E.SubElement(pp,A+'buNone')
        for child in src:
            if child.tag==A+'br':E.SubElement(p,A+'br')
            if child.tag!=A+'r':continue
            r=E.SubElement(p,A+'r')
            rp=E.SubElement(r,A+'rPr',lang='zh-CN',sz=str(round(size*100)),b='1' if bold else '0')
            E.SubElement(E.SubElement(rp,A+'solidFill'),A+'srgbClr',val=color)
            for face in ('latin','ea'):
                font=child.find('a:rPr/a:'+face,NS)
                E.SubElement(rp,A+face,typeface=font.get('typeface') if font is not None else 'Microsoft YaHei')
            E.SubElement(r,A+'t').text=child.findtext(A+'t','')


def transplant(root,page,xml,library=None):
    key=page['assetPlan']['componentId']
    selection=page['layoutSelection']
    spec=CATALOG[key]
    raw=base64.b64decode(xml,validate=True)
    if (selection.get('decisionTextFit')!=1 or page['sourceSlide']!=6 or
        key not in {x['componentId'] for x in selection.get('componentCandidates',[])} or
        sha256(raw).hexdigest()!=spec['digest']):
        raise ValueError('组件来源与冻结选择不符')
    original=E.fromstring(raw,E.XMLParser(resolve_entities=False,no_network=True))
    tree=root.find('p:cSld/p:spTree',NS)
    next_id=max(int(n.get('id')) for n in root.iter(P+'cNvPr'))+1
    plan=None
    if selection.get('componentFitVersion')==4 and page.get('reviewedCopy'):
        from .proof_review import check_copy
        check_copy(root,page,page['reviewedCopy'])
    if selection.get('componentFitVersion') in (1,2,3,4):
        from .component_fit import prepare,position
        plan=prepare(tree,page)
    records=[]
    for index,(gid,group) in enumerate(zip(spec['groups'],selection['narrativeBinding']['groups'],strict=True)):
        target=group['groupId']
        def get_group(node,k):
            return node.xpath('./p:grpSp[p:nvGrpSpPr/p:cNvPr/@id=$k]',namespaces=NS,k=str(k))[0]
        old=get_group(tree,target)
        clone=deepcopy(get_group(original.find('p:cSld/p:spTree',NS),gid))
        if any('relationships' in attr for node in clone.iter() for attr in node.attrib):
            raise ValueError('存在未移植的外部依赖')
        hosts=[old.xpath('./p:sp[p:nvSpPr/p:cNvPr/@id=$id]',namespaces=NS,id=str(i))[0] for i in group['textIds']]
        inner=clone.find(P+'grpSp')
        head,body=inner.findall(P+'sp')
        if key=='green-rows':
            circle=clone.find(P+'sp')
            frame(clone,55,93+index*124,850,108)
            frame(circle,0,22,64,64)
            frame(inner,85,0,765,108)
            frame(head,0,0,210,108)
            frame(body,220,0,545,108)
            textbox(circle,hosts[0],16 if plan and plan.get('spacing') else 21,'FFE6A3','ctr',True)
            textbox(head,hosts[1],plan['headingPt'] if plan and plan.get('panelBoxPt') else 21,'0A548C','l',True)
            textbox(body,hosts[2],plan['bodyPt'] if plan else 16,'123A62','l')
        else:
            plate,icon=clone.findall(P+'sp')
            number=deepcopy(hosts[0])
            number.find('p:nvSpPr/p:cNvPr',NS).set('id',icon.find('p:nvSpPr/p:cNvPr',NS).get('id'))
            clone.replace(icon,number)
            frame(clone,46+index*296,120,276,308)
            frame(plate,0,0,276,308)
            frame(number,40,25,196,60)
            frame(inner,12,87,252,193)
            frame(head,0,0,252,54)
            frame(body,0,57,252,124)
            ink='FFFFFF' if index==1 else '123A62'
            accent='FFE6A3' if index==1 else '0A548C'
            textbox(number,hosts[0],21 if plan and plan.get('spacing') else 27,accent,'ctr',True)
            textbox(head,hosts[1],19,accent,'ctr',True)
            textbox(body,hosts[2],plan['bodyPt'] if plan else 14,ink,'ctr')
        if plan:
            position(plan,index,clone,inner,head,body,circle if key=='green-rows' else number,
                     None if key=='green-rows' else plate)
        if (page['assetPlan'].get('reviseFrom') or selection.get('spaceBudget')) and selection.get('componentFitVersion')==4:
            from .proof_review import emphasize
            title=tree.xpath('.//p:sp[p:nvSpPr/p:cNvPr/@id="7"]//a:t/text()',namespaces=NS)
            plan['items'][index]['emphasis']=emphasize(
                body,index if selection.get('decisionFocus') else None,
                hierarchy=selection.get('densityAware',False),
                semantic=selection.get('spaceBudget',False),headline=''.join(title))
        for color in clone.iter(A+'srgbClr'):
            v=color.get('val')
            color.set('val',{'4A7874':'1268A6','426F63':'073D71','EFEFEF':'F8FBFF'}.get(v,v))
        id_map={}
        for nv in clone.iter(P+'cNvPr'):
            old_id=nv.get('id')
            if nv.getparent().getparent() is clone:new_id=target
            else:new_id=next_id;next_id+=1
            nv.set('id',str(new_id))
            nv.set('name',f'{key}-{target}-{new_id}')
            id_map[old_id]=new_id
        tree.replace(old,clone)
        records.append(dict(sourceGroup=gid,targetGroup=target,idMap=id_map))
    if plan and plan.get('panelBoxPt'):
        from .evidence_panel import add_panel
        add_panel(tree,plan,library,next_id)
    return dict(componentId=key,sourceFamily=FAMILY,sourceSha256=SOURCE,sourceSlide=spec['page'],
                groups=records,**({'fit':plan} if plan else {}),previewSha256=next(o['previewSha256'] for o in selection['componentCandidates'] if o['componentId']==key))
