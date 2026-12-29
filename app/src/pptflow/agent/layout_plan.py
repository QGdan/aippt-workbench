"""Presentation@26: bind a short reading flow to real artwork, not a new slide renderer."""
import base64, math, re
from collections import Counter
from hashlib import sha256
from io import BytesIO
from typing import Literal
from lxml import etree as E
from pptx import Presentation
from pydantic import Field
from ..contracts import Id,Model
from .native_template import NS, TextFill
from .upstream_studio import PageBlueprint,DirectionPage,StudioDirection

Box=tuple[float,float,float,float]
class Focus(Model):
    role:str=Field(min_length=1,max_length=120)
    sourceIds:list[int]=Field(default_factory=list,max_length=30)
    newIds:list[Id]=Field(default_factory=list,max_length=12)
    box:Box|None=Field(default=None,exclude_if=lambda x:x is None,
        description='Logical x,y,width,height for an added semantic group. New SVG groups use local coordinates with a matching translation.')
class Move(Model):
    shapeId:int=Field(ge=1)
    box:Box
class Plan(Model):
    flow:list[Focus]=Field(min_length=1,max_length=10,description='Reading order; group real source shape IDs or newly authored IDs by their job for the audience.')
    dropIds:list[int]=Field(default_factory=list,max_length=16,exclude_if=lambda v:not v,description='Optional true deletions of authorized original sample shapes. Clearing editable text is not deletion. Never remove protected or animation-dependent shapes.')
    moves:list[Move]=Field(default_factory=list,max_length=20,description='Optional new bounds of an existing editable text leaf, inside its verified reflow zone.')
class PlannedBlueprint(PageBlueprint):
    layoutPlan:Plan|None=Field(default=None,exclude_if=lambda x:x is None)
class PlannedPage(DirectionPage):
    blueprint:PlannedBlueprint
class PlannedDirection(StudioDirection):
    pages:list[PlannedPage]

class RankedFocus(Focus):
    priority:Literal['primary','support','qualification']
    wording:list[TextFill]=Field(default_factory=list,description='Final visible copy for declared foreground text IDs in this role. Required for selected heading/detail pairs.')
    stack:bool=Field(default=False,description='Arrange one authorized heading/detail pair together inside its own group. Omit manual moves for that pair.')

class RankedPlan(Plan):
    flow:list[RankedFocus]=Field(min_length=1,max_length=10)
    compositionReason:str=Field(min_length=1,max_length=600,description='Why this arrangement makes the intended evidence easier to read within the available space.')

class RankedBlueprint(PlannedBlueprint):
    layoutPlan:RankedPlan|None=Field(default=None,exclude_if=lambda x:x is None)

class RankedPage(PlannedPage):
    blueprint:RankedBlueprint

class RankedDirection(PlannedDirection):
    pages:list[RankedPage]

def text_pairs(selection):
    """Only offer explicitly declared heading/copy roles in verified text groups."""
    roles={r['shapeId']:r['role'] for r in selection.get('foregroundText',())}
    pairs=[]
    for z in selection.get('reflowZones',()):
        active=[i for i in z['texts'] if i['action']!='clear']
        by_role={roles.get(i['shapeId']):i['shapeId'] for i in active}
        if len(active)==2 and set(by_role)=={'support-heading','support-copy'}:
            pairs.append(dict(groupId=z['groupId'],heading=by_role['support-heading'],detail=by_role['support-copy']))
    return pairs

