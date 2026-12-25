"""Arrange editable decision rows, donor plates and a source-bound allocation chart."""
import base64
from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
import re

from lxml import etree as E
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Pt

from .component_fit import A, P, BODY, HEAD, width, wrap
from .components import CATALOG, frame
from .native_template import NS


def allocation(block):
    rows=block.get('rows') or []
    if len(rows)!=5 or any(len(r)!=2 for r in rows):
        return
    if '预算' not in str(rows[0][1]) or '万元' not in str(rows[0][1]):
        return
    values=[]
    for name,raw in rows[1:]:
        label=str(name).strip()
        if name is None or not label or re.search('合计|总计|小计',label) or width(label,BODY,14)>98:
            return
        if not re.fullmatch(r'\d{1,6}(?:\.\d{1,2})?',str(raw).strip()) or Decimal(str(raw))<=0:
            return
        values.append(dict(label=label,amount=str(raw).strip()))
    if len({v['label'] for v in values})!=4:return
    return dict(blockId=block['blockId'],items=values,unit='万元',
                total=str(sum(Decimal(v['amount']) for v in values)))


def freeze_panels(metadata,outline,documents):
    for page in outline.get('pages',[]):
        selection=metadata['layoutSelections'].get(page['slideId']) or {}
        keys={o['componentId'] for o in selection.get('componentCandidates',[])}
        if not {'green-cards','green-rows'}<=keys:continue
        panels=[dict(panel,sourceId=d['sourceId']) for d in documents
                if d['sourceId'] in page.get('sourceIds',[]) for block in d['blocks']
                if (panel:=allocation(block))]
        if len(panels)==1:
            selection['budgetPanel']=panels[0]


def arrange_panel(pairs,shapes,top,spacing,layout,source):
    from .page_composition import balanced_bands
    if not source:raise ValueError('缺少唯一且可核对的预算分配表')
    amounts=re.findall(r'(\d+(?:\.\d+)?)\s*万元',' '.join(b for _,b in pairs))
    if not amounts or any(Decimal(a)!=Decimal(source['total']) for a in amounts):
        raise ValueError('请在总额申请正文中保留与分配表一致的万元合计')
    w,items=balanced_bands(shapes,False)
    footer=max(i['heightPt'] for i in items)+10
    ribbon=layout=='ribbon'
    span=856 if ribbon else 536
    diameter=34 if spacing=='compact' else 38
    offset=diameter+12
    hw=max(width(h,HEAD,19) for h,_ in pairs)+9
    bw=span-offset-hw-13
    if bw<230:raise ValueError('事项标题过长，缩短标题或使用清单')
    rows=[]
    for label,body in pairs:
        lines=wrap(body,BODY,16,bw*.96,indicators=True)
        if len(lines)>1 and '；' in body:
            start,_,rest=body.partition('；')
            clauses=wrap(start+'；',BODY,16,bw*.96,indicators=True)+wrap(rest,BODY,16,bw*.96,indicators=True)
            if len(clauses)<=len(lines)+1:
                lines=clauses
        rows.append(dict(labels=[label],lines=lines,needPt=max(diameter,26*len(lines)),
                         maxLinePt=round(max(width(t,BODY,16) for t in lines),1)))
    bottom=516-footer-14
    room=bottom-top-(70 if ribbon else 0)
    spare=room-sum(r['needPt'] for r in rows)
    if spare<0 or (not ribbon and room<204):
        raise ValueError('预算图与职责过密，请精简重复文字或切换布局')
    y=top
    for row in rows:
        height=row['needPt']+spare/3
        row.update(topPt=y,heightPt=height)
        y+=height
    box=[52,bottom-60,856,60] if ribbon else [610,top,298,room]
    plan=dict(layout=layout,items=rows,bodyWidthPt=bw,headingWidthPt=hw,spacing=spacing,
              bodyPt=16,headingPt=19,sparePt=spare,numberPt=diameter,labelOffsetPt=offset,
              gapPt=13,spanPt=span,panelBoxPt=box,conditionFramePt=[52,516-footer,856,footer],
              evidence=source,plateSource=dict(componentId='green-cards',slide=4,group=44 if ribbon else 43))
    return plan,items,[(0,0,w,footer),(w+20,0,836-w,footer)]


