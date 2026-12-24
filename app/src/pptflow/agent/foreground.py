"""Font advances for native foreground layout. PowerPoint owns the final line bounds."""
import base64
import math
import os
import re
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Literal

from PIL import ImageFont
from pptx import Presentation
from pydantic import Field

from ..runtime import APP, read_json
from .layout_plan import (Move, RankedBlueprint, RankedDirection, RankedFocus,
                          RankedPage, RankedPlan, _xywh, text_pairs)
from .native_template import NS


class MeasuredFocus(RankedFocus):
    arrange:Literal['column','row','auto']|None=Field(default=None,exclude_if=lambda v:v is None,
        description='Reflow visible wording in sourceIds order inside one verified text group. Do not combine with moves or stack.')


class MeasuredPlan(RankedPlan):
    flow:list[MeasuredFocus]=Field(min_length=1,max_length=10)


class MeasuredBlueprint(RankedBlueprint):
    layoutPlan:MeasuredPlan|None=Field(default=None,exclude_if=lambda v:v is None)


class MeasuredPage(RankedPage):
    blueprint:MeasuredBlueprint


class MeasuredDirection(RankedDirection):
    pages:list[MeasuredPage]


class RegionalFocus(MeasuredFocus):
    destinationGroup:int|None=Field(default=None,ge=1,exclude_if=lambda v:v is None,
        description='Move this complete heading and detail to a compatible regionPairs group before measuring.')


class RegionalPlan(MeasuredPlan):
    flow:list[RegionalFocus]=Field(min_length=1,max_length=10)


class RegionalBlueprint(MeasuredBlueprint):
    layoutPlan:RegionalPlan|None=Field(default=None,exclude_if=lambda v:v is None)


class RegionalPage(MeasuredPage):
    blueprint:RegionalBlueprint


class RegionalDirection(MeasuredDirection):
    pages:list[RegionalPage]


class EditorialBlueprint(RegionalBlueprint):
    headline:str=Field(min_length=1,max_length=600,description="Final on-slide title respecting titlePolicy. Verbatim preserves the full outline title.")
    evidenceGrouping:str=Field(min_length=1,max_length=600,description="Which visual evidence supports the claim, where to place its limits, and what must not be implied by alignment.")
    visualChoice:str=Field(min_length=1,max_length=400,description="Explain what to reuse or draw and why. Specify any asset gap without inventing asset IDs.")

class EditorialPage(RegionalPage):
    blueprint:EditorialBlueprint

class EditorialDirection(RegionalDirection):
    pages:list[EditorialPage]


def redistribute(plan,selection):
    """Resolve simultaneously. Only copy moves between groups, not shapes or timing targets."""
    if not plan or not any(r.destinationGroup for r in plan.flow):return
    pairs=text_pairs(selection)
    if not pairs or selection.get('regionPairs')!=pairs:
        raise ValueError('没有核验过的跨区布局权限')
    roles=('heading','detail')
    occupied=set()
    sources=set()
    manual={m.shapeId for m in plan.moves}
    for role in plan.flow:
        ids=set(role.sourceIds)
        if len(ids)!=len(role.sourceIds) or ids & sources:
            raise ValueError('跨区前景的源对象重复')
        sources.update(ids)
        if role.destinationGroup:
            src=next((p for p in pairs if ids=={p[k] for k in roles}),None)
            dst=next((p for p in pairs if p['groupId']==role.destinationGroup),None)
            if not src or not dst or role.newIds or {v.shapeId for v in role.wording}!=ids:
                raise ValueError('跨区须绑定兼容区域的整对主句和说明及其定稿文字')
            remap={src[k]:dst[k] for k in roles}
            if manual.intersection(ids.union(remap.values())):
                raise ValueError('跨区时请使用目标区自动排版或原框，移除冲突的手工位置')
            role.sourceIds=[remap[i] for i in role.sourceIds]
            for v in role.wording:v.shapeId=remap[v.shapeId]
            role.destinationGroup=None
        if occupied.intersection(role.sourceIds):
            raise ValueError('目标区域已占用，请同时安排原内容的去向')
        occupied.update(role.sourceIds)