def compose(plan,selection):
    """Resolve stack requests once before hashing the blueprint. Keep original font sizes and heights."""
    if not plan:return
    zones={z['groupId']:z for z in selection.get('reflowZones',())}
    moved={m.shapeId for m in plan.moves}
    for role in plan.flow:
        if not role.stack:continue
        pair=next((p for p in text_pairs(selection) if {p['heading'],p['detail']}==set(role.sourceIds)),None)
        if not pair or moved.intersection(role.sourceIds):
            raise ValueError('stack 仅适用于一个获准标题与说明组合，不能同时手工移动')
        z=zones[pair['groupId']]
        x,y,w,h=z['box']
        heights={i['shapeId']:i['box'][3] for i in z['texts']}
        head,body=pair['heading'],pair['detail']
        a,b=heights[head],heights[body]
        if a+b>h+.03:raise ValueError('组内无法垂直容纳两个原框，请另选布局或手工安排')
        gap=max(0,min(a/4,h-a-b))
        top=y+(h-a-b-gap)/2
        for ident,offset,height in ((head,top,a),(body,top+a+gap,b)):
            plan.moves.append(Move(shapeId=ident,box=_xywh((x,offset,w,height))))
        role.stack=False  # saved plans contain resolved geometry, including when reused in a scoped edit

def omit_empty_samples(plan,selection):
    """A clear instruction is not a visible role. Leave required or ambiguous fills to validation."""
    if not plan:return
    optional={r['shapeId'] for r in selection.get('foregroundText',())
              if r['action'] in ('clear','rewrite-or-clear')}
    counts=Counter(i for role in plan.flow for i in role.sourceIds)
    fills=Counter(v.shapeId for role in plan.flow for v in role.wording)
    for role in plan.flow:
        clear={v.shapeId for v in role.wording if v.text=='' and v.shapeId in optional
               and v.shapeId in role.sourceIds and counts[v.shapeId]==fills[v.shapeId]==1}
        if clear:
            role.sourceIds=[i for i in role.sourceIds if i not in clear]
            role.wording=[v for v in role.wording if v.shapeId not in clear]


def check_panel_copy(sid,selection,fills,title_policy,*,flow=None,headline=None):
    """Report real fixed-carrier conflicts together, before writing any native object."""
    import re
    from unicodedata import east_asian_width
    profile=selection['photoText']
    if not profile.get('fixedPanels'):return
    captions={i for pair in profile['pairs'] for i in pair}
    numbers=set(profile.get('numbers',[]))
    labels={int(i) for i,r in selection['textRoles'].items() if r=='short-title'}
    values={f.shapeId:f.text.strip() for f in fills}
    if headline:
        for i in labels:values.setdefault(i,headline.strip())
    required=captions|numbers|labels
    visible={i for r in flow for i in r.sourceIds} if flow is not None else set(values)
    missing=sorted(required-visible | {i for i in required if i in values and not values[i]})
    issues=[]
    if missing:issues.append('底板不可删除，以下框须有可见内容并绑定 flow：'+str(missing))
    for ident,text in values.items():
        if not text:continue
        if ident in numbers and not re.fullmatch(r'[0-9]{1,2}',text):
            issues.append(f'#{ident} 是原生序号位置，只放一至两位数字')
        if ident in labels and title_policy=='verbatim':continue
        if ident not in labels and not any(ident==p[0] for p in profile['pairs']):continue
        budget=profile['charsPerLine'].get(str(ident))
        if not budget:continue
        if ident in labels and (tracking:=profile.get('titleTracking')):
            # The declared title can reduce positive tracking, not the actual font size.
            budget=max(budget,int((profile['titleWidthPt']-tracking['reservePt'])/tracking['fontPt']))
        if len(text.splitlines())!=1 or sum(1 if east_asian_width(c) in 'WF' else .5 for c in text)>budget:
            issues.append(f'#{ident} 单行短题超出原框，约容纳 {budget} 个汉字')
    if issues:raise ValueError(f'{sid} 原版分组：'+'；'.join(issues)+'。保留事实与限制，不改底板；内容不适合时报告换版。')


