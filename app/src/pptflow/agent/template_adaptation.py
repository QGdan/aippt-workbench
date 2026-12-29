"""Adapt declared content slots; original PPTX remains the design authority.

Reuses the pinned slide cloner and existing native SVG/chart/table exporter.
Only declared source objects can be replaced; no opaque page reconstruction.
"""
import base64,math,mimetypes,posixpath,sys,zipfile
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from lxml import etree as E
from pydantic import Field
from pptx.util import Pt
from ..contracts import Model,Id
from ..runtime import APP
from .native_template import TextFill,fill_slide,slide_catalog,NS
from .native_workspace import NativeObject

REL='http://schemas.openxmlformats.org/package/2006/relationships'
CT='http://schemas.openxmlformats.org/package/2006/content-types'


class TemplatePage(Model):
    slideId:Id
    blueprintRevision:str|None=None
    sourceSlide:int=Field(ge=1)
    explanation:str
    texts:list[TextFill]
    replaceShapeIds:list[int]=Field(default_factory=list)
    allowFullCanvas:bool=Field(default=False,exclude_if=lambda value:not value)
    svg:str=''
    nativeObjects:list[NativeObject]=Field(default_factory=list)


class TemplateView(Model):
    sourceSlide:int=Field(ge=1)


def hybrid_background(pack,cover=False):
    # Slide 9 inherits the title band from layout 3. No sample object belongs to the background.
    digest='aff4331efa9039e1e18de1d643c141848aa02cd678b8d46d87d63bce6dbad982'
    if (pack.get('id')!='blue-gold-sail' or pack['adaptation'].get('sourceSha256',digest if cover else None)!=digest
            or sha256(base64.b64decode(pack['nativePptxData'])).hexdigest()!=digest):
        raise ValueError('混合背景与已核验原版不一致')
    if cover:
        return dict(sourceSlide=1,canvas=[1280,720],layeredCover=True,
                    guide='蓝金原生封面，无标题带。深蓝区放浅色标题，避开下方亮色波纹。不要重画背景。')
    return dict(sourceSlide=9,canvas=[1280,720],titleBand=[0,0,1280,86],
                guide='原生深蓝标题带 y=0..86，使用浅色标题。下方浅蓝底，SVG 透明，不重画背景。')


def validate_hybrid_foreground(svg,spec):
    width,height=spec['canvas']
    for shape in E.fromstring(svg.encode(),parser=E.XMLParser(resolve_entities=False)).iter():
        if shape.tag not in ('{http://www.w3.org/2000/svg}rect','rect'):continue
        if shape.get('fill')=='none' or shape.get('opacity')=='0' or shape.get('fill-opacity')=='0':continue
        def length(attr,total):
            value=shape.get(attr,'0').strip()
            return float(value[:-1])*total/100 if value.endswith('%') else float(value.removesuffix('px'))
        if length('width',width)>=width and length('height',height)>=height:
            raise ValueError('混合前景不可用整页色块覆盖原生背景，请移除画布底色')


def has_slide_background(pack,source_slide):
    """Only explicit slide-level backgrounds can be reused as backgroundRef."""
    from pptx import Presentation
    deck=Presentation(BytesIO(base64.b64decode(pack['nativePptxData'])))
    return deck.slides[source_slide-1]._element.find('p:cSld/p:bg',NS) is not None


def catalog(pack,*,include_objects=False):
    profiles={p['sourceSlide']:p for p in pack['adaptation']['pages']}
    pages=[{**p,**profiles[p['sourceSlide']]} for p in slide_catalog(base64.b64decode(pack['nativePptxData'])) if p['sourceSlide'] in profiles]
    if include_objects:
        from pptx import Presentation
        deck=Presentation(BytesIO(base64.b64decode(pack['nativePptxData'])))
        for page in pages:
            slide=deck.slides[page['sourceSlide']-1]
            page['objects']=[dict(shapeId=shape.shape_id,name=shape.name,type=str(shape.shape_type),boxPt=dict(x=round(shape.left.pt,2),y=round(shape.top.pt,2),w=round(shape.width.pt,2),h=round(shape.height.pt,2))) for shape in slide.shapes]
    for page in pages:
        overrides={o['shapeId']:o for o in page.get('textBoxOverrides',[])}
        capabilities={o['shapeId']:o for o in page.get('foregroundText',[])}
        for row in page['texts']:
            if row['shapeId'] in capabilities:
                row['foregroundCapability']=capabilities[row['shapeId']]  # target selection may still be strict
            edit=overrides.get(row['shapeId'],{})
            if 'widthPt' in edit:
                row['effectiveBoxPt']={**row['boxPt'],'w':round(edit['widthPt']*row['groupScale'][0],2)}
    return pages


def _source_slide_root(archive, number):
    """Read one original slide in presentation order, without unpacking the deck."""
    presentation = 'ppt/presentation.xml'
    slides = E.fromstring(archive.read(presentation)).findall('p:sldIdLst/p:sldId', NS)
    if not 1 <= number <= len(slides):
        raise ValueError(f'原稿没有第 {number} 页')
    rid = slides[number-1].get('{'+NS['r']+'}id')
    rels = E.fromstring(archive.read(_rels(presentation)))
    matches = [r for r in rels.findall('{'+REL+'}Relationship') if r.get('Id') == rid]
    if not rid or len(matches) != 1:
        raise ValueError(f'原稿第 {number} 页未绑定唯一的页面关系')
    rel = matches[0]
    if rel.get('Type') != NS['r']+'/slide' or rel.get('TargetMode', 'Internal') != 'Internal' or not rel.get('Target'):
        raise ValueError(f'原稿第 {number} 页未绑定内部幻灯片')
    part = posixpath.normpath(posixpath.join(posixpath.dirname(presentation), rel.get('Target'))).lstrip('/')
    try:
        root = E.fromstring(archive.read(part))
    except KeyError as exc:
        raise ValueError(f'原稿第 {number} 页缺少幻灯片内容') from exc
    if root.tag != '{'+NS['p']+'}sld':
        raise ValueError(f'原稿第 {number} 页关系指向的不是幻灯片')
    return root


def _source_nodes(shape, transform=(1.,1.,0.,0.), through_flip=False):
    """Yield (object, slide LTRB in points, unrotated, editable text); None is unproven."""
    from pptx.exc import InvalidXmlError
    sx,sy,tx,ty=transform  # translations and shape coordinates are in EMU
    def frame(x,y,w,h):
        x1,x2=sorted((tx+sx*x,tx+sx*(x+w)));y1,y2=sorted((ty+sy*y,ty+sy*(y+h)))
        edges=(x1,y1,x2,y2)
        if not all(map(math.isfinite,edges)):raise ValueError
        return tuple(v/12700 for v in edges)
    try:
        x,y,w,h=map(float,(shape.left,shape.top,shape.width,shape.height))
        if w<0 or h<0 or not all(map(math.isfinite,(x,y,w,h))):raise ValueError
        if shape.shape_type!=6:
            rotated=bool(shape.rotation)
            if rotated:
                # Rotate in the child's coordinate system, BEFORE ancestry's anisotropic scale.
                d=math.hypot(w,h);x+=(w-d)/2;y+=(h-d)/2;w=h=d
            yield shape,frame(x,y,w,h),not rotated,not (rotated or through_flip)
            return
        pr=shape._element.grpSpPr;xf=pr.xfrm
        children=list(shape.shapes)
        known={c._element for c in children}|{pr,shape._element.nvGrpSpPr}
        if not children or any(c not in known for c in shape._element):raise ValueError
        if any(c.tag not in ('{'+NS['a']+'}xfrm','{'+NS['a']+'}noFill') for c in pr):raise ValueError
        if xf is None or int(xf.get('rot','0')) or min(w,h,xf.chExt.cx,xf.chExt.cy)<=0:raise ValueError
        flips={'0':False,'false':False,'1':True,'true':True}
        fh,fv=(flips[xf.get(k,'0')] for k in ('flipH','flipV'))
        # Reflect about the center of the group frame, not about the slide origin.
        gx=(-w if fh else w)/xf.chExt.cx;gy=(-h if fv else h)/xf.chExt.cy
        child=(sx*gx,sy*gy,tx+sx*(x+(w if fh else 0)-gx*xf.chOff.x),
                            ty+sy*(y+(h if fv else 0)-gy*xf.chOff.y))
        bounds=frame(x,y,w,h)
    except (AttributeError,TypeError,ValueError,KeyError,OverflowError,InvalidXmlError):
        yield shape,None,False,False
        return
    yield shape,bounds,True,False
    for desc in children:
        yield from _source_nodes(desc,child,through_flip or fh or fv)


