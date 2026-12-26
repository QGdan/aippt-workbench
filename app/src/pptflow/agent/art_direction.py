"""Reason about evidence, grouping and readable space without a reference target."""
from collections import defaultdict
from lxml import etree as E
from .native_template import NS
from .design_space import content


def reasoning(book,page,relation):
    from .design_space import comparable,measure
    rows = content(page)
    # Compare the same copy at the same type size. This is a width probe, not a fit guarantee.
    spacing = book['spacing']
    wide = 1280-2*spacing['margin']-32
    narrow = (wide-spacing['gutter']-32)/2
    probes = []
    for row in rows:
        pair = [measure(book,row['text'],'body',(w-12)/1.12) for w in (wide,narrow)]
        if all(m['status']=='measured' for m in pair):
            probes.append(dict(id=row['id'],lines=[len(m['lines']) for m in pair]))
    if comparable(rows):
        purpose = '对齐同维字段，沿同轴找差异。核对单位、分母和时段后再比较'
    elif relation in ('process','timeline'):
        purpose = '沿一条轴读先后，事件紧邻时间。没有时间依据时只表达步骤'
    elif relation=='allocation':
        purpose = '总量与条件同组，分项沿同一边界核对。缺分母不用占比图'
    elif relation=='comparison':
        purpose = '先找公共维度，缺项分列说明，不暗示数值可比'
    elif not rows:
        purpose = '主体与标题互让，删掉不承载信息的说明区'
    else:
        purpose = '并列才等权。存在主张与证据时以主张领读，图像靠近被解释对象'
    return dict(purpose=purpose,keepTogether=[r['id'] for r in rows if r['keep']],
                fullAndHalfLines=probes,items=len(rows))


def describe(book):
    from .native_clusters import bounds
    for item in book['clusters'].values():
        props = [E.fromstring(p.encode()) for p in item['layers']]
        x,y,w,h = bounds(props[0])
        roles = []
        for p in props[1:]:
            u,v,sw,sh = bounds(p)
            kind = p.find('a:prstGeom',NS)
            shape = kind.get('prst') if kind is not None else 'custom'
            purpose = ('direction' if 'arrow' in shape.lower() else
                       'divider' if min(sw,sh)/max(sw,sh)<.08 else 'symbol')
            roles.append(dict(role=purpose,geometry=shape,
                box=[round(n*100) for n in ((u-x)/w,(v-y)/h,sw/w,sh/h)]))
        item['structure'] = dict(base=item['kind'],children=roles,
                                 ratio=round(w/h,2),meaning=book['motifs'].get(item['motif'],{}).get('label','需看图确认'))


def matches(book,page):
    by_motif = defaultdict(list)
    for key,item in book['clusters'].items():
        by_motif[item['motif']].append(key)
    result = []
    for motif,keys in by_motif.items():
        spec = book['motifs'].get(motif,{})
        candidates = [row['id'] for row in content(page)
                      if any(token in row['text'] for token in spec.get('terms',[]))]
        result.append(dict(variants=keys,fit=candidates,
                           **book['clusters'][keys[0]]['structure']))
    return result


def review(book,views,page):
    matches_by_key = {key:m for m in matches(book,page) for key in m['variants']}
    for v in views:
        recipe = v['recipe']
        advice = []
        for cid,key in recipe['clusters'].items():
            info = matches_by_key[key]
            if cid not in info['fit']:
                advice.append(f"{cid} 的{info['meaning']}缺少文字依据，核对用途或移除")
        signal = v['visualEvidence']
        if recipe['structure']=='grid' and signal['longestWrap']>1:
            advice.append('核对换行后的对比基线。长短差异大时比较纵排，避免逐格折返')
        if recipe.get('focusPhrase'):
            advice.append('检查陈述、范围和条件是否连贯' if 'issues' in v.get('readingFocus',{}) else '检查放大后的短语与范围、审批条件能否一眼连读')
        if recipe['parts']:
            advice.append('遮住图片后若不损失证据且文字拥挤，先缩小图片再比较')
        if len(views)>1:
            v['layoutDelta'] = {key:signal[key]-views[0]['visualEvidence'][key]
                                for key in ('quiet','longestWrap')}
        v['artDirection'] = advice or ['核对结论、图形、限定语的阅读先后']


def spotlight(node,row,phrase,box,book,fit,draw,ink,accent):
    from .design_space import TOKEN
    text = row['text']
    start = text.find(phrase)
    end = start+len(phrase)
    if text.count(phrase)!=1 or any(m.start()<k<m.end() for m in TOKEN.finditer(text) for k in (start,end)):
        raise ValueError('重点短语必须在原文唯一出现，保留数字、限定词与单位')
    x,y,w,h = box
    # A line break replaces only the separator between the two clauses.
    tail = text[end:].lstrip('，,；; ')
    parts = [(text[:start],'heading'),(phrase,'number'),(tail,'body')]
    parts = [(text,'body')] if book.get('plainData') else [(t,r) for t,r in parts if t]
    gap = max(8,book['spacing']['group']//2)
    heights = []
    for t,r in parts:
        metrics = fit(t,r,w)
        if r=='number' and len(metrics['lines'])!=1:
            raise ValueError('重点短语需整行容纳，请调宽重点区')
        heights.append(round(metrics['height'])+12)
    used = sum(heights)+(len(parts)-1)*gap
    if draw is None:
        return used
    if used>h:
        raise ValueError('重点区高度不足，切换构图')
    y += (h-used)//2
    for (t,r),height in zip(parts,heights):
        draw(node,t,r,[x,y,w,height],accent if r=='number' else ink)
        y += height+gap