def planned_text(plan,selection):
    permitted={r['shapeId'] for r in selection.get('foregroundText',()) if r['action']!='clear'}
    if not selection.get('foregroundText') and selection.get('preserveSourcePage'):
        permitted.update(selection.get('runtimeTextIds',()))
    result={}
    if sum(r.priority=='primary' for r in plan.flow)!=1 or not plan.compositionReason.strip():
        raise ValueError('请确定整页的主视觉组并说明构图取舍')
    for role in plan.flow:
        if role.stack:raise ValueError('尚未展开文字组排版')
        for fill in role.wording:
            key=fill.shapeId
            if key not in role.sourceIds or key not in permitted or key in result or not fill.text.strip():
                raise ValueError('定稿文案须非空、唯一且绑定本阅读组获准的文字框')
            result[key]=fill.text
    visible={i for r in plan.flow for i in r.sourceIds}
    for pair in text_pairs(selection):
        head,body=pair['heading'],pair['detail']
        if {head,body}<=visible:
            if not {head,body}<=result.keys():
                raise ValueError(f'请在 wording 定稿主句 #{head} 与补充说明 #{body}')
            if ''.join(result[head].split())==''.join(result[body].split()):
                raise ValueError('主句与说明完全重复，请合并或补充有效信息')
    return result

def merge_wording(plan,selection,page):
    """The author can omit settled text. Never silently override conflicting edits."""
    wording=planned_text(_ranked(plan),selection)
    supplied={f.shapeId:f.text for f in page.texts}
    for ident,text in wording.items():
        if ident in supplied and supplied[ident]!=text:
            raise ValueError(f'文字框 #{ident} 与设计定稿不符，请先更新蓝图')
    return page.model_copy(update={'texts':[*page.texts,*(TextFill(shapeId=i,text=t) for i,t in wording.items() if i not in supplied)]})

def _xywh(v):
    return [round(float(n),3) for n in v]
def _fits(small,large,e=.03):
    x,y,w,h=small;l,t,r,b=large
    return all(math.isfinite(v) for v in (*small,*large)) and w>0 and h>0 and x>=l-e and y>=t-e and x+w<=l+r+e and y+h<=t+b+e
def _touch(a,b):
    return min(a[0]+a[2],b[0]+b[2])-max(a[0],b[0])>.15 and min(a[1]+a[3],b[1]+b[3])-max(a[1],b[1])>.15

def verified_zones(pack,profile):
    """A signed template grants rearrangement inside named, text-only, top-level groups only."""
    from .template_adaptation import _source_nodes,verified_foreground_text
    permit=profile.get('reflowTextGroups') or []
    if not permit:return []
    raw=base64.b64decode(pack['nativePptxData'])
    if sha256(raw).hexdigest()!=pack['adaptation'].get('sourceSha256'):raise ValueError('重排许可与原件版本不符')
    permitted={r['shapeId']:r for r in verified_foreground_text(pack,profile,raw,'layout')}
    pres=Presentation(BytesIO(raw));slide=pres.slides[profile['sourceSlide']-1];canvas=pack['adaptation'].get('canvas',[1280,720])
    sx=canvas[0]/pres.slide_width.pt;sy=canvas[1]/pres.slide_height.pt
    def box(bb):
        l,t,r,b=bb;return _xywh((l*sx,t*sy,(r-l)*sx,(b-t)*sy))
    result=[]
    if len(permit)!=len(set(permit)):raise ValueError('重排组重复')
    for group_id in permit:
        group=next((sh for sh in slide.shapes if sh.shape_id==group_id),None)
        if group is None or group.shape_type!=6 or group_id in profile.get('protectedTopLevelShapeIds',[]):raise ValueError('重排区不是获准的顶层文字组')
        groupxf=group._element.grpSpPr.xfrm
        if groupxf is None or any(groupxf.get(k,'0') not in ('0','false') for k in ('rot','flipH','flipV')):raise ValueError('不能安全重排翻转或旋转组')
        tree=list(_source_nodes(group));children=list(group.shapes)
        if len(tree)!=len(children)+1 or not tree[0][1]:raise ValueError('重排区有未授权子组、效果或几何')
        region=box(tree[0][1]);items=[]
        for leaf,bb,_,editable in tree[1:]:
            ident=leaf.shape_id;rule=permitted.get(ident,{})
            if not bb or not editable or leaf.shape_type!=17 or rule.get('groupPath')!=[group_id] or not _fits(box(bb),region,.1):
                raise ValueError('重排区并非完全由已授权文字框组成')
            items.append(dict(shapeId=ident,box=box(bb),action=rule['action']))
        ids={i['shapeId'] for i in items};timing=slide._element.find('p:timing',NS)
        if timing is not None:
            for node in timing.iter():
                for k,v in node.attrib.items():
                    if E.QName(k).localname.lower()!='spid' or not v.isdigit():continue
                    if int(v) in ids or (int(v)==group_id and not (node.tag=='{'+NS['p']+'}spTgt' and not len(node))):
                        raise ValueError('重排组含子对象或未验证动画依赖')
        # Reflow must not move text over an unrelated source shape. A rectangular
        # panel behind the whole group is the only permitted overlapping carrier.
        for root in slide.shapes:
            if root.shape_id==group_id:continue
            for obj,bb,_,_ in _source_nodes(root):
                if obj.shape_type==6:continue
                if not bb:raise ValueError('无法排除重排区与未知前景重叠')
                bounds=box(bb)
                if _touch(bounds,region):
                    order=[shape.shape_id for shape in slide.shapes];under=order.index(root.shape_id)<order.index(group_id)
                    if not(under and obj.shape_type==1 and int(obj.auto_shape_type) in (1,5) and not obj.text.strip() and _fits(region,bounds,1)):
                        raise ValueError('重排区与其他原生前景重叠')
        result.append(dict(groupId=group_id,box=region,texts=items))
    return result