def _local_source_ids(slide,profile,removed,region,sid,filled=()):
    """Prove each requested top-level deletion, including every member of a group."""
    left,top,right,bottom=region;editable=set();verified=set();discarded=set()
    protected=set(profile.get('protectedTopLevelShapeIds',()))
    if not removed<=set(profile.get('replaceableShapeIds',())) or removed & protected:
        raise ValueError(f'{sid}：只能移除原版已声明可替换的对象。')
    pinned={int(k) for k in profile.get('textRoles',{})} | set(profile.get('requiredShapeIds',()))
    pinned.update(rule['shapeId'] for rule in profile.get('foregroundText',()))
    pinned.update(row['shapeId'] for key in ('textBoxOverrides','pictureSlots') for row in profile.get(key,()))
    if profile.get('title') is not None:pinned.add(profile['title'])
    for root in slide.shapes:
        nodes=list(_source_nodes(root));members={obj.shape_id for obj,_,_,_ in nodes};inside=set()
        # Keep the existing text-box rounding tolerance, but never use it to authorize group deletion.
        margin=1e-7 if root.shape_type==6 and root.shape_id in removed else .5
        for obj,bounds,unrotated,editable_text in nodes:
            if unrotated and bounds:
                l,t,r,b=bounds
                if l>=left-margin and t>=top-margin and r<=right+margin and b<=bottom+margin:
                    inside.add(obj.shape_id)
                    # Proving mirrored paint bounds does not make retained mirrored text editable.
                    if editable_text and not ({obj.shape_id,root.shape_id} & protected):
                        editable.add(obj.shape_id)
        if root.shape_id not in removed:continue
        if (members!=inside or len(members)!=len(nodes) or members & protected or
                (root.shape_type==6 and members & pinned)):
            raise ValueError(f'{sid}：不能删除局部内容区以外、被保护或无法核验位置的原对象。')
        verified.add(root.shape_id);discarded.update(members)
    if verified!=removed:raise ValueError(f'{sid}：只能移除已声明且可核验的顶层原对象。')
    if discarded:
        ids={str(i) for i in discarded}
        # A group deletion also removes every child ID. Do not orphan animations or connectors.
        tree=slide._element.find('p:cSld/p:spTree',NS)
        if sum(n.get('id') in ids for n in tree.iter('{'+NS['p']+'}cNvPr'))!=len(ids):
            raise ValueError(f'{sid}：待移除的原对象标识不唯一。')
        timing=slide._element.find('p:timing',NS)
        if timing is not None and any(v in ids for n in timing.iter() for k,v in n.attrib.items() if E.QName(k).localname.lower()=='spid'):
            raise ValueError(f'{sid}：待移除的原对象带有动画引用；请先适配该对象，原动画未更改。')
        if discarded & set(filled):raise ValueError(f'{sid}：待填写的原生对象不能同时移除。')
        for obj in slide.shapes:
            if obj.shape_id not in removed and any(n.get('id') in ids for n in obj._element.xpath('.//a:stCxn | .//a:endCxn')):
                raise ValueError(f'{sid}：保留的连接线引用了待移除的原对象。')
    return editable


def _declared_local_box(profile,canvas,selection,sid):
    from ..template_library import local_content_box
    box=local_content_box(profile,canvas)
    if box is None or (selection.get('localOverlayBox') is not None and selection['localOverlayBox'] != box):
        raise ValueError(f'{sid}：原页没有一致的已声明局部内容区；请先配置适配或重选原页。')
    return box


def verified_foreground_text(pack,profile,data,sid,root=None):
    """Return only declared slide-level text actions, pinned to these bytes and exact group paths."""
    def invalid(detail):
        raise ValueError(f'{sid}：原页前景文字权限无法核验（{detail}），请重新适配该原页；原件未更改。')
    if not pack.get('adaptation',{}).get('sourceSha256') or sha256(data).hexdigest()!=pack['adaptation']['sourceSha256']:
        invalid('原件哈希不符')
    number=profile['sourceSlide']
    if root is None:
        with zipfile.ZipFile(BytesIO(data)) as archive:root=_source_slide_root(archive,number)
    tree=root.find('p:cSld/p:spTree',NS)
    if tree is None:invalid('缺少原页形状树')
    nodes={}
    for n in tree.iter('{'+NS['p']+'}cNvPr'):
        nodes.setdefault(n.get('id'),[]).append(n)
    protected=set(profile.get('protectedTopLevelShapeIds',()))
    actions=[];seen=set()
    for rule in profile.get('foregroundText',()):
        ident=rule.get('shapeId');path=rule.get('groupPath');role=rule.get('role');action=rule.get('action')
        if (type(ident) is not int or ident<=0 or ident in seen or not isinstance(path,list)
                or any(type(v) is not int or v<=0 for v in path)
                or action not in ('rewrite','clear','rewrite-or-clear') or not isinstance(role,str) or not role.strip()):
            invalid('角色、动作、编号或组路径无效')
        if len(nodes.get(str(ident),()))!=1:invalid(f'对象 {ident} 不存在或编号重复')
        nv=nodes[str(ident)][0];shape=nv.getparent().getparent()
        if shape.tag!='{'+NS['p']+'}sp' or shape.find('p:nvSpPr/p:cNvPr',NS) is not nv:
            invalid(f'{ident} 不是原页原生文字对象')
        parent=shape.getparent();actual=[]
        while parent is not tree:
            if parent is None or parent.tag!='{'+NS['p']+'}grpSp':invalid(f'{ident} 不属于可核验的原页组')
            owner=parent.find('p:nvGrpSpPr/p:cNvPr',NS)
            if owner is None or len(nodes.get(owner.get('id'),()))!=1:invalid(f'{ident} 的组标识不唯一')
            actual.append(int(owner.get('id')));parent=parent.getparent()
        body=shape.find('p:txBody',NS);placeholder=shape.find('p:nvSpPr/p:nvPr/p:ph',NS)
        if path!=actual[::-1] or protected.intersection([ident,*actual]):invalid(f'{ident} 的组路径不符或属于保护对象')
        if (body is None or not any(n.text for n in body.iter('{'+NS['a']+'}t'))
                or body.find('.//a:fld',NS) is not None or body.find('.//a:br',NS) is not None
                or (placeholder is not None and placeholder.get('type') in ('dt','sldNum','ftr','hdr'))):
            invalid(f'{ident} 没有可直接替换的样例文字，或包含必须保留的字段')
        seen.add(ident);actions.append(dict(shapeId=ident,groupPath=list(path),role=role,action=action))
    if not actions:invalid('未声明可改写的原生文字')
    return actions


