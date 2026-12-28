"""Adapt self-contained native surfaces to measured, content-driven layouts."""
import base64
import io
import math
import re
import zipfile
from hashlib import sha256
from lxml import etree as E
from ..runtime import APP, read_json
from .native_template import NS
from .cover_preview import luminance


def surface(shape):
    props = shape.find('p:spPr', NS)
    if props is None:
        return
    geom = props.find('a:prstGeom', NS)
    kind = geom.get('prst') if geom is not None else None
    text = ''.join(shape.xpath('.//a:t/text()', namespaces=NS)).strip()
    if kind not in ('ellipse','rect','roundRect') or (text and not (kind=='ellipse' and text.isdecimal())):
        return
    angle, stops = 0, []
    solid = props.find('a:solidFill/a:srgbClr', NS)
    linear = props.find('a:gradFill/a:lin', NS)
    if solid is not None and not len(solid):
        stops.append((0,solid.get('val','')))
    elif linear is not None:
        angle = int(linear.get('ang','0')) / 60000
        for stop in props.findall('a:gradFill/a:gsLst/a:gs', NS):
            color = stop.find('a:srgbClr', NS)
            if color is None or len(color):
                return
            stops.append((int(stop.get('pos'))/100000,color.get('val','')))
    if not stops or any(not re.fullmatch('[0-9A-Fa-f]{6}',v) for _,v in stops):
        return
    adj = geom.find('a:avLst/a:gd', NS)
    radius = .1667
    if adj is not None and re.fullmatch(r'val [0-9]+',adj.get('fmla','')):
        radius = min(.5,int(adj.get('fmla').split()[1])/100000)
    return dict(kind=kind,angle=angle,radius=radius,stops=[[pos,'#'+v] for pos,v in stops])


def collect(pack, library, expected=None, clusters=None, guided=False):
    if not pack.get('nativePptxData') or not pack.get('adaptation'):
        return
    raw = base64.b64decode(pack['nativePptxData'])
    digest = sha256(raw).hexdigest()
    if expected and expected!=digest:
        return
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        for page in pack['adaptation'].get('pages',[]):
            number = page['sourceSlide']
            pairs = page.get('pairs') or []
            if not pairs:
                continue
            root = E.fromstring(z.read(f'ppt/slides/slide{number}.xml'), E.XMLParser(resolve_entities=False))
            for group in root.xpath('.//p:grpSp',namespaces=NS):
                ids = set(group.xpath('.//p:cNvPr/@id',namespaces=NS))
                if not any(pair and set(map(str,pair))<=ids for pair in pairs):
                    continue
                if clusters is not None:
                    from .native_clusters import extract, flatten
                    candidate = flatten(group) if guided else group
                    if candidate is not None:
                        extract(candidate,digest,number,clusters)
                for shape in group.findall('p:sp',NS):
                    item = surface(shape)
                    if not item:
                        continue
                    key = ('badge' if item['kind']=='ellipse' else 'plate')+'-'+sha256(repr(item).encode()).hexdigest()[:10]
                    library.setdefault(key,dict(**item,source=digest,slide=number,
                        shape=shape.find('p:nvSpPr/p:cNvPr',NS).get('id')))


