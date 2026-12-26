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


def collect(pack, library, expected=None):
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
                for shape in group.findall('p:sp',NS):
                    item = surface(shape)
                    if not item:
                        continue
                    key = ('badge' if item['kind']=='ellipse' else 'plate')+'-'+sha256(repr(item).encode()).hexdigest()[:10]
                    library.setdefault(key,dict(**item,source=digest,slide=number,
                        shape=shape.find('p:nvSpPr/p:cNvPr',NS).get('id')))


def enrich(metadata):
    from .components import snapshot, FAMILY, CATALOG, SOURCE
    book = metadata['designKnowledge']
    book['styles'] = read_json(APP/'agent-skills/ppt-art-director-v37/styles.json')
    library = book['surfaces'] = {}
    for pack in metadata.get('templatePackages',[]):
        collect(pack,library)
    try:
        packs = snapshot(FAMILY,selected_numbers={c['page'] for c in CATALOG.values()})
    except (FileNotFoundError,ValueError):
        return
    for pack in packs:
        collect(pack,library,SOURCE)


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
    if theme is None:
        raise ValueError('请选 designGuide.styles 中的风格')
    palette = dict(palette)
    if not protected:
        palette.update(theme.get('palette',{}))
        for role in ('body','accent'):
            palette[role] = readable(palette[role],[palette['background']])
    return dict(book,spacing=dict(book['spacing'],**theme['spacing']),
                typePt=dict(book['typePt'],**theme['typePt'])),palette,theme['rule']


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


def arrange(node, base, rows, recipe, book, split, draw, fit, ink, accent, rule):
    mode = recipe.structure
    gap = book['spacing']['group']
    focus = recipe.emphasis
    if len(rows)<2 or (mode=='orbit' and (not focus or len(rows)<3)):
        raise ValueError('需要多项内容，中心分支需指定中心 emphasis 和至少两项分支')
    library = book['surfaces']
    for role in ('plate','badge'):
        key = getattr(recipe,role)
        if key and (key not in library or not key.startswith(role+'-')):
            raise ValueError('请选择当前页面可用的 '+role)
    def line(x,y,u,v):
        E.SubElement(node,'line',{'x1':str(x),'y1':str(y),'x2':str(u),'y2':str(v),
                                   'stroke':accent,'stroke-width':str(rule)})
    def role(row):
        return 'heading' if row['id']==focus else 'body'
    def stack(box,items):
        width = box[2]-32-(72 if recipe.badge else 0)
        heights = [math.ceil(fit(r['text'],role(r),width)['height'])+16 for r in items]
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
    if mode=='grid':
        # Share a baseline within each row and reserve height for its longest phrase.
        bands = [rows[i:i+2] for i in range(0,len(rows),2)]
        widths = [list(split(base,[1]*len(band),True,gap)) for band in bands]
        heights = []
        for band,cells in zip(bands,widths):
            heights.append(max(math.ceil(fit(r['text'],role(r),cell[2]-32-(72 if recipe.badge else 0))['height'])+16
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
            center,side = split(base,[36,64],True,gap)
            slots = list(stack(side,rest))
        slots.insert(0,(lead,center))
    else:
        slots = list(stack(base,rows))
    for row,box in slots:
        x,y,bw,bh = box
        color = accent if row['id']==focus else ink
        if recipe.plate:
            color = paint(node,library[recipe.plate],'plate'+row['id'],box,color)
        elif row['id']==focus:
            E.SubElement(node,'rect',x=str(x),y=str(y),width=str(bw),height=str(bh),fill=accent)
            color = readable('#FFFFFF',[accent])
        if recipe.badge:
            badge = [x+8,y+(bh-64)//2,64,64]
            if bh<70:
                raise ValueError('编号高度不足')
            fg = paint(node,library[recipe.badge],'badge'+row['id'],badge,ink)
            draw(node,f'{rows.index(row)+1:02}','body',[badge[0]+8,badge[1],52,64],fg)
            node[-1].set('text-anchor','middle')
            node[-1].set('x',str(badge[0]+32))
            x,bw = x+72,bw-72
        draw(node,row['text'],role(row),[x+16,y+4,bw-32,bh-8],color)