def _ranked(plan):
    # Serialized design bindings must survive the second check at write time.
    if isinstance(plan,dict) and any('contentIds' in row or 'typeRole' in row for row in plan.get('flow',[])):
        from .design_decision import ContentPlan
        return ContentPlan.model_validate(plan)
    return RankedPlan.model_validate(plan)


def validate_plan(plan,selection,pack=None):
    if not plan:raise ValueError('请先保存按顺序关联实际对象的 layoutPlan；不能以一句视觉描述代替构图')
    sel=selection or {};seen=set();new=set()
    p=_ranked(plan) if sel.get('hierarchyVersion') else Plan.model_validate(plan)
    if sel.get('hierarchyVersion'):planned_text(p,sel)
    canvas=(pack or {}).get('adaptation',{}).get('canvas',[1280,720]);pagebox=(0,0,*canvas)
    known={r['shapeId'] for r in sel.get('foregroundText',())}
    fixed=sel.get('nativeContentBinding') or sel.get('nativeChartBinding') or {};required={r['shapeId'] for r in sel.get('foregroundText',()) if r['action']=='rewrite'}
    forbidden={r['shapeId'] for r in sel.get('foregroundText',()) if r['action']=='clear'}
    for ident in (fixed.get('shapeId'),sel.get('pictureShapeId')):
        if ident:known.add(ident);required.add(ident)
    if sel.get('sourceSlide') and not sel.get('foregroundText') and pack:
        from .template_adaptation import catalog
        original=next(i for i in catalog(pack) if i['sourceSlide']==sel['sourceSlide'])
        known.update(r['shapeId'] for r in original.get('texts',()))
    if sel.get('narrativeBinding'):
        from ..narrative_layout import check_flow
        check_flow(p,sel['narrativeBinding'])
    for zone in p.flow:
        if not zone.role.strip() or not (zone.sourceIds or zone.newIds):raise ValueError('每项阅读角色须绑定实际对象')
        for ident in zone.sourceIds:
            if ident in seen or ident not in known or ident in forbidden:raise ValueError('蓝图引用重复、未知、受保护或须清空的源对象')
            seen.add(ident)
        for name in zone.newIds:
            if name in new:raise ValueError('新语义对象不能分配给两个阅读区域')
            new.add(name)
        if zone.newIds and (not zone.box or not _fits(zone.box,pagebox)):raise ValueError('新增对象需在画布内给出实际布局区域')
        if zone.newIds and sel.get('sourceSlide') and (fixed or not sel.get('localOverlayBox') or not _fits(zone.box,sel['localOverlayBox'])):
            raise ValueError('新内容不在已授权原版内容区域，原位绑定页不得另叠组件')
        if zone.box and not _fits(zone.box,pagebox):raise ValueError('阅读区域超出画布')
    if not required<=seen:raise ValueError('蓝图漏掉了必须重写的标题、指定图片或原生内容框')
    if p.dropIds:
        dropped=set(p.dropIds)
        if not pack or not sel.get('sourceSlide') or fixed or not sel.get('localOverlayBox') or len(dropped)!=len(p.dropIds) or dropped&seen:
            raise ValueError('删除前景必须在已声明原版范围且不能同时保留')
        from .template_adaptation import _local_source_ids
        source=Presentation(BytesIO(base64.b64decode(pack['nativePptxData'])));slide=source.slides[sel['sourceSlide']-1]
        profile=next(q for q in pack['adaptation']['pages'] if q['sourceSlide']==sel['sourceSlide'])
        x,y,w,h=sel['localOverlayBox'];sx=source.slide_width.pt/canvas[0];sy=source.slide_height.pt/canvas[1]
        _local_source_ids(slide,profile,dropped,(x*sx,y*sy,(x+w)*sx,(y+h)*sy),'layout')
    zones=sel.get('reflowZones',[]);moves={m.shapeId:m.box for m in p.moves}
    if len(moves)!=len(p.moves) or not set(moves)<=seen:raise ValueError('移动项必须唯一且在阅读流中保留')
    allowed={k['shapeId']:z for z in zones for k in z['texts'] if k['action']!='clear'}
    for ident,bb in moves.items():
        if ident not in allowed or not _fits(bb,allowed[ident]['box']):raise ValueError('文字位置跨出经核验的原组或原件未授权移动')
    for z in zones:
        if not any(i['shapeId'] in moves for i in z['texts']):continue
        boxes=[moves.get(i['shapeId'],i['box']) for i in z['texts'] if i['shapeId'] in seen]
        if any(_touch(v,w) for j,v in enumerate(boxes) for w in boxes[j+1:]):raise ValueError('重排会造成同组保留前景文字相互遮挡')
    return p