def title_frame(pack,profile):
    """The exact blue-gold source has a 64 pt top band and a centered 28 pt heading."""
    if (pack['adaptation'].get('sourceSha256')=='aff4331efa9039e1e18de1d643c141848aa02cd678b8d46d87d63bce6dbad982'
            and profile['sourceSlide']==9 and any(t['shapeId']==7 and t['groupPath']==[10]
            and t['role']=='title' and t['action']=='rewrite' for t in profile.get('foregroundText',()))):
        return dict(groupId=10,shapeId=7,heightPt=60,bandPt=[0,64])


def expand_title(root,selection,pack,profile):
    rule=title_frame(pack,profile)
    if not rule or rule!=selection['titleFrame'] or selection.get('sourceTextPolicy')!='declared-foreground':
        raise ValueError('标题框授权与已核验的原版不一致')
    group=next(g for g in root.findall('p:cSld/p:spTree/p:grpSp',NS)
               if g.find('p:nvGrpSpPr/p:cNvPr',NS).get('id')==str(rule['groupId']))
    shape=next(s for s in group.findall('p:sp',NS)
               if s.find('p:nvSpPr/p:cNvPr',NS).get('id')==str(rule['shapeId']))
    xf=group.find('p:grpSpPr/a:xfrm',NS)
    scale=int(xf.find('a:ext',NS).get('cy'))/int(xf.find('a:chExt',NS).get('cy'))
    origin=int(xf.find('a:off',NS).get('y'))-scale*int(xf.find('a:chOff',NS).get('y'))
    off=shape.find('p:spPr/a:xfrm/a:off',NS)
    ext=shape.find('p:spPr/a:xfrm/a:ext',NS)
    height=round(rule['heightPt']*12700/scale)
    top=int(off.get('y'))+round((int(ext.get('cy'))-height)/2)
    lo,hi=rule['bandPt']
    if origin+top*scale<lo*12700 or origin+(top+height)*scale>hi*12700:
        raise ValueError('标题超出授权标题带')
    off.set('y',str(top))
    ext.set('cy',str(height))


def font_file(face,bold):
    """Use named faces only. Do not silently measure a replacement family."""
    if face in ('Microsoft YaHei','微软雅黑'):
        return Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/('msyhbd.ttc' if bold else 'msyh.ttc')
    folder=APP.parent/'.aippt/template-packs/fonts'
    manifest=folder/'font-manifest.json'
    if manifest.is_file():
        for entry in read_json(manifest)['assets']:
            if any(face in entry['fontNames'].get(k,[]) for k in ('1','4')):
                path=folder/entry['localFile']
                if path.is_file() and sha256(path.read_bytes()).hexdigest()==entry['sha256']:
                    return path
    return None


def metrics(shape,text,sx,sy,fonts,size_pt=None):
    frame=shape.text_frame
    props=shape._element.find('p:txBody/a:p/a:r/a:rPr',NS)
    if props is None or not props.get('sz'):return None
    font=props.find('a:ea',NS) if re.search('[一-鿿]',text) else None
    if font is None:font=props.find('a:latin',NS)
    if font is None:return None
    face=font.get('typeface')
    key=(face,props.get('b') in ('1','true'))
    if key not in fonts:
        path=font_file(*key)
        if not path or not path.is_file():return None
        fonts[key]=ImageFont.truetype(str(path),256)
    font=fonts[key]
    size=size_pt or int(props.get('sz'))/100
    spacing=int(props.get('spc','0'))/100
    pct=shape._element.find('p:txBody/a:p/a:pPr/a:lnSpc/a:spcPct',NS)
    line_factor=int(pct.get('val'))/100000 if pct is not None else 1
    line_height=sum(font.getmetrics())*size/256*sy
    dx=(frame.margin_left.pt+frame.margin_right.pt)*sx
    dy=(frame.margin_top.pt+frame.margin_bottom.pt)*sy
    def advance(s):
        return (font.getlength(s)*size/256+max(len(s)-1,0)*spacing)*sx
    paragraphs=text.split('\n')
    widths=[advance(s) for s in paragraphs]
    # Preserve identifiers and numbers with their units when estimating wraps.
    runs=[[advance(t)+spacing*sx for t in re.findall(r'[a-zA-Z0-9]+(?:[.,–—-][0-9]+)*(?:万元|元|%|周|月|年)?|.',s)] for s in paragraphs]
    def needed(width):
        lines=0
        for paragraph,full in zip(runs,widths):
            lines+=1
            if full<=width-dx:continue
            if frame.word_wrap is False:return math.inf
            used=0
            for length in paragraph:
                if length>width-dx:return math.inf
                if used+length>width-dx:
                    lines+=1
                    used=0
                used+=length
        return dy+line_height*(1+(lines-1)*line_factor)
    return dict(shapeId=shape.shape_id,face=face,sizePt=size,widthPt=round(max(widths)/sx,2)),needed