def enrich(metadata, *, art=False, guided=False, bands=False, rhythm=False, fusion=False, freeform=False, contour=False, direction=False, joint=False, modular=False, focus_review=False, plain_data=False, editorial=False):
    from .components import snapshot, FAMILY, CATALOG, SOURCE
    book = metadata['designKnowledge']
    version = 51 if book.get('separateDuties') else 50 if editorial else 49 if plain_data else 48 if focus_review else 47 if modular else 46 if joint else 45 if direction else 44 if contour else 43 if freeform else 42 if fusion else 41 if rhythm else 40 if bands else 39 if guided else 38 if art else 37
    book['styles'] = read_json(APP/f'agent-skills/ppt-art-director-v{version}/styles.json')
    clusters = None
    if art:
        book['languages'] = read_json(APP/f'agent-skills/ppt-art-director-v{version}/languages.json')
        clusters = book['clusters'] = {}
    if guided:
        root = APP/f'agent-skills/ppt-art-director-v{version}'
        book['motifs'] = read_json(root/'motifs.json')
    library = book['surfaces'] = {}
    for pack in metadata.get('templatePackages',[]):
        collect(pack,library,clusters=clusters,guided=guided)
    try:
        packs = snapshot(FAMILY,selected_numbers={c['page'] for c in CATALOG.values()})
    except (FileNotFoundError,ValueError):
        packs = []
    for pack in packs:
        collect(pack,library,SOURCE,clusters,guided=guided)
    if guided:
        from .art_direction import describe
        describe(book)


def readable(preferred, colors):
    def light(value):
        return luminance(bytes.fromhex(value.lstrip('#')))+.05
    def score(value):
        return min(max(light(value),light(bg))/min(light(value),light(bg)) for bg in colors)
    chosen = preferred if score(preferred)>=4.5 else max(['#FFFFFF','#000000'],key=score)
    if score(chosen)<4.5:
        raise ValueError('部件明暗跨度过大，请换底板')
    return chosen


def style_for(book, recipe, palette, protected):
    theme = book['styles'].get(recipe.style)
    if getattr(recipe,'language',None) is not None:
        example = book['languages'].get(recipe.language)
        if not example or recipe.style!='inherit':
            raise ValueError('请选择一个 language 案例，并省略 style')
        base = book['styles'][example['base']]
        theme = dict(base,spacing=dict(base['spacing'],margin=example['margin'],group=example['group']),
                     typePt=dict(base['typePt'],title=example['title']),
                     palette=dict(base['palette'],**example['palette']))
        book = dict(book,language=example)
    if theme is None:
        raise ValueError('请选 designGuide.styles 中的风格')
    palette = dict(palette)
    if not protected:
        palette.update(theme.get('palette',{}))
        for role in ('body','accent'):
            palette[role] = readable(palette[role],[palette['background']])
    styled = dict(book,spacing=dict(book['spacing'],**theme['spacing']),
                  typePt=dict(book['typePt'],**theme['typePt']))
    if book.get('plainData'):
        styled['typePt']['number'] = styled['typePt']['body']
    elif getattr(recipe,'focusPhrase',None) or getattr(recipe,'metrics',{}):
        styled['typePt']['number'] = max(40,styled['typePt']['number'])
    return styled,palette,theme['rule']