def validate_art(plan,selection,page,pack=None):
    p=validate_plan(plan,selection,pack);sel=selection or {}
    if sel.get('hierarchyVersion'):
        actual_text={f.shapeId:f.text for f in getattr(page,'texts',())}
        if not planned_text(p,sel).items()<=actual_text.items():
            raise ValueError('制作稿的文字层级或定稿文案已偏离蓝图')
    planned={n for z in p.flow for n in z.sourceIds}
    removed=set(getattr(page,'replaceShapeIds',[]))
    if sel.get('nativeChartBinding'):removed.discard(sel['nativeChartBinding']['shapeId'])  # historical native chart graft keeps this frame
    if removed!=set(p.dropIds):raise ValueError('实际删除的源前景与已保存设计不符')
    actual={f.shapeId for f in getattr(page,'texts',()) if f.text.strip()}
    authorized={r['shapeId'] for r in sel.get('foregroundText',())}
    if authorized and actual&authorized!=planned&authorized:raise ValueError('实际前景文字取舍与设计阅读流不符；未使用的可选样例须清空')
    if sel.get('sourceSlide') and not authorized and pack:
        from .template_adaptation import catalog
        original=next(row for row in catalog(pack) if row['sourceSlide']==sel['sourceSlide'])
        values={r['shapeId']:r.get('text','') for r in original.get('texts',())}
        changed={f.shapeId for f in getattr(page,'texts',()) if f.shapeId in values and f.text.strip() and f.text!=values[f.shapeId]}
        if (planned&set(values))-actual or changed-planned:raise ValueError('成稿可见的原页文字与设计阅读流不符')
    wanted={n:z for z in p.flow for n in z.newIds};markers={o.id:o for o in getattr(page,'nativeObjects',())}
    fixed=sel.get('nativeContentBinding') or sel.get('nativeChartBinding')
    if fixed and markers and not wanted:return  # existing native frame identity, chart/table validated in its own contract
    if not page.svg:
        if wanted:raise ValueError('蓝图计划了新内容，制作稿没有对应对象')
        return
    root=E.fromstring(page.svg.encode(),E.XMLParser(resolve_entities=False,no_network=True));ids=Counter(el.get('id') for el in root.iter() if el.get('id'))
    allnodes={el.get('id'):el for el in root.iter() if el.get('id')}
    for name,zone in wanted.items():
        if name in markers:
            o=markers[name];q=o.box
            if not _fits((q.x,q.y,q.w,q.h),zone.box):raise ValueError('新增原生对象的位置与阅读流区域不符')
            continue
        el=allnodes.get(name);loc=E.QName(el).localname if el is not None else None
        if loc!='g' or ids[name]!=1 or el.getparent() is not root:raise ValueError('新增 SVG 语义组应有设计中唯一的根层 g id')
        tr=el.get('transform','');m=re.fullmatch(r'\s*translate\(\s*(-?[\d.]+)[,\s]+(-?[\d.]+)\s*\)\s*',tr)
        pos=(float(m.group(1)),float(m.group(2))) if m else ((0,0) if not tr else (float('inf'),)*2)
        if any(abs(a-b)>1 for a,b in zip(pos,zone.box[:2])):raise ValueError('SVG 语义组没有落在已设计的阅读区域起点')
    if set(markers)-set(wanted):raise ValueError('新增原生对象未进入设计阅读流')
    for el in root.iter():
        if not isinstance(el.tag,str) or E.QName(el).localname not in ('text','image'):continue
        if not any(ancestor.get('id') in wanted for ancestor in [el,*el.iterancestors()]):raise ValueError('新增语义文字或图片未进入阅读流，不能悄悄增加内容')