def allocate(zone,mode,items):
    x,y,w,h=zone['box']
    gap=min(h,w)*.045
    n=len(items)
    candidates=[]
    for axis in ('column','row'):
        if mode not in ('auto',axis):continue
        width=w if axis=='column' else (w-gap*(n-1))/n
        if width<=0:continue
        heights=[measure(width) for _,measure in items]
        used=sum(heights)+gap*(n-1) if axis=='column' else max(heights)
        if used>h:continue
        top=y+(h-used)/2
        boxes=[]
        for index,height in enumerate(heights):
            if axis=='column':
                boxes.append(_xywh((x,top,w,height)))
                top+=height+gap
            else:
                boxes.append(_xywh((x+index*(width+gap),top,width,used)))
        candidates.append((sum(heights),axis,boxes))
    if not candidates:
        raise ValueError(f"文字组 #{zone['groupId']} 按原字号和边距预计放不下，请精简文案或手工布局")
    # Prefer fewer line breaks, with vertical reading order breaking ties.
    _,axis,boxes=min(candidates)
    return axis,boxes


def row_policy(pairs,decision=False):
    policy=dict(groups=[p['groupId'] for p in pairs],statusHeading=86,
                detailInk='293F55',instruction='同排整对文字自动对齐。用 wording 定稿标题及可见的限定信息，状态优先放在醒目的标签。')
    if decision:
        policy.update(supportHeadingPt=17,instruction='决策页标题前置待决动作与对象。侧栏交代范围和资料限制。并列职责标题用完整主体，说明写有依据的时间起点与动作。')
    return policy


def apply_row_style(root,selection,profile,plan):
    # Called only after expand_title verified the original source digest and slide.
    pairs=text_pairs(selection)
    policy=selection['alignedRow']
    if policy!=row_policy(pairs,decision='supportHeadingPt' in policy):raise ValueError('同排样式与原版授权不符')
    moved={m['shapeId'] for m in (plan or {}).get('moves',[])}
    details={p['detail'] for p in pairs if {p['heading'],p['detail']}<=moved}
    headings={r['shapeId'] for r in profile['foregroundText']
              if r['role']=='support-heading' and r['action']!='clear'}
    allowed={r['shapeId'] for r in profile['foregroundText']
             if r['role'] in ('support-copy','metric-description') and r['action']!='clear'}
    for shape in root.findall('.//p:sp',NS):
        ident=int(shape.find('p:nvSpPr/p:cNvPr',NS).get('id'))
        if ident in headings and policy.get('supportHeadingPt'):
            for run in shape.findall('p:txBody/a:p/a:r/a:rPr',NS):
                run.set('sz',str(policy['supportHeadingPt']*100))
        if ident in allowed:
            # Center anchoring offsets the first line when Office lays out multiple lines.
            if len(details)>1 and ident in details:
                shape.find('p:txBody/a:bodyPr',NS).set('anchor','t')
            for ink in shape.findall('p:txBody/a:p/a:r/a:rPr/a:solidFill/a:srgbClr',NS):
                ink.set('val',policy['detailInk'])


