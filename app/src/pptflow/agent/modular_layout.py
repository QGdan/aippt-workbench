"""Content-driven track search and editable assembly for mixed evidence pages."""
from functools import lru_cache
from itertools import combinations
from math import ceil
import re
from lxml import etree as E
from PIL import Image, ImageStat
from .art_direction import spotlight
from .native_workspace import NativeObject, common_axis
from .scene_layers import scene, detail
from .type_scale import advance


def periodic(categories):
    """Only a regular increasing series on one calendar scale supports a trend."""
    ticks = []
    for label in categories:
        match = re.fullmatch(r'(\d{4})(?:[-/年](0?[1-9]|1[0-2])月?|[- ]?[Qq]([1-4])|年)?',str(label).strip())
        if not match:
            return False
        year,month,quarter = match.groups()
        scale = 12 if month else 4 if quarter else 1
        ticks.append((scale,int(year)*scale+int(month or quarter or 0)))
    steps = {b[1]-a[1] for a,b in zip(ticks,ticks[1:])}
    return len(ticks)>=3 and len({t[0] for t in ticks})==1 and len(steps)==1 and min(steps)>0


def encoding(data,requested,book):
    categories,series = data['categories'],data['series']
    if not categories or not series:
        raise ValueError('数据缺少分类或系列')
    def width(value):
        w = advance(str(value),15,book['family'],False)
        if w is None:
            raise ValueError('无法实测数据标签')
        return ceil(w)
    n = len(categories)
    ordered = periodic(categories)
    if requested=='line' and not ordered:
        raise ValueError('折线需要至少三个同尺度、等间隔递增的日历分类，请改柱图或表格')
    longest = max(map(width,categories))
    labels = max(width(v) for s in series for v in s['values'])
    legend = sum(width(s['name'])+42 for s in series)
    kind = requested or ('line' if ordered else 'column')
    points = n*len(series)
    show = points<=12
    slot = max(longest+12, (labels+12)*len(series) if show else 26*len(series))
    minimum = max(300,64+n*slot,legend)
    if not requested and (minimum>1120 or len(series)>4):
        kind = 'table'
    if kind=='table':
        headers = [data.get('categoryLabel') or '类别']+[s['name'] for s in series]
        if data.get('period'):
            headers.append(data['period'])
        minimum = len(headers)*(max(longest,labels,max(map(width,headers)))+32)
        height = 42*(n+1)
        reason = '保留逐项数值和分类，便于查数'
    else:
        height = 172+24*len(series)+(18 if show else 0)
        reason = '等间隔日历序列，保留时间顺序' if kind=='line' else '分类按原顺序共用数值基线'
    return dict(kind=kind,minWidth=minimum,minHeight=height,showValues=show and kind!='table',
                unit=data.get('unit'),categories=n,series=len(series),reason=reason)


