"""Whole-slide decision layouts for native transfers from version 3, in points."""
from copy import deepcopy

from lxml import etree as E

from .component_fit import A, P, BODY, HEAD, content, fit, width, wrap, write_lines
from .components import frame, textbox
from .native_template import NS


def condition(shape, span, focus=False):
    text = content(shape)
    label, sep, value = text.partition('：')
    if not sep or not value or len(label) > 10:
        raise ValueError('风险、评估条目需以简短小标题和中文冒号开头')
    if focus:
        import re
        # Start the target block on its own line, leaving all delimiters in the text.
        value=re.sub(r'(?<=[。，、])(?=拟议目标|目标为|履约率|处理时长|未达目标|再决定)', '\n', value)
    # Prefer complete clauses. Avoid breaking numeric thresholds at the comparison sign.
    lines = []
    for clause in value.replace('；','；\n').splitlines():
        lines.extend(wrap(clause, BODY, 16, span-38, indicators=True))
    return dict(lines=[label+sep, *lines], heightPt=48+26*len(lines), sizePt=16)


def paint(shape, item, box):
    frame(shape, *box)
    props = shape.find(P+'spPr')
    for node in list(props):
        if node.tag in (A+'noFill', A+'solidFill', A+'gradFill'):
            props.remove(node)
    fill = E.Element(A+'solidFill')
    E.SubElement(fill,A+'srgbClr',val='F5FAFF')
    line = props.find(A+'ln')
    props.insert(props.index(line) if line is not None else len(props), fill)
    textbox(shape,deepcopy(shape),16,'123A62','l')
    write_lines(shape,item['lines'],BODY)
    body = shape.find(P+'txBody')
    body.find(A+'bodyPr').attrib.update(dict(lIns=str(16*12700),rIns=str(12*12700)))
    title = body.find('a:p/a:r/a:rPr', NS)
    title.attrib.update(dict(sz='1800',b='1'))
    title.find('a:solidFill/a:srgbClr', NS).set('val','055E99')


def balanced_bands(shapes, focus):
    """Minimize row count, then unequal fill and stranded short endings."""
    def candidate(w):
        spans=(w,836-w)
        items=[condition(s,span,focus) for s,span in zip(shapes,spans,strict=True)]
        counts=[]
        fill=[]
        penalty=0
        for item,span in zip(items,spans):
            lines=item['lines'][1:]
            lengths=[width(line,BODY,16)/(span-38) for line in lines]
            counts.append(len(lines))
            fill.append(sum(lengths))
            penalty+=sum(max(0,.32-x) for x in lengths)
        cost=(max(counts),sum(counts),abs(counts[0]-counts[1]),
              round(abs(fill[0]-fill[1])+penalty,3),abs(w-418))
        return cost,w,items
    _,w,items=min(candidate(w) for w in range(322,515,12))
    return w,items


def budget_bands(key, pairs, top, spacing, height, plan):
    # Only spend measured surplus. Preserve minimum content heights and outer margins.
    spare=max(0,int(plan['sparePt']))
    fraction=.65 if spacing=='balanced' else .40
    reserve=min(round(spare*fraction),round(height*.32))
    if reserve:
        plan=fit(key,pairs,502-height-reserve,spacing=spacing,top=top)
    plan['spaceBudget']=dict(topPt=top,bodyPt=502-height-reserve-top,
                             gapPt=14,conditionsPt=height+reserve,extraPt=reserve)
    return plan,height+reserve


