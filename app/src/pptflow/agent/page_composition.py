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


def regroup(pairs, shapes, top, spacing, layout):
    """Position intact donor groups; return local boxes for the editable condition pair."""
    compact=spacing=='compact'
    diameter=36 if compact else 42
    inset=diameter+12
    room=516-top

    def group(pair,x,span,inline=False):
        h,b=pair
        label_width=width(h,HEAD,20)+8 if inline else span-inset
        bw=span-inset-(label_width+16 if inline else 0)
        if bw<140:
            raise ValueError('标题过长，改用清单或缩短标题')
        labels=wrap(h,HEAD,20,label_width*.96)
        lines=wrap(b,BODY,17,bw*.96,indicators=True)
        hh,bh=len(labels)*32,len(lines)*27
        need=max(diameter,max(hh,bh) if inline else hh+bh+3)
        return dict(labels=labels,lines=lines,needPt=need,xPt=x,spanPt=span,inline=inline,
                    headingWidthPt=label_width,bodyWidthPt=bw,
                    maxLinePt=round(max(width(t,BODY,17) for t in lines),1))

    # Compare narrow and wide placements with actual copy; never reduce font size.
    choices=[]
    if layout=='focus':w,items=balanced_bands(shapes,False)
    for split in range(358,479,20):
        if layout=='focus':
            rows=[group(pairs[0],52,split),group(pairs[1],72+split,836-split),
                  group(pairs[2],52,856,True)]
            need=max(i['heightPt'] for i in items)
            heights=[max(r['needPt'] for r in rows[:2]),rows[-1]['needPt']]
            spare=room-need-sum(heights)-28
            if spare<0:continue
            extra=min(26,spare*.38)
            h=need+extra
            boxes=[(0,0,w,h),(w+20,0,836-w,h)]
            outer=(52,516-h,856,h)
            first=heights[0]+(spare-extra)/2
            for r in rows[:2]:r.update(topPt=top,heightPt=first,alignPt=heights[0])
            rows[-1].update(topPt=top+first+14,heightPt=heights[-1]+(spare-extra)/2)
            score=(spare,-abs(rows[0]['needPt']-rows[1]['needPt']),-abs(split-418))
        else:
            # Evidence leads on the left; keep the risk block directly below it.
            rows=[group(pair,split+76,832-split) for pair in pairs]
            items=[condition(s,split) for s in shapes]
            free=room-14-sum(i['heightPt'] for i in items)
            spare=room-sum(r['needPt'] for r in rows)
            if min(free,spare)<0:continue
            h=items[1]['heightPt']+free*.6
            boxes=[(0,h+14,split,room-h-14),(0,0,split,h)]
            outer=(52,top,split,room)
            y=top
            for r in rows:
                r.update(topPt=y,heightPt=r['needPt']+spare/3)
                y+=r['heightPt']
            score=(min(free,spare),free+spare,-abs(split-388))
        plan=dict(items=rows,layout=layout,spacing=spacing,numberPt=diameter,labelOffsetPt=inset,
                  bodyPt=17,headingPt=20,sparePt=spare,conditionFramePt=list(outer))
        choices.append((score,plan,items,boxes))
    if not choices:raise ValueError('跨区组合过密，请简化分句或选 bands')
    _,plan,items,boxes=max(choices,key=lambda c:c[0])
    return plan,items,boxes


def position_group(plan,item,clone,inner,head,body,number):
    span,h=item['spanPt'],item['heightPt']
    inset,d=plan['labelOffsetPt'],plan['numberPt']
    hh,bh=32*len(item['labels']),27*len(item['lines'])
    y=(h-item.get('alignPt',item['needPt']))/2
    frame(clone,item['xPt'],item['topPt'],span,h)
    frame(number,0,(h-d)/2 if item['inline'] else y,d,d)
    frame(inner,inset,0,span-inset,h)
    if item['inline']:
        frame(head,0,0,item['headingWidthPt'],h)
        frame(body,item['headingWidthPt']+16,0,item['bodyWidthPt'],h)
    else:
        frame(head,0,y,item['headingWidthPt'],hh)
        frame(body,0,y+hh+3,item['bodyWidthPt'],bh)
    for rp in head.findall('.//a:rPr',NS):rp.set('sz','2000')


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
    if layout in ('ledger','ribbon'):
        from .evidence_panel import arrange_panel
        if key!='green-rows':raise ValueError('预算组合需选择编号组')
        plan,items,boxes=arrange_panel(pairs,shapes,top,spacing,layout,page['layoutSelection'].get('budgetPanel'))
        frame(group,*plan['conditionFramePt'])
    elif layout in ('focus','evidence'):
        if key!='green-rows' or not page['layoutSelection'].get('regroup'):
            raise ValueError('此构图仅适用于支持跨区重排的编号行')
        plan,items,boxes=regroup(pairs,shapes,top,spacing,layout)
        frame(group,*plan['conditionFramePt'])
    elif layout == 'bands':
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
                extra=(min(b[3]-i['heightPt'] for i,b in zip(items,boxes))
                       if layout in ('focus','ledger','ribbon') else box[3]-item['heightPt'] if layout=='evidence'
                       else plan['spaceBudget']['extraPt'] if layout=='bands' else available/2)
                lines=max(len(i['lines']) for i in items)
                boost=min(25,int(extra*2/lines))
                inset=12+(extra*.35 if layout=='evidence' else min(14,extra*.22))
                shape.find('p:txBody/a:p/a:pPr/a:lnSpc/a:spcPct',NS).set('val',str(110000+boost*1000))
            props.attrib.update(dict(anchor='t',tIns=str(round(inset*12700))))
        if focus:
            from .proof_review import emphasize
            item['emphasis']=emphasize(shape, 'conditions' if page['layoutSelection'].get('decisionFocus') else None,
                                           hierarchy=page['layoutSelection'].get('densityAware',False), semantic=budget)
        if layout=='evidence' and item is items[1]:
            shape.find('p:spPr/a:solidFill/a:srgbClr',NS).set('val','073D71')
            if extra>=18:
                shape.find('p:txBody/a:p/a:r/a:rPr',NS).set('sz','2100')
            for rp in shape.findall('p:txBody/a:p/a:r/a:rPr',NS):
                color=rp.find('a:solidFill/a:srgbClr',NS)
                accent=color.get('val') in ('055E99','006970')
                color.set('val','FFE6A3' if accent else 'FFFFFF')
                if accent:rp.set('b','1')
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
