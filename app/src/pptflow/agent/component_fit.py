"""Measure native component candidates in slide points, then fit the final copy."""
import re
from copy import deepcopy
from functools import lru_cache

from PIL import ImageFont
from lxml import etree as E

from .foreground import font_file
from .native_template import NS

HEAD = '阿里巴巴普惠体 B'
BODY = '思源黑体 CN Regular'
A = '{' + NS['a'] + '}'
P = '{' + NS['p'] + '}'


@lru_cache(maxsize=4)
def font(face):
    path = font_file(face, face == HEAD)
    return ImageFont.truetype(str(path), 128) if path and path.is_file() else None


def width(text, face, size):
    face_font = font(face)
    if face_font:
        return face_font.getlength(text) * size / 128
    return sum(.65 if c.isascii() else 1 for c in text) * size


def wrap(text, face, size, limit, *, indicators=False):
    """Prefer clause boundaries and balanced lines. Never discard a character."""
    lines = []
    for paragraph in text.split('\n'):
        rest = paragraph
        while width(rest, face, size) > limit and len(rest) > 1:
            candidates = []
            # Keep dates, quantities, actor suffixes and field names intact.
            spans = re.finditer(r'\d+(?:年\d+月\d+日|(?:至\d+)?周|万元|%)?|负责人|主管|字段|试点|授权|扩点|复核', rest)
            protected = {pos for match in spans for pos in range(match.start()+1, match.end())}
            if indicators:
                for token in re.finditer(r'(?:处理时长中位数|预约履约率|履约率|中位数)?[≥≤<>]?\d+(?:\.\d+)?(?:小时|%|％)|第?\d+[—至-]\d+周|中位数|履约率|处理时长|信息化负责人|运营主管',rest):
                    protected.update(range(token.start()+1,token.end()))
            total = width(rest, face, size)
            target = min(limit, total / 2)
            for i in range(1, len(rest)):
                w = width(rest[:i], face, size)
                if w > limit:
                    break
                left, right = rest[i-1], rest[i]
                cost = abs(w - target)
                if left in '。；！？':
                    cost -= limit * .55
                elif left in '，、：':
                    cost -= limit * .25
                if i in protected or right in '。，；：、！？）%万元年月日周' or (left.isascii() and right.isascii() and not left.isspace()):
                    cost += limit * 3
                if total - w > limit and target < limit:
                    cost += limit
                candidates.append((cost, i))
            cut = min(candidates, default=(0, 1))[1]
            lines.append(rest[:cut])
            rest = rest[cut:]
        lines.append(rest)
    return lines


def fit(key, pairs, bottom=401, *, spacing=None, top=82):
    rows = key == 'green-rows'
    hs, bs = (21, 17) if rows else (19, 15)
    hw = min(240, max(156, round(max(width(h, HEAD, hs) for h, _ in pairs)) + 10)) if rows else 252
    bw = 765 - hw - 18 if rows else 252
    geometry = {}
    if spacing and rows:
        compact = spacing == 'compact'
        hw = min(226, max(68, round(max(width(h, HEAD, hs) for h, _ in pairs) / .96) + 5))
        diameter = min(49, max(39, round(hw * .18) + (23 if compact else 29)))
        inset = diameter + (12 if compact else 17)
        gap = 12 if compact else 21
        bw = 856 - inset - hw - gap
        geometry = dict(numberPt=diameter, labelOffsetPt=inset, gapPt=gap)
    items = []
    for h, b in pairs:
        labels = wrap(h, HEAD, hs, hw * .96)
        lines = wrap(b, BODY, bs, bw * .96)
        hh, bh = len(labels) * hs * 1.65, len(lines) * bs * 1.65
        need = max(64, hh, bh + 20*(len(lines)-1)) if rows else 82 + hh + bh
        items.append(dict(labels=labels, lines=lines, needPt=round(need, 1),
                          maxLinePt=round(max(width(x, BODY, bs) for x in lines), 1)))
    available = bottom - top
    extra = available - (sum(i['needPt'] for i in items) if rows else max(i['needPt'] for i in items))
    y = top
    for item in items:
        h = item['needPt'] + extra / len(items) if rows else available
        item.update(topPt=round(y, 2), heightPt=round(h, 2))
        if rows:
            y += h
    return dict(**geometry, **(dict(spacing=spacing) if spacing else {}), items=items, sparePt=round(extra, 1), headingWidthPt=hw, bodyWidthPt=bw,
                headingPt=hs, bodyPt=bs, measured=all(font(face) for face in (HEAD, BODY)))