def _local_overlay_scope(pack, page, profile, selection, original_text,data,root):
    """The insertion region never grants permission to rewrite an unrelated source object."""
    if not selection:return {}
    if not selection.get('preserveSourcePage'):
        if selection.get('sourceTextPolicy') is not None:
            raise ValueError(f'{page.slideId}：原页保护标记与文字策略不一致。')
        return {}
    from pptx import Presentation

    sid=page.slideId
    if selection['sourceSlide'] != page.sourceSlide:
        raise ValueError(f'{sid}：须使用已冻结的原页。')
    kind=selection.get('localOverlayKind')
    if kind and (not page.svg or not any(o.kind == kind for o in page.nativeObjects)):
        raise ValueError(f'{sid}：请在已声明的原页区域内制作可编辑的 {kind}，不能省略图表或改成整页 SVG。')
    policy=selection.get('sourceTextPolicy')
    if policy not in (None,'strict-region','declared-foreground'):
        raise ValueError(f'{sid}：无法识别原页文字权限；请重新适配。')
    if not page.svg and policy is None:
        return {}
    canvas=pack['adaptation'].get('canvas',[1280,720])
    box=_declared_local_box(profile,canvas,selection,sid)

    deck=Presentation(BytesIO(data))
    slide=deck.slides[page.sourceSlide-1]
    sx=deck.slide_width.pt/canvas[0];sy=deck.slide_height.pt/canvas[1]
    x,y,w,h=box; left,top,right,bottom=x*sx,y*sy,(x+w)*sx,(y+h)*sy
    removed=set(page.replaceShapeIds)
    binding=selection.get('nativeChartBinding') or selection.get('nativeContentBinding')
    if binding:removed.discard(binding['shapeId'])  # the chart's frame and animation are retained
    editable=_local_source_ids(slide,profile,removed,(left,top,right,bottom),sid,
                               (t.shapeId for t in page.texts))
    if policy=='declared-foreground':
        verified=verified_foreground_text(pack,profile,data,sid,root)
        if verified!=selection.get('foregroundText'):
            raise ValueError(f'{sid}：冻结的前景角色与原页适配声明不一致；请重新选版。')
        fills={t.shapeId:t.text for t in page.texts}
        for rule in verified:
            ident=rule['shapeId'];action=rule['action'];value=fills.get(ident)
            if (ident not in original_text or value is None or
                    (action=='clear' and value!='') or (action=='rewrite' and not value.strip()) or
                    (action!='clear' and (value==original_text[ident] or (value and not value.strip())))):
                raise ValueError(f'{sid}：原生文字 {ident} ({rule["role"]}) 须按 {action} 原位处理，不可保留样例；若框不适合请先适配该页。')
            editable.add(ident)
    outside={ident:text for ident,text in original_text.items() if ident not in editable}
    if any(t.shapeId in outside and t.text != outside[t.shapeId] for t in page.texts):
        raise ValueError(f'{sid}：区外原生文字未获对应角色授权，不能改写。请先登记该原页文字角色或改选已适配原页。')
    return outside


def _has_local_overlay(page):
    return bool(page.get('svg') and (page.get('layoutSelection') or {}).get('preserveSourcePage'))


def _keeps_source_geometry(page):
    return _has_local_overlay(page) or (page.get('layoutSelection') or {}).get('sourceTextPolicy') in ('declared-foreground','strict-region')


def validate_matched_objects(pack, page, profile, *, selection=None):
    """Require every remaining sample text, including text nested in groups."""
    removed = set(page.replaceShapeIds)
    protected = set(profile.get('protectedTopLevelShapeIds', []))
    if removed & protected or not removed <= set(profile.get('replaceableShapeIds', [])):
        raise ValueError('只能移除原版已声明可替换的对象')
    if page.allowFullCanvas:
        raise ValueError('复用原版时只能在声明的内容区域内新增对象')
    data=base64.b64decode(pack['nativePptxData'])
    if profile['sourceSlide']!=page.sourceSlide:
        raise ValueError(f'{page.slideId}：文字适配对象不属于冻结的原页。')
    selected=selection or {}
    if profile.get('narrativeSlot') and page.svg and not selected.get('narrativeBinding'):
        raise ValueError('该原页空带只接受当前冻结的叙事补充内容，旧版或未授权页不能借用。')
    if selected.get('narrativeDemand') or selected.get('narrativeBinding') or (profile.get('narrativeSlot') and selected.get('sourceTextPolicy')=='declared-foreground'):
        if not selected.get('narrativeBinding'):raise ValueError('叙事原页缺少与实际条件空间一致的冻结能力。')
        from ..narrative_layout import source_plan,check_art
        actual=source_plan(pack,profile,data,selected.get('narrativeDemand'),page.slideId)
        if (actual!=selected['narrativeBinding'] or selected.get('localOverlayBox')!=actual['qualificationBox'] or
                selected.get('sourceTextPolicy')!='declared-foreground' or not selected.get('preserveSourcePage') or selected.get('layoutPlanVersion')!=1):
            raise ValueError(f'{page.slideId}：叙事原组、页级授权或局部空带与冻结不一致。')
        check_art(page,actual)
    if selected.get('dataRole'):
        from ..template_match import business_data_capability
        plan=business_data_capability(pack,profile,data,selected['dataRole'],page.slideId,selected.get('nativeTableDemand'))
        if selected.get('sourceTextPolicy')!='declared-foreground' or any(plan.get(k)!=selected.get(k) for k in ('nativeChartBinding','nativeContentBinding','nativeTableDemand')):
            raise ValueError(f'{page.slideId}：原页操作与冻结业务能力不一致。')
    if selected.get('nativeContentBinding'):
        from .content_frame import authored_table
        if selected.get('dataRole')!='table' or selected.get('sourceTextPolicy')!='declared-foreground' or not selected.get('preserveSourcePage') or selected.get('sourceSlide')!=page.sourceSlide:
            raise ValueError('缺少与原生表一致的冻结能力。')
        authored_table(page,selected['nativeContentBinding'],selected['nativeTableDemand'])
    elif selected.get('nativeChartBinding') or ((profile.get('nativeChartSlot') or profile.get('nativeContentSlot')) and page.svg and selected.get('sourceTextPolicy')!='strict-region'):
        from .chart_binding import check_authored
        expected=plan.get('nativeChartBinding') if selected.get('dataRole') else None
        if (expected!=selected.get('nativeChartBinding') or selected.get('sourceTextPolicy')!='declared-foreground'
                or not selected.get('dataRole') or selected.get('sourceSlide')!=profile['sourceSlide'] or not selected.get('preserveSourcePage')):
            raise ValueError(f'{page.slideId}：须用冻结的图表框原位绑定，不移除原图框。')
        check_authored(page,expected)
    with zipfile.ZipFile(BytesIO(data)) as archive:
        root = _source_slide_root(archive, page.sourceSlide)
    from .native_template import paragraph_text
    originals = {}
    for obj in root.find('p:cSld/p:spTree', NS):
        ident = obj.find('.//p:cNvPr', NS)
        if ident is None or int(ident.get('id')) in removed | protected:
            continue
        for shape in obj.iter('{'+NS['p']+'}sp'):
            body = shape.find('p:txBody', NS)
            if body is not None and ''.join(body.itertext()).strip():
                ident=int(shape.find('p:nvSpPr/p:cNvPr', NS).get('id'))
                originals[ident]='\n'.join(paragraph_text(p) for p in body.findall('a:p',NS))
    required=set(originals)
    actual = {t.shapeId for t in page.texts}
    unchanged=set(_local_overlay_scope(pack,page,profile,selection,originals,data,root))
    if required-unchanged != actual-unchanged or len(actual) != len(page.texts):
        raise ValueError(f'{page.slideId}：请逐一填写保留的原生文字对象。缺少 {sorted(required-actual-unchanged)}，多余 {sorted(actual-required)}，ID 不可重复')