def headline(node, box, book, accent, rule):
    _,_,w,h = box
    mark = book['language']['mark']
    if mark=='rule':
        E.SubElement(node,'rect',x='6',y=str(h-rule),width=str(w-12),height=str(rule),fill=accent)
        return [0,0,w,h-2*rule]
    size = 24 if mark=='seal' else 8
    height = 24 if mark=='seal' else min(44,h//2)
    for x in ([6,18] if mark=='pair' else [6]):
        E.SubElement(node,'rect',x=str(x),y=str((h-height)//2),width=str(size),height=str(height),fill=accent)
    return [38,0,w-38,h]


def paint(node, item, key, box, color):
    x,y,w,h = box
    stops = item['stops']
    fill = stops[0][1]
    if len(stops)>1:
        angle = math.radians(item['angle'])
        dx,dy = math.cos(angle),math.sin(angle)
        gradient = E.SubElement(E.SubElement(node,'defs'),'linearGradient',id=key,
            x1=f'{(1-dx)/2:.5f}',x2=f'{(1+dx)/2:.5f}',y1=f'{(1-dy)/2:.5f}',y2=f'{(1+dy)/2:.5f}')
        for position,value in stops:
            E.SubElement(gradient,'stop',{'offset':str(position),'stop-color':value})
        fill = f'url(#{key})'
    if item['kind']=='ellipse':
        E.SubElement(node,'circle',cx=str(x+w/2),cy=str(y+h/2),r=str(min(w,h)/2),fill=fill)
    else:
        radius = round(min(w,h)*item['radius']) if item['kind']=='roundRect' else 0
        E.SubElement(node,'rect',x=str(x),y=str(y),width=str(w),height=str(h),rx=str(radius),fill=fill)
    return readable(color,[v for _,v in stops])


def band_layout(base, rows, recipe, split, fit, reserve, role, gap, images=None):
    """Share column boundaries across peer rows. Never infer semantic pairs from text length."""
    from functools import lru_cache
    from itertools import combinations
    cached_fit = lru_cache(maxsize=None)(fit)
    by_id = {r['id']:r for r in rows}
    bands = [[by_id[key] for key in group] for group in recipe.bands]
    available = base[3]-gap*(len(bands)-1)
    records = {}
    for count in sorted(set(map(len,bands))):
        peers = [(i,group) for i,group in enumerate(bands) if len(group)==count]
        best = None
        # Include exact equal widths. Probe the remaining tracks at 5% intervals.
        weights = [[1]*count]
        if not recipe.equalColumns and count>1:
            for cuts in combinations(range(4,17),count-1):
                marks = (0,*cuts,20)
                widths = [b-a for a,b in zip(marks,marks[1:])]
                if min(widths)>=4:
                    weights.append(widths)
        for widths in weights:
            cells = list(split(base,widths,True,gap))
            blocks = {}
            for i,group in peers:
                metrics = []
                photo_min = 0
                for row,cell in zip(group,cells):
                    w = cell[2]-32-reserve(row)
                    if images and row['id'] in images:
                        from .visual_rhythm import image_width
                        ratio = images[row['id']][1]
                        rail = image_width(cell[2],ratio,gap)
                        if rail-gap<max(40,40*ratio):
                            break
                        photo_min = max(photo_min,math.ceil(max(40,40/ratio))+16)
                        w -= rail
                    if w<=12:
                        break
                    m = cached_fit(row['text'],role(row),w)
                    if m['status']!='measured' or m['minWidth']>w-12:
                        break
                    metrics.append(m)
                if len(metrics)!=count:
                    break
                lines = [len(m['lines']) for m in metrics]
                tallest = max(m['height'] for m in metrics)
                height = max(photo_min,math.ceil(tallest)+16,70 if recipe.badge else 56 if any(reserve(r) for r in group) else 0)
                blocks[i] = dict(height=height,lines=lines,widths=[c[2] for c in cells],
                                 ids=[r['id'] for r in group],metrics=metrics)
            if len(blocks)!=len(peers):
                continue
            cost = (sum(b['height'] for b in blocks.values()),
                    sum(sum(b['lines']) for b in blocks.values()),
                    max(c[2] for c in cells)-min(c[2] for c in cells))
            if best is None or cost<best[0]:
                best = cost,blocks
        if best is None:
            raise ValueError('并列项无法容纳完整词组，请减少同排项或撤去图案')
        records.update(best[1])
    extra = available-sum(b['height'] for b in records.values())
    if extra<0:
        raise ValueError(f'行组还需 {-extra} 像素高度，请调整分组或让出图像空间')
    y = base[1]
    plan,slots,offsets = [],[],{}
    for i,group in enumerate(bands):
        b = records[i]
        metrics = b.pop('metrics')
        height = b['height']+extra//len(bands)+int(i<extra%len(bands))
        plan.append(dict(b,y=y,allocated=height))
        x = base[0]
        # Move only text, leaving the full backdrop and icon frame intact.
        top = (height-max(m['height'] for m in metrics))/2
        for row,w,m in zip(group,b['widths'],metrics):
            slots.append((row,[x,y,w,height]))
            offsets[row['id']] = top-(height-m['height'])/2
            x += w+gap
        y += height+gap
    return slots,offsets,plan


def arrange(node, base, rows, recipe, book, split, draw, fit, ink, accent, rule):
    mode = recipe.structure
    gap = book['spacing']['group']
    focus = recipe.emphasis
    if (len(rows)<2 and not getattr(recipe,'modular',False)) or (mode=='orbit' and (not focus or len(rows)<3)):
        raise ValueError('需要多项内容，中心分支需指定中心 emphasis 和至少两项分支')
    library = book['surfaces']
    for role in ('plate','badge'):
        key = getattr(recipe,role)
        if key and (key not in library or not key.startswith(role+'-')):
            raise ValueError('请选择当前页面可用的 '+role)
    cluster = getattr(recipe,'clusters',{})
    if cluster and (recipe.badge or recipe.plate or not set(cluster)<={r['id'] for r in rows}
                    or not set(cluster.values())<=book['clusters'].keys()):
        raise ValueError('组合图形仅绑定现有 bN 和冻结图层，不能叠加底板或编号')
    def reserve(row):
        return 80 if row['id'] in cluster else 72 if recipe.badge else 0
    def line(x,y,u,v):
        E.SubElement(node,'line',{'x1':str(x),'y1':str(y),'x2':str(u),'y2':str(v),
                                   'stroke':accent,'stroke-width':str(rule)})
    def role(row):
        return 'heading' if row['id']==focus else 'body'
    def stack(box,items):
        width = box[2]-32
        heights = [math.ceil(fit(r['text'],role(r),width-reserve(r))['height'])+16 for r in items]
        if getattr(recipe,'evidenceRef',None):
            heights = [max(h,56) if r['id'] in cluster else h for r,h in zip(items,heights)]
        if recipe.badge:
            heights = [max(h,70) for h in heights]
        extra = box[3]-sum(heights)-gap*(len(items)-1)
        if extra<0:
            raise ValueError('分支正文空间不足，请移动重点、减少装饰或换构图')
        y = box[1]
        for i,(row,h) in enumerate(zip(items,heights)):
            height = h+extra//len(items)+(i<extra%len(items))
            yield row,[box[0],y,box[2],height]
            y += height+gap

    _,_,w,h = base
    offsets = {}
    if getattr(recipe,'bands',None):
        slots,offsets,book['bandPlan'] = band_layout(base,rows,recipe,split,fit,reserve,role,gap,book.get('localImages'))
    elif mode=='grid':
        # Share a baseline within each row and reserve height for its longest phrase.
        bands = [rows[i:i+2] for i in range(0,len(rows),2)]
        widths = [list(split(base,[1]*len(band),True,gap)) for band in bands]
        heights = []
        for band,cells in zip(bands,widths):
            heights.append(max(math.ceil(fit(r['text'],role(r),cell[2]-32-reserve(r))['height'])+16
                               for r,cell in zip(band,cells)))
        if recipe.badge:
            heights = [max(70,n) for n in heights]
        slots = []
        for band,region in zip(bands,split(base,heights,False,gap)):
            slots.extend(zip(band,split(region,[1]*len(band),True,gap)))
    elif mode=='timeline':
        slots = list(stack([32,0,w-32,h],rows))
        centers = [y+bh//2 for _,(_,y,_,bh) in slots]
        line(10,centers[0],10,centers[-1])
        for cy in centers:
            E.SubElement(node,'circle',cx='10',cy=str(cy),r='8',fill=accent)
    elif mode in ('orbit','asymmetric'):
        lead = next(r for r in rows if r['id']==focus)
        focus = lead['id']
        rest = [r for r in rows if r!=lead]
        if mode=='orbit':
            left,center,right = split(base,[35,30,35],True,gap)
            center[1],center[3] = h//6,h-2*(h//6)
            slots = list(stack(left,rest[::2]))+list(stack(right,rest[1::2]))
            for _,(x,y,bw,bh) in slots:
                edge = center[0] if not x else center[0]+center[2]
                line(edge,h//2,x or bw,y+bh//2)
        else:
            if 'motifs' in book:
                # Prefer the lower worst-case vertical demand, preserving grouping and type.
                from .art_direction import spotlight
                options = []
                for ratio in range(30,51):
                    center,side = split(base,[ratio,100-ratio],True,gap)
                    try:
                        if recipe.focusPhrase:
                            lead_h = spotlight(None,lead,recipe.focusPhrase,[0,0,center[2]-24,h],
                                               book,fit,None,ink,accent)+8
                        else:
                            lead_h = fit(lead['text'],'heading',center[2]-32-reserve(lead))['height']+16
                        slots = list(stack(side,rest))
                    except ValueError:
                        continue
                    if lead_h>h:
                        continue
                    rest_h = sum(max(70 if recipe.badge else 0,
                        math.ceil(fit(r['text'],role(r),side[2]-32-reserve(r))['height'])+16)
                        for r in rest)+gap*(len(rest)-1)
                    priority = abs(ratio-recipe.focusWidth) if recipe.focusWidth else 0
                    options.append(((priority,max(lead_h,rest_h),lead_h+rest_h,-ratio),center,slots))
                if not options:
                    raise ValueError('重点和分支不能同时容纳，请换结构或缩短强调范围')
                _,center,slots = min(options,key=lambda option:option[0])
            else:
                center,side = split(base,[36,64],True,gap)
                slots = list(stack(side,rest))
        slots.insert(0,(lead,center))
    else:
        slots = list(stack(base,rows))
    for row,box in slots:
        x,y,bw,bh = box
        if row['id']==focus and getattr(recipe,'focusPhrase',None):
            from .art_direction import spotlight
            if recipe.badge or recipe.plate or focus in cluster:
                raise ValueError('请为重点短语保留独立净区')
            spotlight(node,row,recipe.focusPhrase,[x+8,y+4,bw-24,bh-8],book,fit,draw,ink,accent)
            continue
        color = accent if row['id']==focus else ink
        if row['id'] in cluster:
            key = cluster[row['id']]
            item = book['clusters'][key]
            suffix = ''
            if recipe.harmonize:
                if not recipe.language:
                    raise ValueError('图层调色需要 language 案例')
                from .native_clusters import harmonize
                item = harmonize(item,book['language']['palette'])
                suffix = '_'+recipe.language
            if bw<130 or bh<56:
                raise ValueError('组合图形需要更大空间')
            E.SubElement(node,'rect',id=f"nativeCluster_{key}_{row['id']}{suffix}",x=str(x),y=str(y),
                         width=str(bw),height=str(bh),fill=item['stops'][0][1])
            color = readable(color,[v for _,v in item['stops']])
            x,bw = x+80,bw-80
        elif recipe.plate:
            color = paint(node,library[recipe.plate],'plate'+row['id'],box,color)
        elif row['id']==focus:
            E.SubElement(node,'rect',x=str(x),y=str(y),width=str(bw),height=str(bh),fill=accent)
            color = readable('#FFFFFF',[accent])
        if row['id'] in book.get('localImages',{}):
            from .visual_rhythm import place
            inset = place(node,row['id'],book,x,y,bw,bh,gap)
            x,bw = x+inset,bw-inset
        if recipe.badge:
            badge = [x+8,y+(bh-64)//2,64,64]
            if bh<70:
                raise ValueError('编号高度不足')
            fg = paint(node,library[recipe.badge],'badge'+row['id'],badge,ink)
            draw(node,f'{rows.index(row)+1:02}','body',[badge[0]+8,badge[1],52,64],fg)
            node[-1].set('text-anchor','middle')
            node[-1].set('x',str(badge[0]+32))
            x,bw = x+72,bw-72
        draw(node,row['text'],role(row),[x+16,y+4+offsets.get(row['id'],0),bw-32,bh-8],color)