def preflight(options, bullets, live_preview=False):
    pairs = []
    for bullet in bullets:
        label, sep, body = bullet.partition('：')
        pairs.append((label if sep else '', body if sep else bullet))
    for option in options:
        option['preflight'] = fit(option['componentId'], pairs, 442, spacing='balanced', top=123) if live_preview else fit(option['componentId'], pairs)
    options.sort(key=lambda x: (x['preflight']['sparePt'] < 0,
                                max(len(i['lines']) for i in x['preflight']['items']),
                                -x['preflight']['sparePt']))


def content(shape):
    return ''.join(shape.xpath('.//a:t/text()', namespaces=NS))


def write_lines(shape, lines, face):
    """Keep paragraph formatting and replace only the uniform component text runs."""
    body = shape.find(P+'txBody')
    first = body.find(A+'p')
    run = first.find(A+'r')
    if run is None:
        return
    for p in body.findall(A+'p'):
        body.remove(p)
    p = E.SubElement(body, A+'p')
    p.append(deepcopy(first.find(A+'pPr')))
    for i, line in enumerate(lines):
        if i:
            E.SubElement(p, A+'br')
        r = deepcopy(run)
        for tag in ('latin', 'ea'):
            r.find('a:rPr/a:'+tag, NS).set('typeface', face)
        r.find(A+'t').text = line
        p.append(r)


def boundary(tree, page, upgraded=False):
    from .components import frame, textbox
    ids = {name for zone in page['compositionPlan']['flow'] if zone['priority']=='qualification'
           for name in zone['newIds']}
    groups = [g for g in tree.findall(P+'grpSp') if g.find('p:nvGrpSpPr/p:cNvPr', NS).get('name') in ids]
    if upgraded and (len(groups)!=1 or len(groups[0].findall(P+'sp'))!=3 or len(groups[0])!=5
                     or not all(content(s) for s in groups[0].findall(P+'sp'))):
        raise ValueError('新版审批区域需要同一组中的状态、风险和评估三条独立文字')
    if len(groups) != 1:
        return 451, []
    group = groups[0]
    shapes = group.findall(P+'sp')
    if not shapes or len(shapes) > 3 or len(group) != len(shapes)+2 or not all(content(s) for s in shapes):
        return 451, []
    plan = []
    for i, shape in enumerate(shapes):
        size = 18 if not i else 16
        lines = wrap(content(shape), BODY, size, 832)
        plan.append(dict(lines=lines, sizePt=size, heightPt=27*len(lines)+3))
    if upgraded:
        # Move the status out of the footer group, keeping its original editable ID.
        status = shapes.pop(0)
        item = plan[0]
        group.remove(status)
        tree.append(status)
        frame(status, 52, 74, 856, item['heightPt'])
        textbox(status, deepcopy(status), 18, '074D84', 'l', True)
        write_lines(status, item['lines'], BODY)
        if len(item['lines'])>2:
            raise ValueError('请缩短待批状态和本次授权范围')
    footer = plan[1:] if upgraded else plan
    height = sum(i['heightPt'] for i in footer)
    top = 516 - height
    if top < 367:
        raise ValueError('审批边界文字过长，请保留触发条件与处置，详细依据放入讲稿')
    frame(group, 52, top, 856, height)
    y = 0
    for i, (shape, item) in enumerate(zip(shapes, footer)):
        frame(shape, 0, y, 856, item['heightPt'])
        textbox(shape, deepcopy(shape), item['sizePt'], '074D84' if not i and not upgraded else '123A62', 'l', not i and not upgraded)
        write_lines(shape, item['lines'], BODY)
        if upgraded:
            # Emphasize only a short lead-in, never the whole condition.
            run = shape.find('p:txBody/a:p/a:r', NS)
            text = run.find(A+'t')
            prefix, sep, tail = (text.text or '').partition('：')
            if sep and tail and len(prefix)<=8:
                detail = deepcopy(run)
                detail.find(A+'t').text = tail
                text.text = prefix + sep
                run.find(A+'rPr').set('b','1')
                run.addnext(detail)
        if (page['layoutSelection'].get('componentFitVersion')==4
                and (page['assetPlan'].get('reviseFrom') or page['layoutSelection'].get('spaceBudget'))
                and page['assetPlan'].get('layout','classic')=='classic'):
            from .proof_review import emphasize
            item['emphasis']=emphasize(shape, 'conditions' if page['layoutSelection'].get('decisionFocus') else None,
                                           hierarchy=page['layoutSelection'].get('densityAware',False),
                                       semantic=page['layoutSelection'].get('spaceBudget',False))
        y += item['heightPt']
    return top - 14, plan