def validate_page(pack,page,*,explicit_objects=False):
    profile=next((p for p in pack['adaptation']['pages'] if p['sourceSlide']==page.sourceSlide),None)
    if not profile:raise ValueError('请选择本套模板已声明的实际页面')
    if explicit_objects:
        from pptx import Presentation
        deck=Presentation(BytesIO(base64.b64decode(pack['nativePptxData'])))
        known={shape.shape_id for shape in deck.slides[page.sourceSlide-1].shapes}
        if len(page.replaceShapeIds)!=len(set(page.replaceShapeIds)) or not set(page.replaceShapeIds)<=known:raise ValueError('请选择原页实际存在的顶层对象ID')
    elif page.allowFullCanvas or not set(page.replaceShapeIds)<=set(profile.get('replaceableShapeIds',[])):
        raise ValueError('只能替换适配清单中明确声明的内容对象；原版设计层保持')
    if page.nativeObjects and not page.svg:raise ValueError('原生图表/表格需要SVG中的对应占位标记')
    if page.svg:
        root=E.fromstring(page.svg.encode(),E.XMLParser(resolve_entities=False,no_network=True))
        if not root.get('viewBox'):root.set('viewBox','0 0 '+' '.join(map(str,pack['adaptation'].get('canvas',[1280,720]))))
        root.set('lang',root.get('lang','zh-CN'))
        root.set('font-family',root.get('font-family',pack.get('theme',{}).get('typography',{}).get('body','Microsoft YaHei')))
        # Guard the actual template content area, not a universal header/footer frame.
        region=([0,0,*pack['adaptation'].get('canvas',[1280,720])] if explicit_objects and page.allowFullCanvas else profile.get('contentBox'))
        if not region:raise ValueError('本页尚未声明新增内容区域；请填充原文字对象')
        x,y,w,h=region
        objects={item.id:item for item in page.nativeObjects}
        for node in root:
            if not isinstance(node.tag,str):continue
            bounds=node.get('data-pptx-bounds')
            if E.QName(node).localname in ('defs','metadata','title','desc'):continue
            item=objects.get(node.get('data-workbench-object'))
            if not bounds and item:
                bounds=' '.join(str(v) for v in (item.box.x,item.box.y,item.box.w,item.box.h))
                node.set('data-pptx-bounds',bounds)
            if not bounds:raise ValueError('新增内容根组需要实际data-pptx-bounds，用于保护原版区域')
            bx,by,bw,bh=map(float,bounds.replace(',',' ').split())
            if not all(math.isfinite(v) for v in (bx,by,bw,bh)) or bw<0 or bh<0 or bx<x-.5 or by<y-.5 or bx+bw>x+w+.5 or by+bh>y+h+.5:
                raise ValueError('新增内容超出本模板声明的内容区域')
        page.svg=E.tostring(root,encoding='unicode')
    return profile


def normalize_content_type_defaults(types):
    """OPC Default extensions compare case-insensitively, including cloned parts."""
    defaults={}
    for node in list(types):
        if E.QName(node).localname!='Default':continue
        extension=node.get('Extension','').lower()
        standard=mimetypes.guess_type('part.'+extension,strict=False)[0]
        if standard and node.get('ContentType','').lower()=='image/.'+extension:
            node.set('ContentType',standard)
        if extension not in defaults:
            defaults[extension]=node
            continue
        existing=defaults[extension]
        old_type=existing.get('ContentType','').lower()
        new_type=node.get('ContentType','').lower()
        if old_type!=new_type:
            raise ValueError('内容类型扩展名冲突，无法确定安全类型: '+extension)
        types.remove(node)
    return types


def _rels(part):
    return posixpath.join(posixpath.dirname(part),'_rels',posixpath.basename(part)+'.rels')


def graft_content(entries,overlay,slide_map,independent_pages=(),preserve_background=(),*,hybrid_pages=(),local_layer=None,bindings=None):
    """Copy reachable native OOXML objects, including charts and their workbooks.

    Imported parts get a separate namespace; original media/master/layout/theme bytes
    are never rewritten. This is package plumbing, not another PPT authoring engine.
    """
    with zipfile.ZipFile(overlay) as source:
        types=E.fromstring(entries['[Content_Types].xml']);incoming=E.fromstring(source.read('[Content_Types].xml'))
        defaults={v.get('Extension'):v.get('ContentType') for v in incoming if E.QName(v).localname=='Default'}
        overrides={v.get('PartName').lstrip('/'):v.get('ContentType') for v in incoming if E.QName(v).localname=='Override'}
        copied={}
        def copy_part(part):
            if part in copied:return copied[part]
            dest=posixpath.join(posixpath.dirname(part),'adapted-'+posixpath.basename(part));copied[part]=dest
            if dest in entries:raise ValueError('适配包资源命名冲突')
            entries[dest]=source.read(part)
            E.SubElement(types,'{'+CT+'}Override',PartName='/'+dest,ContentType=overrides.get(part) or defaults[part.rsplit('.',1)[-1]])
            relname=_rels(part)
            if relname in source.namelist():
                root=E.fromstring(source.read(relname))
                for rel in root:
                    if rel.get('TargetMode')=='External':continue
                    target=posixpath.normpath(posixpath.join(posixpath.dirname(part),rel.get('Target')))
                    rel.set('Target',posixpath.relpath(copy_part(target),posixpath.dirname(dest)))
                entries[_rels(dest)]=E.tostring(root,xml_declaration=True,encoding='utf-8')
            return dest
        for index,output_index in enumerate(slide_map,1):
            part=f'ppt/slides/slide{output_index}.xml';root=E.fromstring(entries[part]);tree=root.find('p:cSld/p:spTree',NS)
            overlay_part=f'ppt/slides/slide{index}.xml';other=E.fromstring(source.read(overlay_part))
            if output_index in independent_pages:
                for shape in list(tree):
                    if E.QName(shape).localname not in ('nvGrpSpPr','grpSpPr'):tree.remove(shape)
                root.set('showMasterSp','1' if output_index in hybrid_pages else '0')
                if output_index not in preserve_background:
                    current_bg=root.find('p:cSld/p:bg',NS)
                    if current_bg is not None:current_bg.getparent().remove(current_bg)
                    incoming_bg=other.find('p:cSld/p:bg',NS)
                    if incoming_bg is not None:root.find('p:cSld',NS).insert(0,deepcopy(incoming_bg))
                timing=root.find('p:timing',NS)
                if timing is not None:root.remove(timing)
            relroot=E.fromstring(entries[_rels(part)])
            relationships={r.get('Id'):r for r in E.fromstring(source.read(_rels(overlay_part)))}
            binding=(bindings or {}).get(output_index)
            if binding:
                from .chart_binding import frame_ref,output_chart
                # Keep the exact original graphicFrame XML, transform, identity, z-order and timing.
                # Only this slide's internal relation changes; source chart parts shared by another
                # slide remain untouched. Old disconnected sample packages are pruned below.
                frame,original_id=frame_ref(root,binding['shapeId'])
                old=[r for r in relroot if r.get('Id')==original_id and r.get('Type')==NS['r']+'/chart' and r.get('TargetMode','Internal')=='Internal']
                if len(old)!=1:raise ValueError('原图表关系不唯一')
                if binding.get('outputKind')=='table':
                    from .content_frame import native_table_data
                    pres=E.fromstring(source.read('ppt/presentation.xml'));sz=pres.find('p:sldSz',NS)
                    gd=native_table_data(other,binding,binding['tableDemand'],binding['canvas'],(int(sz.get('cx')),int(sz.get('cy'))))
                    original=frame.find('a:graphic/a:graphicData',NS);original.getparent().replace(original,gd)
                    relroot.remove(old[0]);entries[part]=E.tostring(root,xml_declaration=True,encoding='UTF-8',standalone=True)
                else:
                    new_chart=output_chart(source,overlay_part,other,binding)
                    old[0].set('Target',posixpath.relpath(copy_part(new_chart),posixpath.dirname(part)))
                entries[_rels(part)]=E.tostring(relroot,xml_declaration=True,encoding='utf-8',standalone=True)
                continue
            remap={};next_id=max(int(n.get('id')) for n in root.findall('.//p:cNvPr',NS))+1
            shapes=[deepcopy(shape) for shape in other.find('p:cSld/p:spTree',NS) if E.QName(shape).localname not in ('nvGrpSpPr','grpSpPr')]
            insert_at=(local_layer or {}).get(output_index)
            ids={}
            for shape in shapes:
                for node in shape.findall('.//p:cNvPr',NS):
                    original=node.get('id')
                    if original in ids:raise ValueError('叠加页含重复对象ID')
                    ids[original]=str(next_id);node.set('id',str(next_id));next_id+=1
            for shape in shapes:
                for node in shape.xpath('.//a:stCxn|.//a:endCxn',namespaces=NS):
                    old=node.get('id')
                    if old not in ids:raise ValueError('连接线端点未指向叠加页内对象')
                    node.set('id',ids[old])
                for n in shape.iter():
                    for key,value in list(n.attrib.items()):
                        if not key.startswith('{'+NS['r']+'}'):continue
                        if value not in remap:
                            rel=deepcopy(relationships[value]);new='rIdAdapted'+str(len(remap)+1);remap[value]=new;rel.set('Id',new)
                            if rel.get('TargetMode')!='External':
                                target=posixpath.normpath(posixpath.join(posixpath.dirname(overlay_part),rel.get('Target')))
                                rel.set('Target',posixpath.relpath(copy_part(target),posixpath.dirname(part)))
                            relroot.append(rel)
                        n.set(key,remap[value])
                if insert_at is None:tree.append(shape)
                else:
                    tree.insert(insert_at,shape);insert_at+=1
            entries[part]=E.tostring(root,xml_declaration=True,encoding='utf-8',standalone=True)
            entries[_rels(part)]=E.tostring(relroot,xml_declaration=True,encoding='utf-8',standalone=True)
        entries['[Content_Types].xml']=E.tostring(types,xml_declaration=True,encoding='utf-8')