def apply_moves(root,plan,expected,pack,profile):
    """Convert verified slide positions back into the original group's child space. Keep IDs/timing/parent transforms intact."""
    p=validate_plan(plan,expected,pack)
    if not p.moves:return
    verified=verified_zones(pack,profile)
    if expected.get('reflowZones')!=verified:raise ValueError('冻结重排权限与原生模板实际几何不符')
    zones={i['shapeId']:z for z in verified for i in z['texts']}
    for m in p.moves:
        z=zones[m.shapeId];gx,gy,gw,gh=z['box']
        group=next(g for g in root.findall('p:cSld/p:spTree/p:grpSp',NS) if g.find('p:nvGrpSpPr/p:cNvPr',NS).get('id')==str(z['groupId']))
        gxf=group.find('p:grpSpPr/a:xfrm',NS);base=gxf.find('a:chOff',NS);span=gxf.find('a:chExt',NS)
        shape=next(q for q in group.findall('p:sp',NS) if q.find('p:nvSpPr/p:cNvPr',NS).get('id')==str(m.shapeId));xf=shape.find('p:spPr/a:xfrm',NS)
        off,ext=xf.find('a:off',NS),xf.find('a:ext',NS);x,y,w,h=m.box
        for key,val in [('x',int(base.get('x'))+(x-gx)*int(span.get('cx'))/gw),('y',int(base.get('y'))+(y-gy)*int(span.get('cy'))/gh)]:off.set(key,str(round(val)))
        ext.set('cx',str(round(w*int(span.get('cx'))/gw)));ext.set('cy',str(round(h*int(span.get('cy'))/gh)))