def arrange(tree, page, pairs, top, spacing, layout):
    key = page['assetPlan']['componentId']
    fine = page['layoutSelection'].get('componentFitVersion')==4
    budget = page['layoutSelection'].get('spaceBudget',False)
    focus = fine and (budget or bool(page['assetPlan'].get('reviseFrom')))
    split_clauses = focus and not budget
    ids = {name for zone in page['compositionPlan']['flow'] if zone['priority']=='qualification'
           for name in zone['newIds']}
    group, = [g for g in tree.findall(P+'grpSp') if g.find('p:nvGrpSpPr/p:cNvPr',NS).get('name') in ids]
    shapes = group.findall(P+'sp')
    if layout == 'bands':
        # Give the longer condition more width, maintaining a shared baseline.
        if page['layoutSelection'].get('densityAware'):
            w,items=balanced_bands(shapes,split_clauses)
        else:
            a,b = [width(content(s),BODY,16) for s in shapes]
            w = min(468,max(370,round(836*a/(a+b))))
            items = [condition(s,span,focus) for s,span in zip(shapes,(w,836-w))]
        height = max(i['heightPt'] for i in items)
        plan = fit(key,pairs,502-height,spacing=spacing,top=top)
        if plan['sparePt'] < 0:
            raise ValueError('下方双栏与主体过密，请精简条件或试右侧布局')
        if budget:
            plan,height=budget_bands(key,pairs,top,spacing,height,plan)
        frame(group,52,516-height,856,height)
        boxes = [(0,0,w,height),(w+20,0,836-w,height)]
    elif layout == 'rail' and key == 'green-rows':
        # Estimate both columns, reserve enough room for the densest row.
        choices = []
        widths = range(282,391,18) if page['layoutSelection'].get('densityAware') else (302,326,350)
        for rail in widths:
            items = [condition(s,rail,split_clauses) for s in shapes]
            room = 514-top
            available = room-14-sum(i['heightPt'] for i in items)
            span = 856-rail-28
            diameter = 38 if spacing=='compact' else 44
            inset = diameter+14
            bw = span-inset
            rows = []
            for h,b in pairs:
                labels = wrap(h,HEAD,20,bw*.96)
                lines = wrap(b,BODY,17,bw*.96,indicators=True)
                rows.append(dict(labels=labels,lines=lines,needPt=len(labels)*32+len(lines)*27+8,
                                 maxLinePt=round(max(width(x,BODY,17) for x in lines),1)))
            spare = room-sum(r['needPt'] for r in rows)
            if min(available,spare)<0:
                continue
            y=top
            for row in rows:
                height=row['needPt']+spare/3
                row.update(topPt=round(y,2),heightPt=round(height,2))
                y+=height
            plan=dict(items=rows,spacing=spacing,bodyWidthPt=bw,headingWidthPt=bw,headingPt=20,
                      bodyPt=17,sparePt=spare,numberPt=diameter,labelOffsetPt=inset,spanPt=span)
            choices.append((min(available,spare),rail,plan,items,available))
        if not choices:
            raise ValueError('左右栏无法容纳当前文案，请精简或改用下方双栏')
        _,rail,plan,items,available=max(choices)
        first = items[0]['heightPt']+available/2
        frame(group,908-rail,top,rail,room)
        boxes = [(0,0,rail,first),(0,first+14,rail,room-first-14)]
    else:
        raise ValueError('右侧布局仅支持编号行')
    for shape,item,box in zip(shapes,items,boxes,strict=True):
        paint(shape,item,box)
        if fine:
            props=shape.find('p:txBody/a:bodyPr',NS)
            # Both bands share the same top baseline regardless of line count.
            inset = 12 if layout=='bands' else max(12,(box[3]-item['heightPt'])/2+10)
            if budget:
                # Keep both headings on one baseline and share extra height with line spacing.
                extra=(plan['spaceBudget']['extraPt'] if layout=='bands' else available/2)
                lines=max(len(i['lines']) for i in items)
                boost=min(25,int(extra*2/lines))
                inset=12+min(14,extra*.22)
                shape.find('p:txBody/a:p/a:pPr/a:lnSpc/a:spcPct',NS).set('val',str(110000+boost*1000))
            props.attrib.update(dict(anchor='t',tIns=str(round(inset*12700))))
        if focus:
            from .proof_review import emphasize
            item['emphasis']=emphasize(shape, 'conditions' if page['layoutSelection'].get('decisionFocus') else None,
                                           hierarchy=page['layoutSelection'].get('densityAware',False), semantic=budget)
        item['boxPt']=list(box)
    return dict(plan,layout=layout),items


def stack(plan,item,clone,inner,head,body,number):
    h=item['heightPt']
    span=plan['spanPt']
    bw=plan['bodyWidthPt']
    diameter=plan['numberPt']
    y=(h-item['needPt'])/2
    frame(clone,52,item['topPt'],span,h)
    frame(number,0,y,diameter,diameter)
    frame(inner,plan['labelOffsetPt'],0,bw,h)
    hh=len(item['labels'])*32
    frame(head,0,y,bw,hh)
    frame(body,0,y+hh+2,bw,len(item['lines'])*27)
    for rp in head.findall('.//a:rPr',NS):
        rp.set('sz','2000')