def validate_overlay_geometry(pack,pages,overlay,overlay_pages):
    """Check actual emitted native objects, not model-declared group bounds."""
    from pptx import Presentation
    from .native_template import NS
    from ..office_bridge import walk_native_shapes
    source=Presentation(BytesIO(base64.b64decode(pack['nativePptxData'])))
    deck=Presentation(overlay)
    if (source.slide_width,source.slide_height)!=(deck.slide_width,deck.slide_height):
        raise ValueError('模板与SVG原生页画布尺寸不一致；当前不支持该尺寸的混排')
    canvas=pack['adaptation'].get('canvas',[1280,720]);sx=source.slide_width.pt/canvas[0];sy=source.slide_height.pt/canvas[1]
    if len(deck.slides)!=len(overlay_pages):raise ValueError('叠加页数与页面映射不一致')
    for slide,number in zip(deck.slides,overlay_pages):
        page=pages[number-1]
        if _has_local_overlay(page):
            selection=page['layoutSelection']
            if page.get('allowFullCanvas') or page.get('pageMode')=='svg-native' or selection.get('sourceSlide')!=page['sourceSlide']:
                raise ValueError(f"{page['slideId']}：局部替换须使用已冻结的原页与内容区。")
            profile=next(p for p in pack['adaptation']['pages'] if p['sourceSlide']==page['sourceSlide'])
            region=_declared_local_box(profile,canvas,selection,page['slideId'])
        elif page.get('pageMode')=='svg-native' or page.get('allowFullCanvas'):region=[0,0,*canvas]
        else:
            profile=next(p for p in pack['adaptation']['pages'] if p['sourceSlide']==page['sourceSlide'])
            region=profile.get('contentBox')
            if not region:raise ValueError('模板页缺少允许叠加的内容区域')
        x,y,w,h=region;left,top,right,bottom=x*sx,y*sy,(x+w)*sx,(y+h)*sy
        occupied=[]
        slot=(page.get('layoutSelection') or {}).get('nativeContentBinding')
        if slot:
            from .content_frame import native_table_data
            native_table_data(slide._element,slot,page['layoutSelection']['nativeTableDemand'],canvas,(deck.slide_width,deck.slide_height))
            continue
        binding=(page.get('layoutSelection') or {}).get('nativeChartBinding')
        if binding:
            # No overlay artwork is inserted when re-binding. Grafting independently validates
            # the converted slide has exactly one chart, correct type and live workbook.
            # The source graphicFrame, not this intermediate chart's box, defines final geometry.
            if len(slide.shapes)!=1 or not slide.shapes[0].has_chart:
                raise ValueError('原位图表绑定不可带额外前景形状')
            continue
        if _has_local_overlay(page):
            # compose inserts at the first removed source object. Only shapes
            # below it can be covered (all shapes if the overlay has no anchor).
            original=source.slides[page['sourceSlide']-1]
            removed=set(page.get('replaceShapeIds', []))
            if removed:
                fills=(r['shapeId'] for key in ('texts','pictureFills') for r in page.get(key,()))
                _local_source_ids(original,profile,removed,(left,top,right,bottom),page['slideId'],fills)
            by_element={obj._element:obj for obj in original.shapes}
            for node in original.shapes._spTree:
                if node.tag in ('{'+NS['p']+'}nvGrpSpPr','{'+NS['p']+'}grpSpPr'):continue
                root=by_element.get(node)
                if root is None:raise ValueError(f"{page['slideId']}：原页含无法核验的顶层对象。")
                if root.shape_id in removed:break
                for obj,bounds,_,_ in _source_nodes(root):
                    if bounds is None:
                        raise ValueError(f"{page['slideId']}：原对象「{obj.name}」的范围无法核验；请先适配该原页。")
                    if obj.shape_type!=6:
                        occupied.append((*bounds,obj.name))
        # Rotated/flipped groups require a transform-aware importer; reject them
        # rather than report a false geometric pass.
        for group in slide._element.xpath('.//p:grpSp'):
            transform=group.find('p:grpSpPr/a:xfrm',NS)
            if transform is not None and (int(transform.get('rot','0')) or transform.get('flipH') in ('1','true') or transform.get('flipV') in ('1','true')):
                raise ValueError('叠加页含旋转或翻转组合，当前无法可靠核验实际区域')
        for shape,_,transform,bounds in walk_native_shapes(slide.shapes):
            if bounds is None:raise ValueError('叠加对象缺少可核验几何')
            bx,by,bw,bh=bounds
            if page.get('hybridBackground') and bw>=right-left-.5 and bh>=bottom-top-.5 and (
                    shape._element.find('p:spPr/a:solidFill',NS) is not None or shape._element.tag=='{'+NS['p']+'}pic'):
                raise ValueError('混合页前景覆盖了原生背景')
            rotation=float(getattr(shape,'rotation',0) or 0)
            if rotation:
                if abs(transform[0]-transform[1])>1e-9:raise ValueError('非等比组合内的旋转对象无法可靠核验实际区域')
                radians=math.radians(rotation);rw=abs(bw*math.cos(radians))+abs(bh*math.sin(radians));rh=abs(bw*math.sin(radians))+abs(bh*math.cos(radians));bx+=(bw-rw)/2;by+=(bh-rh)/2;bw,bh=rw,rh
            if bx<left-0.5 or by<top-0.5 or bx+bw>right+0.5 or by+bh>bottom+0.5:
                raise ValueError('叠加页实际原生对象超出允许区域: '+str(shape.name))
            overlap=next((name for ll,tt,rr,bb,name in occupied if bx<rr and bx+bw>ll and by<bb and by+bh>tt),None)
            if overlap is not None:
                raise ValueError(f"{page['slideId']}：局部内容会遮住保留的原对象「{overlap}」；请重选已声明的安全内容区或先适配此页。")