def add_panel(tree,plan,library,next_id):
    source=plan['evidence']
    rows=source['items']
    values=[Decimal(r['amount']) for r in rows]
    x,y,w,h=plan['panelBoxPt']
    ribbon=plan['layout']=='ribbon'
    raw=base64.b64decode(library['green-cards']['xml'],validate=True)
    if sha256(raw).hexdigest()!=CATALOG['green-cards']['digest']:
        raise ValueError('卡片来源与冻结版本不符')
    gid=plan['plateSource']['group']
    plate=deepcopy(E.fromstring(raw).xpath('.//p:grpSp[p:nvGrpSpPr/p:cNvPr/@id=$g]/p:sp',
                                           namespaces=NS,g=str(gid))[0])
    for node in plate.findall(P+'txBody'):plate.remove(node)
    frame(plate,0,0,w,h)
    for color in plate.iter(A+'srgbClr'):
        color.set('val',{'4A7874':'09588C','426F63':'062D55','EFEFEF':'E3F0FA'}.get(color.get('val'),color.get('val')))
    deck=Presentation()
    slide=deck.slides.add_slide(deck.slide_layouts[6])
    group=slide.shapes.add_group_shape()

    def label(text,left,top,span,size,color,bold=False,align=PP_ALIGN.LEFT):
        if width(text,HEAD if bold else BODY,size)>(span-(7 if align==PP_ALIGN.RIGHT else 0))*.98:
            raise ValueError('分项文字无法容纳，请改用其他组合')
        shape=group.shapes.add_textbox(Pt(left),Pt(top),Pt(span),Pt(size*1.65))
        body=shape.text_frame
        body.margin_left=body.margin_top=body.margin_bottom=0
        body.margin_right=Pt(7) if align==PP_ALIGN.RIGHT else 0
        body.vertical_anchor=MSO_ANCHOR.MIDDLE
        body.auto_size=None
        body.word_wrap=False
        p=body.paragraphs[0]
        p.alignment=align
        r=p.add_run()
        r.text=text
        r.font.name=HEAD if bold else BODY
        r.font.size=Pt(size)
        r.font.bold=bold
        r.font.color.rgb=RGBColor.from_string(color)
        E.SubElement(r._r.get_or_add_rPr(),A+'ea',typeface=r.font.name)

    def bar(left,top,span,height,color):
        shape=group.shapes.add_shape(MSO_SHAPE.RECTANGLE,Pt(left),Pt(top),Pt(span),Pt(height))
        shape.fill.solid()
        shape.fill.fore_color.rgb=RGBColor.from_string(color)
        shape.line.fill.background()
        shape._element.remove(shape._element.find(P+'txBody'))

    total=source['total']
    if ribbon:
        label('拟议分配',14,6,86,15,'073D71',True)
        label('单位：万元',14,31,86,12,'285474')
        left=106
        for row,v,color in zip(rows,values,['07558B','158182','376FAC','845C20']):
            span=float(v/sum(values))*(w-120)
            bar(left,9,span,42,color)
            label(row['label']+'  '+row['amount'],left+3,17,span-6,14,'FFFFFF',True,PP_ALIGN.CENTER)
            left+=span
    else:
        label('拟议预算分配',18,12,156,17,'FFFFFF',True)
        label(total+' 万元',170,9,w-188,19,'FFE6A3',True,PP_ALIGN.RIGHT)
        step=(h-61)/4
        for i,(row,v) in enumerate(zip(rows,values)):
            mid=50+step*(i+.5)
            label(row['label'],18,mid-12,102,14,'FFFFFF')
            bar(123,mid-4,98,8,'396589')
            bar(123,mid-4,float(v/max(values))*98,8,'F7D99A')
            label(row['amount'],226,mid-14,w-244,16,'FFFFFF',True,PP_ALIGN.RIGHT)
    group._element.insert(2,plate)
    frame(group._element,x,y,w,h)
    for i,nv in enumerate(group._element.iter(P+'cNvPr'),next_id):
        nv.set('id',str(i))
        nv.set('name','allocation-'+str(i))
    tree.append(group._element)