def search(area,blocks,measure,gutter,gap,tracks,links,variant,shared=False,balance=False):
    """Build feasible vertical stacks, then choose disjoint stacks covering every block."""
    x,y,w,h = area
    ids = tuple(blocks)
    if not 1<=len(ids)<=9:
        raise ValueError('当前蓝图除标题外可容纳 1 至 9 个独立区域，请合并次要说明')
    if tracks and (any(not t for t in tracks) or sorted(sum(tracks,[]))!=sorted(ids)):
        raise ValueError('tracks 须按读序覆盖每个 bN 与 pN 一次，合成主体 p2 随 p1')
    @lru_cache(None)
    def stack(keys,width):
        sizes = [measure(k,width) for k in keys]
        if None in sizes:
            return None
        free = h-gap*(len(keys)-1)-sum(sizes)
        if free<0:
            return None
        weights = [blocks[k]['weight'] for k in keys]
        total = sum(weights)
        cursor = 0
        shapes = []
        loss = 0
        for k,size,weight in zip(keys,sizes,weights):
            extra = round(free*(cursor+weight)/total)-round(free*cursor/total)
            cursor += weight
            height = size+extra
            shapes.append(height)
            item = blocks[k]
            if 'aspect' in item:
                ratio = width/height/item['aspect']
                loss += (1-min(ratio,1/ratio))*width*height
            elif 'plot' in item:
                loss += max(0,1.22*size-height)*width
            else:
                loss += extra*width*.65
        return loss,shapes

    def divisions(keys,count):
        if count==1:
            yield (keys,)
            return
        # Keep each group internally in source order and visit each partition once.
        for n in range(len(keys)-count+1):
            for subset in combinations(keys[1:],n):
                head = (keys[0],*subset)
                for tail in divisions(tuple(k for k in keys if k not in head),count-1):
                    yield (head,*tail)

    charts = [k for k,b in blocks.items() if b['kind'] in ('line','column')] if shared else []
    best = {}
    feasible = 0
    for count in ([len(tracks)] if tracks else range(1,min(3,len(ids))+1)):
        available = w-gutter*(count-1)
        widths = {tuple([available//count]*(count-1)+[available-(available//count)*(count-1)])}
        for i in range(count):
            for pct in range(25,71,5) if count>1 else ():
                minor = round(available*(100-pct)/100/(count-1))
                sizes = [minor]*count
                sizes[i] = available-minor*(count-1)
                widths.add(tuple(sizes))
        groups = [tuple(map(tuple,tracks))] if tracks else divisions(ids,count)
        for columns in groups:
            positions = {k:(i,j) for i,col in enumerate(columns) for j,k in enumerate(col)}
            distance = sum(2*abs(positions[a][0]-positions[b][0])+abs(positions[a][1]-positions[b][1])
                           for a,b in links)
            for sizes in sorted(widths):
                stacks = [stack(col,width) for col,width in zip(columns,sizes)]
                if any(s is None for s in stacks):
                    continue
                cost = sum(s[0] for s in stacks)/(w*h)+.065*distance
                if balance:
                    aligned={}
                    # Evaluate baselines after equal-scale charts have returned
                    # their excess height to the next item in each track.
                    shared_h=min((stacks[positions[k][0]][1][positions[k][1]] for k in charts),default=0)
                    for col,width,(_,heights) in zip(columns,sizes,stacks):
                        top=spare=0
                        for key,height in zip(col,heights):
                            if key in charts:
                                spare+=height-shared_h
                                height=shared_h
                            else:
                                height+=spare
                                spare=0
                            if blocks[key]['kind']=='cluster':
                                aligned.setdefault(top,[]).append((height,measure(key,width)))
                            top+=height+gap
                    for band in aligned.values():
                        # A shared row can only shrink to the tallest measured minimum.
                        if min(v[0] for v in band)<max(v[1] for v in band):
                            cost+=1
                if len(charts)>1:
                    # Prefer parallel comparison with a shared baseline and equal width.
                    heights,starts,extents = [],[],[]
                    for key in charts:
                        i,j = positions[key]
                        heights.append(stacks[i][1][j])
                        starts.append(sum(stacks[i][1][:j])+j*gap)
                        extents.append(sizes[i])
                    if min(heights)<max(blocks[k]['plot']['minHeight'] for k in charts):
                        continue
                    cost += .25*((max(starts)-min(starts)+max(heights)-min(heights))/h
                                 +(max(extents)-min(extents))/w)
                feasible += 1
                if columns not in best or best[columns][0]>cost:
                    best[columns] = cost,sizes,stacks
    if not best:
        raise ValueError('没有完整容纳要点、图例和分类的构图，请调整分组、改用表格或移除装饰图')
    ordered = sorted(best,key=lambda t:best[t][0])
    columns = ordered[0]
    if variant and len(ordered)>1:
        columns = next((t for t in ordered if len(t)!=len(columns)),ordered[1])
    _,sizes,stacks = best[columns]
    boxes = {}
    for col,width,(_,heights) in zip(columns,sizes,stacks):
        top = y
        for k,height in zip(col,heights):
            boxes[k] = [x,top,width,height]
            top += height+gap
        x += width+gutter
    return dict(boxes=boxes,tracks=[list(c) for c in columns],feasible=feasible,groupings=len(best))


def compose(recipe,area,rows,assets,datasets,book,group,fit,draw,split,ink,accent,rule,needs,objects,canvas,flow):
    from .layout_system import arrange
    by_id = {r['id']:r for r in rows}
    if (recipe.evidenceRef or recipe.plate or recipe.badge or recipe.focusPhrase or recipe.bands or
            recipe.sceneSide or recipe.wrapContour or recipe.freeScene or recipe.imageLinks):
        raise ValueError('自由组合使用 metrics、parts、clusters 和 tracks，不能同时使用旧配对、分带或绕排')
    if any(not phrase.strip() for phrase in recipe.metrics.values()):
        raise ValueError('关键数字必须包含可见原文')
    if (not (recipe.metrics.keys()|recipe.clusters.keys())<=by_id.keys()
            or recipe.metrics.keys() & recipe.clusters.keys()):
        raise ValueError('数字和原生组件分别绑定不同的实际要点')
    if recipe.sceneAnchor and (len(recipe.parts)<2 or any(p.kind!='image' for p in recipe.parts[:2])):
        raise ValueError('合成场景需要前两项为环境和透明主体图片')
    parts = {f'p{i}':p for i,p in enumerate(recipe.parts,1) if i!=2 or not recipe.sceneAnchor}
    if not recipe.plotByRef.keys()<={p.ref for p in parts.values() if p.kind=='chart'}:
        raise ValueError('plotByRef 仅覆盖所选 chart 的数据集')
    blocks,links = {},[]
    for k in recipe.metrics:
        blocks[k] = dict(kind='metric',weight=1 if book.get('plainData') else 2)
    for key,p in parts.items():
        if p.kind=='image':
            if p.ref not in assets:
                raise ValueError('请使用已登记图片 '+p.ref)
            with Image.open(assets[p.ref]['path']) as im:
                aspect = im.width/im.height
            kind = 'scene' if key=='p1' and recipe.sceneAnchor else 'image'
            blocks[key] = dict(kind=kind,aspect=aspect,weight=p.weight*4)
        elif p.kind in ('chart','table'):
            data = datasets.get(p.ref)
            if not data:
                raise ValueError('请先映射数据 '+p.ref)
            request = 'table' if p.kind=='table' else recipe.plotByRef.get(p.ref)
            if not request and p.chartType=='line':
                request = p.chartType
            spec = encoding(data,request,book)
            blocks[key] = dict(kind=spec['kind'],plot=spec,weight=p.weight*5)
            for k,r in by_id.items():
                if any(str(label) in r['text'] for label in data['categories'] if str(label).strip()):
                    links.append((k,key))
        else:
            raise ValueError('自由组合支持图片、图表、表格与已绑定的原生组件')
    for k in by_id:
        if k not in blocks:
            blocks[k] = dict(kind='cluster' if k in recipe.clusters else 'text',weight=1)
    @lru_cache(None)
    def measure(key,width):
        item = blocks[key]
        if 'plot' in item:
            return item['plot']['minHeight'] if width>=item['plot']['minWidth'] else None
        if 'aspect' in item:
            return max(112,round(min(width/item['aspect']*.44,210))) if width>=150 else None
        if item['kind']=='metric':
            try:
                return 12+spotlight(None,by_id[key],recipe.metrics[key],[0,0,width-24,area[3]],book,fit,None,ink,accent)
            except ValueError:
                return None
        cluster = key in recipe.clusters
        available = width-32-(80 if cluster else 0)
        if available<60:
            return None
        m = fit(by_id[key]['text'],'heading' if key==recipe.emphasis else 'body',available)
        if m['status']!='measured' or m['minWidth']>available-12:
            return None
        return max(56 if cluster else 0,ceil(m['height'])+16)

    gap = book['spacing']['group']
    def solve(span,below,alternate):
        available = list(area)
        remaining = blocks.copy()
        if span is not None:
            if span not in remaining or len(blocks)>9:
                raise ValueError('请指定有效的通栏要点或素材')
            reserved = measure(span,area[2])
            if not reserved or reserved+gap>=area[3]:
                raise ValueError('通栏项目无法适配画布')
            remaining.pop(span)
            available[3] -= reserved+gap
            if not below:
                available[1] += reserved+gap
        plan = search(available,remaining,measure,book['spacing']['gutter'],gap,recipe.tracks,
                      [(a,b) for a,b in links if span not in (a,b)],alternate,recipe.sharedScale,book.get("plainData",False))
        if span:
            plan['span'] = span
            top = area[1]+area[3]-reserved if below else area[1]
            full = {span:[area[0],top,area[2],reserved]}
            plan['boxes'] = plan['boxes']|full if below else full|plan['boxes']
        return plan

    plan = None
    if recipe.alternateLayout and not recipe.tracks and not recipe.spanKey and len(blocks)>2:
        # Try a shared reading axis for a qualification or opening statement.
        plain = [k for k in by_id if blocks[k]['kind']=='text']
        linked = {k for k,_ in links}
        for k in reversed(plain):
            if k in linked:
                continue
            below = by_id[k]['keep'] or k==rows[-1]['id']
            if not below and k!=rows[0]['id']:
                continue
            try:
                plan = solve(k,below,False)
                break
            except ValueError:
                continue
    if plan is None:
        plan = solve(recipe.spanKey,recipe.spanBelow,recipe.alternateLayout)
    if recipe.sharedScale:
        charts = [k for k,b in blocks.items() if b['kind'] in ('line','column')]
        if len({blocks[k]['kind'] for k in charts})!=1:
            raise ValueError('共同刻度要求相同图表类型')
        plan['commonAxis'] = common_axis([datasets[parts[k].ref] for k in charts])
        height = min(plan['boxes'][k][3] for k in charts)
        if any(height<blocks[k]['plot']['minHeight'] for k in charts):
            raise ValueError('图表等高后无法容纳标签，请调整分组')
        for col in plan['tracks']:
            # Return spare height to the next non-chart item in the same track.
            spare = 0
            for k in col:
                box = plan['boxes'][k]
                box[1] -= spare
                if k in charts:
                    spare += box[3]-height
                    box[3] = height
                else:
                    box[3] += spare
                    spare = 0
    # Components sharing a baseline keep the same visual height. Leave spare
    # space outside their fills rather than making one short item dominate.
    bands = {}
    for key,(x,y,w,h) in plan['boxes'].items():
        if blocks[key]['kind']=='cluster':
            bands.setdefault(y,[]).append(key)
    for members in bands.values():
        target = max(measure(k,plan['boxes'][k][2]) for k in members)
        common = min(plan['boxes'][k][3] for k in members)
        if target<=common:
            for k in members:
                plan['boxes'][k][3] = min(common,target+2*gap)
    plan['plots'] = {k:b['plot'] for k,b in blocks.items() if 'plot' in b}
    plan['roles'] = {k:b['kind'] for k,b in blocks.items()}
    plan['links'] = links
    book['composition'] = plan
    for k,box in plan['boxes'].items():
        x,y,w,h = box
        kind = blocks[k]['kind']
        if kind=='metric':
            node = group('metric'+k,box,'关键数字',[k],'support')
            spotlight(node,by_id[k],recipe.metrics[k],[12,6,w-24,h-12],book,fit,draw,ink,accent)
        elif k in by_id:
            node = group('copy'+k,box,'要点与限定',[k],'support')
            local = recipe.model_copy(update=dict(structure='stack',clusters={k:recipe.clusters[k]} if k in recipe.clusters else {}))
            arrange(node,[0,0,w,h],[by_id[k]],local,book,split,draw,fit,ink,accent,rule)
        elif kind=='scene':
            book['scenePlan'] = scene(recipe.model_copy(update=dict(parts=recipe.parts[:2])),assets,box,group,needs)
        elif kind=='image':
            p = parts[k]
            node = group('photo'+k,box,'图片',[],'support')
            aspect = blocks[k]['aspect']
            iw,ih = min(w,round(h*aspect)),min(h,round(w/aspect))
            if min(iw,ih)<1:
                raise ValueError('素材过窄，无法完整放置')
            E.SubElement(node,'image',href='asset:'+p.ref,x=str((w-iw)//2),y=str((h-ih)//2),width=str(iw),height=str(ih))
            needs.append('image '+p.ref)
        else:
            p,spec = parts[k],blocks[k]['plot']
            ident = 'data'+k
            role = 'table' if kind=='table' else 'chart'
            objects.append(NativeObject(id=ident,kind=role,box=dict(x=x,y=y,w=w,h=h),fill=accent,
                dataRef=p.ref,chartType='line' if kind=='line' else 'column',showValues=spec['showValues']))
            flow.append(dict(role=role,newIds=[ident],box=box,priority='support'))
            marker = E.SubElement(canvas,'g',{'data-workbench-object':ident})
            if recipe.sharedScale and role=='chart':
                marker.set('data-workbench-scale','shared')
            needs.append(role+' '+p.ref)


def inspect_composition(view,path):
    plan = view['composition']
    with Image.open(path) as source:
        edges = detail(source.convert('L').resize((1280,720)))
    density = {key:ImageStat.Stat(edges.crop((x,y,x+w,y+h))).sum[0]
               for key,(x,y,w,h) in plan['boxes'].items()}
    total = sum(density.values()) or 1
    plan['detailPct'] = {k:round(100*v/total) for k,v in density.items()}


def review_composition(views):
    for view in views:
        plan = view.get('composition')
        if not plan:
            continue
        notes = view['artDirection']
        peak = max(plan['detailPct'],key=plan['detailPct'].get)
        if plan['roles'][peak] in ('scene','image','cluster'):
            notes.append(peak+' 细节最集中，缩看确认没有压过主张和数据')
        tracks = {k:i for i,t in enumerate(plan['tracks']) for k in t}
        if 'span' in plan:
            tracks[plan['span']] = -1
        if 'commonAxis' in plan:
            notes.append('共同刻度已统一，检查图例与分类换行会否造成实际绘图区高度不同')
        apart = [(a,b) for a,b in plan['links'] if tracks[a]!=tracks[b]]
        if apart:
            notes.append('跨列查数 '+str(apart)+'，检查类别与解释能否对齐，必要时调整 tracks')
        for k,spec in plan['plots'].items():
            width,height = plan['boxes'][k][2:]
            if width<1.12*spec['minWidth'] or height<1.12*spec['minHeight']:
                notes.append(k+' 接近标签空间下限，放大核对图例、分类和单位')
        peer = next((v.get('composition') for v in views if v is not view),None)
        if peer and plan['roles']==peer['roles']:
            plan['areaDelta'] = {k:w*h-peer['boxes'][k][2]*peer['boxes'][k][3]
                                for k,(_,_,w,h) in plan['boxes'].items()}
        if 'span' in plan:
            notes.append('检查通栏 '+plan['span']+' 是否适用于全页，局部限定应靠近对应数据')
        notes.append('按读者任务核对首读、解释距离和分类口径，保留更易判断的一稿')