def crop_for_frame(size,frame):
    """Return centered crop fractions for a native picture frame."""
    from ..photo_crop import centered_crop
    return centered_crop(size,(frame.width,frame.height))


def bind_photo(slide,shape_id,image,*,alt_text=None,crop=None):
    """Replace a native picture while retaining its frame and package design."""
    from pptx.parts.image import Image,ImagePart
    from pptx.opc.packuri import PackURI
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    from pptx.oxml.ns import qn
    matches=[shape for shape in slide.shapes if shape.shape_id==shape_id]
    if len(matches)!=1 or matches[0].shape_type!=MSO_SHAPE_TYPE.PICTURE:
        raise ValueError("Picture slot must be an actual top-level native picture")
    shape=matches[0];element=shape._element;blip_fill=element.find('p:blipFill',NS)
    blip=blip_fill.find('a:blip',NS) if blip_fill is not None else None
    if blip is None:raise ValueError("Picture slot has no native image relationship")
    picture=Image.from_blob(image);package=slide.part.package
    digest=sha256(image).hexdigest();ext=picture.ext
    partnames={str(part.partname) for part in package.iter_parts()}
    stem='picture-'+digest[:20];name=f'/ppt/media/{stem}.{ext}';suffix=1;existing=None
    while name in partnames:
        existing=next(part for part in package.iter_parts() if str(part.partname)==name)
        if existing.blob==image:break
        name=f'/ppt/media/{stem}-{suffix}.{ext}';suffix+=1;existing=None
    if existing is None:
        image_part=ImagePart(PackURI(name),picture.content_type,package,image,picture.filename)
    else:image_part=existing
    embed=qn('r:embed');old={node.get(embed) for node in blip.iter() if node.get(embed)}
    rid=slide.part.relate_to(image_part,'http://schemas.openxmlformats.org/officeDocument/2006/relationships/image')
    blip.set(embed,rid)
    # Remove WDP editing layers and image effects but keep the native fill/frame.
    for child in list(blip):blip.remove(child)
    transform=element.find('p:spPr/a:xfrm',NS)
    if transform is not None:
        transform.attrib.pop('flipH',None);transform.attrib.pop('flipV',None)
    if alt_text is not None:element.find('p:nvPicPr/p:cNvPr',NS).set('descr',alt_text)
    if crop:
        from ..photo_crop import crop_plan
        actual=crop_plan(picture.size,(shape.width,shape.height),crop.get('subjectBox'),zoom=crop.get('zoom',False))
        if (actual['status']=='incompatible' or actual['visibleBox']!=crop['visibleBox'] or
                crop.get('sha256',digest)!=digest):
            raise ValueError('照片、主体或原生图框与选版不一致，未写入错误裁切。')
        left,top,right,bottom=actual['visibleBox']
    else:
        left,top,right,bottom=crop_for_frame(picture.size,shape)
    src=blip_fill.find('a:srcRect',NS)
    if src is None:src=E.Element('{'+NS['a']+'}srcRect');blip.addnext(src)
    for key,value in (('l',left),('t',top),('r',1-right),('b',1-bottom)):
        if value:src.set(key,str(round(value*100000)))
        else:src.attrib.pop(key,None)
    if not src.attrib:blip_fill.remove(src)
    referenced={value for node in slide._element.iter() for key,value in node.attrib.items() if key.startswith('{'+NS['r']+'}')}
    for old_rid in old:
        if old_rid not in referenced and old_rid in slide.part.rels:slide.part.drop_rel(old_rid)


def bind_pictures(deck,pages,profiles,assets):
    """Bind requested assets only to declared, unprotected native picture slots."""
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    profile_map={profile['sourceSlide']:profile for profile in profiles}
    for index,page in enumerate(pages):
        if _keeps_source_geometry(page):continue  # Native foreground fills never restyle original objects.
        requests=page.get('pictureFills') or []
        profile=profile_map.get(page['sourceSlide'])
        if not requests and (not profile or not profile.get('pictureSlots') or page.get('pageMode')=='svg-native'):continue
        if profile is None:raise ValueError("Picture page has no template adaptation profile")
        declared={slot['shapeId'] for slot in profile.get('pictureSlots',[])}
        protected=set(profile.get('protectedTopLevelShapeIds',[]))
        from ..office_bridge import walk_native_shapes
        slide=deck.slides[index]
        top_level={shape.shape_id:shape for shape in slide.shapes}
        actual={shape.shape_id:shape for shape,_,_,_ in walk_native_shapes(slide.shapes)}
        for request in requests:
            shape_id=request['shapeId'];asset_id=request['assetId']
            if shape_id not in declared or shape_id in protected:
                raise ValueError("Picture replacement requires a declared, unprotected native slot")
            if shape_id not in top_level or top_level[shape_id].shape_type!=MSO_SHAPE_TYPE.PICTURE:
                raise ValueError("Picture slot must be an actual top-level native picture")
            if asset_id not in assets or not isinstance(assets[asset_id],bytes):
                raise ValueError("Picture assets must be supplied as verified original bytes")
            selected=page.get('layoutSelection') or {}
            crop=selected.get('photoCrop')
            if crop and (selected.get('pictureShapeId')!=shape_id or selected.get('imageAssetId')!=asset_id
                         or crop.get('assetId',asset_id)!=asset_id):
                raise ValueError('照片裁切与已选原生图框不一致。')
            bind_photo(slide,shape_id,assets[asset_id],alt_text=request.get('altText',''),crop=crop)
        title_id=profile.get('title')
        if profile.get('titleWidthPt') and title_id in actual:
            title=actual[title_id];center=title.left+title.width//2
            title.width=Pt(profile['titleWidthPt']);title.left=center-title.width//2
            rule=((page.get('layoutSelection') or {}).get('photoText') or {}).get('titleTracking')
            if rule and rule==profile.get('titleTracking'):
                from ..photo_crop import title_tracking
                spacing=title_tracking(title.text,title.width.pt,rule)
                if spacing is not None and spacing<rule['trackingPt']:
                    for props in title._element.findall('p:txBody/a:p/a:r/a:rPr',NS):
                        if int(props.get('sz','0'))==rule['fontPt']*100 and int(props.get('spc','0'))==rule['trackingPt']*100:
                            props.set('spc',str(round(spacing*100)))
        for shape_id,ink in profile.get('bodyInk',{}).items():
            shape=actual.get(int(shape_id))
            if shape is not None and shape.has_text_frame:
                color=RGBColor.from_string(ink)
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:run.font.color.rgb=color


def _sync_bound_pages(entries,saved,slide_count):
    """Merge changed slides, relationships and media without overwriting media."""
    with zipfile.ZipFile(saved) as archive:
        names=set(archive.namelist())
        for index in range(1,slide_count+1):
            part=f'ppt/slides/slide{index}.xml';relpart=_rels(part)
            if part not in names:continue
            root=E.fromstring(archive.read(part))
            rels=E.fromstring(archive.read(relpart)) if relpart in names else E.Element('{'+REL+'}Relationships')
            for rel in rels:
                if rel.get('TargetMode')=='External' or (not rel.get('Type','').endswith('/image') and not rel.get('Type','').endswith('/hdphoto')):continue
                target=posixpath.normpath(posixpath.join(posixpath.dirname(part),rel.get('Target'))).lstrip('/')
                if target not in names:continue
                blob=archive.read(target)
                if target in entries and entries[target]!=blob:
                    base,ext=posixpath.splitext(posixpath.basename(target));digest=sha256(blob).hexdigest()[:20]
                    candidate=f'ppt/media/{base}-{digest}{ext}';number=1
                    while candidate in entries and entries[candidate]!=blob:
                        candidate=f'ppt/media/{base}-{digest}-{number}{ext}';number+=1
                    target=candidate;rel.set('Target',posixpath.relpath(target,posixpath.dirname(part)))
                entries[target]=blob
            entries[part]=E.tostring(root,xml_declaration=True,encoding='utf-8',standalone=True)
            if relpart in names:entries[relpart]=E.tostring(rels,xml_declaration=True,encoding='utf-8')
        types=E.fromstring(entries['[Content_Types].xml']);incoming=E.fromstring(archive.read('[Content_Types].xml'))
        known={(node.tag,node.get('PartName') or node.get('Extension')) for node in types}
        for node in incoming:
            key=(node.tag,node.get('PartName') or node.get('Extension'))
            if key not in known and (not node.get('PartName') or node.get('PartName').lstrip('/') in entries):
                types.append(deepcopy(node));known.add(key)
        entries['[Content_Types].xml']=E.tostring(types,xml_declaration=True,encoding='utf-8')