def prepare(tree, page):
    version = page['layoutSelection'].get('componentFitVersion')
    upgraded = version in (2,3,4)
    bottom, note = boundary(tree, page, upgraded)
    pairs = []
    for group in page['layoutSelection']['narrativeBinding']['groups']:
        values = [content(tree.xpath('.//p:sp[p:nvSpPr/p:cNvPr/@id=$id]', namespaces=NS, id=str(i))[0])
                  for i in group['textIds'][1:]]
        pairs.append(values)
    spacing = page['assetPlan'].get('spacing','balanced') if upgraded else None
    layout = page['assetPlan'].get('layout','classic')
    if version in (3,4) and layout!='classic':
        from .page_composition import arrange
        plan,items = arrange(tree,page,pairs,93+note[0]['heightPt'],spacing,layout)
        return dict(plan,boundary=[note[0],*items])
    plan = fit(page['assetPlan']['componentId'], pairs, bottom, spacing=spacing,
               top=93+note[0]['heightPt'] if upgraded else 82)
    if plan['sparePt'] < 0:
        raise ValueError('当前组件文字容纳不下，请压缩重复表述或改选组件')
    return dict(plan, boundary=note)


def position(plan, index, clone, inner, head, body, number, plate=None):
    from .components import frame
    item = plan['items'][index]
    y, h = item['topPt'], item['heightPt']
    if plan.get('layout') in ('focus','evidence'):
        from .page_composition import position_group
        position_group(plan,item,clone,inner,head,body,number)
        write_lines(head,item['labels'],HEAD)
        write_lines(body,item['lines'],BODY)
        return
    hw, bw = plan['headingWidthPt'], plan['bodyWidthPt']
    if plan.get('layout')=='rail':
        from .page_composition import stack
        stack(plan,item,clone,inner,head,body,number)
    elif plate is None and 'numberPt' in plan:
        diameter, inset = plan['numberPt'], plan['labelOffsetPt']
        span=plan.get('spanPt',856)
        frame(clone, 52, y, span, h)
        frame(number, 0, (h-diameter)/2, diameter, diameter)
        frame(inner, inset, 0, span-inset, h)
        frame(head, 0, 0, hw, h)
        frame(body, hw+plan['gapPt'], 0, bw, h)
    elif plate is None:
        frame(clone, 52, y, 850, h)
        frame(number, 0, (h-64)/2, 64, 64)
        frame(inner, 85, 0, 765, h)
        frame(head, 0, 0, hw, h)
        frame(body, hw+18, 0, bw, h)
    else:
        frame(clone, 46+index*296, y+8, 276, h-16)
        frame(plate, 0, 0, 276, h-16)
        if plan.get('spacing'):
            number_h = 36 if plan['spacing']=='compact' else 46
            frame(number, 40, 6, 196, number_h)
        else:
            frame(number, 40, 6, 196, 50)
        start = number_h + 8 if plan.get('spacing') else 56
        frame(inner, 12, start, 252, h-18-start)
        hh = max(32*len(item['labels']), min(80, h-74-26*len(item['lines'])))
        frame(head, 0, 0, hw, hh)
        frame(body, 0, hh, bw, h-18-start-hh)
    write_lines(head, item['labels'], HEAD)
    write_lines(body, item['lines'], BODY)