def aligned_moves(plan,selection,zones,slide,sx,sy,fonts,results):
    from .layout_plan import planned_text
    # Validate settled copy before compose expands any remaining stack requests.
    roles=[r.model_copy(update={'stack':False}) for r in plan.flow]
    words=planned_text(plan.model_copy(update={'flow':roles}),selection)
    visible={i for r in plan.flow for i in r.sourceIds}
    frozen={r['shapeId'] for r in selection['foregroundText']
            if r['role'] in ('title','metric-label','metric-description','metric-value')}
    missing=(visible & frozen)-words.keys()
    if missing:raise ValueError(f'请在设计 wording 定稿标题和可见限定信息 {sorted(missing)}')
    pairs=[p for p in text_pairs(selection) if {p['heading'],p['detail']}<=visible]
    if len(pairs)<2:return
    row=[]
    for pair in pairs:
        ids=[pair['heading'],pair['detail']]
        role=next((r for r in plan.flow if set(r.sourceIds)==set(ids) and not r.newIds),None)
        if not role or any(m.shapeId in ids for m in plan.moves):
            raise ValueError(f'同排主句与说明 {ids} 请放入同一个 flow，不手工移动')
        group=next(g for g in slide.shapes if g.shape_id==pair['groupId'])
        shapes={s.shape_id:s for s in group.shapes}
        box=next(z['box'] for z in zones if z['groupId']==pair['groupId'])
        heading_pt=selection['alignedRow'].get('supportHeadingPt')
        items=[metrics(shapes[i],words[i],sx,sy,fonts,heading_pt if i==pair['heading'] else None) for i in ids]
        if None in items:raise ValueError(f'无法核实同排字体 {ids}')
        heights=[measure(box[2]) for _,measure in items]
        if '\n' in words[ids[0]] or heights[0]>items[0][1](math.inf):
            raise ValueError(f'请精简同排标题 #{ids[0]} 至一行')
        row.append((role,pair,box,items,heights))
    # Center the tallest column in the intersection of the permitted vertical spans.
    top=max(b[1] for _,_,b,_,_ in row)
    bottom=min(b[1]+b[3] for _,_,b,_,_ in row)
    head=max(h[0] for *_,h in row)
    detail=max(h[1] for *_,h in row)
    gap=(bottom-top)*.045
    spare=bottom-top-head-gap-detail
    if spare<0:raise ValueError('同排空间不足，请压缩最长说明，保留主语和限定条件')
    y=top+spare/2
    for role,pair,(x,_,w,_),items,heights in row:
        role.arrange=None
        role.stack=False
        for key,start,height in [('heading',y,head),('detail',y+head+gap,heights[1])]:
            plan.moves.append(Move(shapeId=pair[key],box=_xywh((x,start,w,height))))
        results.append(dict(groupId=pair['groupId'],arrangement='aligned-column',
                            estimates=[item[0] for item in items]))


def reflow(plan,selection,pack):
    if not plan or not (selection.get('alignedRow') or any(r.arrange for r in plan.flow)):return []
    zones=selection.get('reflowZones',[])
    if not zones or not pack:raise ValueError('此页没有授权文字重排组')
    deck=Presentation(BytesIO(base64.b64decode(pack['nativePptxData'])))
    slide=deck.slides[selection['sourceSlide']-1]
    cw,ch=pack['adaptation'].get('canvas',[1280,720])
    sx,sy=cw/deck.slide_width.pt,ch/deck.slide_height.pt
    visible={i for r in plan.flow for i in r.sourceIds}
    fonts,results={},[]
    if selection.get('alignedRow'):
        aligned_moves(plan,selection,zones,slide,sx,sy,fonts,results)
    for role in plan.flow:
        if not role.arrange:continue
        ids=set(role.sourceIds)
        zone=next((z for z in zones if ids==visible.intersection(i['shapeId'] for i in z['texts'])),None)
        words={v.shapeId:v.text for v in role.wording}
        if not ids or role.newIds or not zone or role.stack or ids!=words.keys() or any(m.shapeId in ids for m in plan.moves):
            raise ValueError('arrange 需包含同一授权组的全部保留文字及 wording，不能与 stack、手工移动或新增对象混用')
        group=next(s for s in slide.shapes if s.shape_id==zone['groupId'])
        shapes={s.shape_id:s for s in group.shapes}
        heading_pt=selection.get('alignedRow',{}).get('supportHeadingPt')
        heads={p['heading'] for p in selection.get('regionPairs',())}
        items=[metrics(shapes[i],words[i],sx,sy,fonts,heading_pt if i in heads else None) for i in role.sourceIds]
        if None in items:
            missing=[i for i,v in zip(role.sourceIds,items) if v is None]
            raise ValueError(f'无法确认文字框 {missing} 的原字体或字号，请保留原框或按授权手工布局')
        axis,boxes=allocate(zone,role.arrange,items)
        for ident,box in zip(role.sourceIds,boxes):
            plan.moves.append(Move(shapeId=ident,box=box))
        results.append(dict(groupId=zone['groupId'],arrangement=axis,estimates=[item[0] for item in items]))
        role.arrange=None
    return results