def apply_text_overrides(root,profile,removed,text_widths_only):
    authorized_text={x['shapeId'] for x in profile.get('foregroundText',[])}
    for edit in profile.get('textBoxOverrides',[]):
        if edit['shapeId'] in removed or (text_widths_only and edit['shapeId'] not in authorized_text):continue
        shape=next(s for s in root.findall('.//p:sp',NS) if s.find('p:nvSpPr/p:cNvPr',NS).get('id')==str(edit['shapeId']))
        transform=shape.find('p:spPr/a:xfrm',NS)
        if 'widthPt' in edit:transform.find('a:ext',NS).set('cx',str(round(edit['widthPt']*12700)))
        if edit.get('name') and not text_widths_only:shape.find('p:nvSpPr/p:cNvPr',NS).set('name',edit['name'])


def compose(pack,pages,folder,overlay=None,overlay_pages=(),outline=(),*,strict_geometry=False,picture_assets=None,component_library=None,material_folder=None):
    # Recheck new frozen permissions at the final package boundary, not only at the model tool.
    # Old receipts retain their historical contract. A no-overlay fill also keeps source animations.
    profiles={p['sourceSlide']:p for p in pack['adaptation']['pages']}
    bindings={}
    for output_index,row in enumerate(pages,1):
        selected=row.get('layoutSelection') or {}
        if selected.get('narrativeBinding') and (not overlay or list(overlay_pages).count(output_index)!=1):
            raise ValueError('叙事约束区缺少已转换的实际可编辑文字。')
        if row.get('hybridBackground'):
            spec=hybrid_background(pack,cover=row['hybridBackground'].get('layeredCover',False))
            if (row['hybridBackground']!=spec or row['sourceSlide']!=spec['sourceSlide']
                    or row.get('pageMode')!='svg-native' or not row.get('preserveTemplateBackground')
                    or not overlay or list(overlay_pages).count(output_index)!=1):
                raise ValueError('混合页需要冻结原生背景和唯一的透明前景')
        if selected.get('nativeContentBinding'):
            if not overlay or list(overlay_pages).count(output_index)!=1:raise ValueError('原位内容框缺少本页唯一最终原生表。')
            if not selected.get('nativeTableDemand'):raise ValueError('原位表格缺少冻结来源行列。')
            bindings[output_index]=dict(selected['nativeContentBinding'],tableDemand=selected['nativeTableDemand'],canvas=pack['adaptation'].get('canvas',[1280,720]))
        if selected.get('nativeChartBinding'):
            if not overlay or list(overlay_pages).count(output_index)!=1:
                raise ValueError('原位图表绑定缺少本页唯一的已生成图表')
            bindings[output_index]=selected['nativeChartBinding']
        if (profiles[row['sourceSlide']].get('nativeChartSlot') or profiles[row['sourceSlide']].get('nativeContentSlot')) and row.get('svg') and not selected and row.get('pageMode')!='svg-native':
            raise ValueError('本页缺少冻结的图表槽能力；不使用原件作盲替换。')
        if ((profiles[row['sourceSlide']].get('narrativeSlot') and row.get('svg') and row.get('pageMode')!='svg-native') or selected.get('sourceTextPolicy') is not None or selected.get('dataRole') or selected.get('nativeChartBinding') or selected.get('nativeContentBinding')
                or ((profiles[row['sourceSlide']].get('nativeChartSlot') or profiles[row['sourceSlide']].get('nativeContentSlot')) and row.get('svg') and row.get('pageMode')!='svg-native')):
            page=TemplatePage.model_validate({k:v for k,v in row.items() if k in TemplatePage.model_fields})
            if row.get('pageMode')=='svg-native' or row.get('pictureFills'):
                raise ValueError(f'{page.slideId}：原页文字模式不能重绘整页或替换未授权图片。')
            validate_matched_objects(pack,page,profiles[page.sourceSlide],selection=selected)
            if selected.get('layoutPlanVersion'):
                from .layout_plan import validate_art
                validate_art(row.get('compositionPlan'),selected,page,pack)
            elif row.get('compositionPlan'):raise ValueError('原页无本修订的前景布局权限')
    if overlay and (strict_geometry or any((p.get('layoutSelection') or {}).get('narrativeBinding') for p in pages)):validate_overlay_geometry(pack,pages,overlay,overlay_pages)
    sys.path.insert(0,str(APP/'vendor/ppt-master/scripts'))
    from pptx_ooxml.clone import clone_presentation_slides
    folder.mkdir(parents=True,exist_ok=True);source=folder/'original.pptx';source.write_bytes(base64.b64decode(pack['nativePptxData']))
    target=folder/'adapted.pptx'
    clone_presentation_slides(source,tuple(p['sourceSlide'] for p in pages),target)
    with zipfile.ZipFile(target) as archive:entries={n:archive.read(n) for n in archive.namelist()}
    local_layer={}
    for index,page in enumerate(pages,1):
        if page.get('pageMode')=='svg-native':continue
        part=f'ppt/slides/slide{index}.xml'
        fit=profiles[page['sourceSlide']].get('textFit') if pack.get('provenance',{}).get('runtime') else None
        complete=not (page.get('explicitObjects',False) or _keeps_source_geometry(page))
        root=E.fromstring(fill_slide(entries[part],page['texts'],complete=complete,fit=fit))
        removed=set(page['replaceShapeIds']);discarded=set()
        if index in bindings:removed.discard(bindings[index]['shapeId'])
        for shape in list(root.find('p:cSld/p:spTree',NS)):
            ident=shape.find('.//p:cNvPr',NS)
            if ident is not None and int(ident.get('id')) in removed:
                if _has_local_overlay(page) and index not in local_layer:
                    # Keep badge/brand elements above the replaced content in their original z-order.
                    local_layer[index]=shape.getparent().index(shape)
                for node in shape.iter():discarded.update(v for k,v in node.attrib.items() if k.startswith('{'+NS['r']+'}'))
                shape.getparent().remove(shape)
        # The current production route delivers static editable slides. A source
        # animation cannot keep targeting a replaced sample object: Office rejects
        # such packages even though XML parsers can read them.
        timing=root.find('p:timing',NS)
        if timing is not None and removed and not _keeps_source_geometry(page):root.remove(timing)
        relroot=E.fromstring(entries[_rels(part)])
        referenced={value for node in root.iter() for key,value in node.attrib.items() if key.startswith('{'+NS['r']+'}')}
        for rel in list(relroot):
            if rel.get('Id') in discarded and rel.get('Id') not in referenced:relroot.remove(rel)
        entries[part]=E.tostring(root,xml_declaration=True,encoding='utf-8',standalone=True)
        entries[_rels(part)]=E.tostring(relroot,xml_declaration=True,encoding='utf-8',standalone=True)
        profile=next(p for p in pack['adaptation']['pages'] if p['sourceSlide']==page['sourceSlide'])
        narrative=(page.get('layoutSelection') or {}).get('narrativeBinding')
        if narrative:
            from ..narrative_layout import apply_ink
            apply_ink(root,narrative)
            entries[part]=E.tostring(root,xml_declaration=True,encoding='utf-8',standalone=True)
        text_widths_only=bool((index in bindings or narrative) and profile.get('applyDeclaredTextWidths') is True)
        plan=page.get('compositionPlan')
        if plan and plan.get('moves'):
            from .layout_plan import apply_moves
            apply_moves(root,plan,page['layoutSelection'],pack,profile)
            entries[part]=E.tostring(root,xml_declaration=True,encoding='utf-8',standalone=True)
        selection=page.get('layoutSelection') or {}
        if selection.get('titleFrame'):
            from .foreground import expand_title
            expand_title(root,selection,pack,profile)
            if selection.get('alignedRow'):
                from .foreground import apply_row_style
                apply_row_style(root,selection,profile,plan)
            entries[part]=E.tostring(root,xml_declaration=True,encoding='utf-8',standalone=True)
        if _keeps_source_geometry(page) and not text_widths_only:continue
        apply_text_overrides(root,profile,removed,text_widths_only)
        entries[part]=E.tostring(root,xml_declaration=True,encoding='utf-8',standalone=True)
    if overlay:graft_content(entries,overlay,overlay_pages,{i for i,p in enumerate(pages,1) if p.get('pageMode')=='svg-native'},{i for i,p in enumerate(pages,1) if p.get('preserveTemplateBackground')},hybrid_pages={i for i,p in enumerate(pages,1) if p.get('hybridBackground')},local_layer=local_layer,bindings=bindings)
    # Work only after grafting, while original native group identities are still present.
    artwork={}
    for index,page in enumerate(pages,1):
        selected=page.get('layoutSelection') or {}
        if not selected.get('nativeArtwork'):continue
        from .native_art import inventory,choices,apply,AssetPlan
        spec=inventory(pack,selected)
        if spec!=selected['nativeArtwork'] or page['sourceSlide']!=spec['sourceSlide']:
            raise ValueError('组件清单与冻结原件不一致')
        key=page['assetPlan'].get('componentId')
        if key:
            from .components import transplant
            if (key not in (component_library or {}) or page['assetPlan']['mainSource']!='native'
                    or page['assetPlan'].get('optionalArtwork')):
                raise ValueError('跨套组件绑定与冻结清单不符')
            actions={item['key']:'keep' for item in spec['optional']}
        else:
            actions=choices(AssetPlan.model_validate(page['assetPlan']),spec)
        part=f'ppt/slides/slide{index}.xml'
        root=E.fromstring(entries[part])
        artwork[page['slideId']]=apply(root,spec,actions)
        if selected.get('decisionTextFit')==1:
            from .native_art import fit_decision_text
            fit_decision_text(root,spec,actions)
        if key:
            artwork[page['slideId']]=transplant(root,page,component_library[key]['xml'],component_library)
        entries[part]=E.tostring(root,xml_declaration=True,encoding='utf-8',standalone=True)
    if artwork:
        from ..runtime import write_json
        write_json(folder/'native-artwork.json',artwork)
    # Notes are actual OOXML notes, not just project metadata. Keep every source
    # design part byte-for-byte; take only note-related changes from python-pptx.
    photo_profiles = {profile['sourceSlide'] for profile in pack['adaptation']['pages'] if profile.get('pictureSlots')}
    apply_photo_style = any((picture_assets and page.get('pictureFills')) or (page['sourceSlide'] in photo_profiles and
                            page.get('pageMode') != 'svg-native') for page in pages if not _keeps_source_geometry(page))
    if outline or apply_photo_style or material_folder is not None:
        from pptx import Presentation
        stream=BytesIO()
        with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as archive:
            for name,data in entries.items():archive.writestr(name,data)
        deck=Presentation(BytesIO(stream.getvalue()))
        if apply_photo_style:
            bind_pictures(deck,pages,pack['adaptation'].get('pages',[]),picture_assets or {})
        if material_folder is not None:
            from .native_illustration import apply_native
            apply_native(deck,pages,pack,folder,material_folder)
        for slide,page,fill in zip(deck.slides,outline,pages):
            notes_text=page.get('notes','')
            if not (fill.get('layoutSelection') or {}).get('speakerNotesOnly'):
                notes_text+='\n\n来源与适配依据保存在任务收据中。'
            slide.notes_slide.notes_text_frame.text=notes_text
        saved=BytesIO();deck.save(saved)
        with zipfile.ZipFile(saved) as notes:
            for name in notes.namelist():
                if name.startswith(('ppt/notesSlides/','ppt/notesMasters/','ppt/slides/_rels/')) or name not in entries:entries[name]=notes.read(name)
            for part,tag in [('ppt/presentation.xml','p:notesMasterIdLst')]:
                old=E.fromstring(entries[part]);new=E.fromstring(notes.read(part)).find(tag,NS)
                if new is not None and old.find(tag,NS) is None:
                    masters=old.find('p:sldMasterIdLst',NS);old.insert(list(old).index(masters)+1 if masters is not None else 0,new)
                    entries[part]=E.tostring(old,xml_declaration=True,encoding='utf-8')
            entries['ppt/_rels/presentation.xml.rels']=notes.read('ppt/_rels/presentation.xml.rels')
            types=E.fromstring(entries['[Content_Types].xml']);known={(v.tag,v.get('PartName') or v.get('Extension')) for v in types}
            for node in E.fromstring(notes.read('[Content_Types].xml')):
                if (node.tag,node.get('PartName') or node.get('Extension')) not in known:types.append(node)
            entries['[Content_Types].xml']=E.tostring(types,xml_declaration=True,encoding='utf-8')
        # Apply picture relationship/media sync after importing the note-related package parts.
        if apply_photo_style or material_folder is not None:
            _sync_bound_pages(entries,saved,len(pages))
    # A cover may carry background music and sample pictures even after all
    # foreground shapes have gone. Keep layout, notes and referenced artwork.
    for index,page in enumerate(pages,1):
        if not (page.get('hybridBackground') or {}).get('layeredCover'):continue
        part=f'ppt/slides/slide{index}.xml'
        root=E.fromstring(entries[part])
        used={v for node in root.iter() for k,v in node.attrib.items() if k.startswith('{'+NS['r']+'}')}
        rels=E.fromstring(entries[_rels(part)])
        for rel in list(rels):
            if rel.get('Type','').split('/')[-1] in ('image','audio','media','video') and rel.get('Id') not in used:
                rels.remove(rel)
        entries[_rels(part)]=E.tostring(rels,xml_declaration=True,encoding='utf-8')
    # Drop dependencies of replaced sample charts; never leave sample workbooks
    # masquerading as the final editable business data.
    reachable=set()
    def visit(part):
        if part in reachable or (part and part not in entries):return
        reachable.add(part);relname=_rels(part) if part else '_rels/.rels'
        if relname not in entries:return
        reachable.add(relname)
        for rel in E.fromstring(entries[relname]):
            if rel.get('TargetMode')=='External':continue
            visit(posixpath.normpath(posixpath.join(posixpath.dirname(part),rel.get('Target'))).lstrip('/'))
    visit('');reachable.add('[Content_Types].xml')
    entries={k:v for k,v in entries.items() if k in reachable}
    types=E.fromstring(entries['[Content_Types].xml'])
    for node in list(types):
        if node.get('PartName') and node.get('PartName').lstrip('/') not in entries:types.remove(node)
    normalize_content_type_defaults(types)
    entries['[Content_Types].xml']=E.tostring(types,xml_declaration=True,encoding='utf-8')
    with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED) as archive:
        for name,data in entries.items():archive.writestr(name,data)
    return target
