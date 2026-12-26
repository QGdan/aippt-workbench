"""Editable narrative lines beside the union of positioned picture silhouettes."""
from functools import lru_cache
from math import ceil, floor
from PIL import Image
from .design_space import measure
from .type_scale import advance


def edge_reader(plan, assets):
    x,y,_,_ = plan['region']
    masks = []
    for name,frame in [('environment','backBox'),('middle','middleBox'),('subject','frontBox')]:
        if name not in plan:
            continue
        with Image.open(assets[plan[name]]['path']) as im:
            alpha = im.convert('RGBA').getchannel('A')
        left,top,w,h = plan[frame]
        masks.append((alpha,x+left,y+top,w,h))

    @lru_cache(maxsize=512)
    def edge(start,end,right,after=False):
        # Sample the full source strip, including thin extremities and faint edges.
        for alpha,x,y,w,h in masks:
            first = max(0,floor((start-y)*alpha.height/h))
            last = min(alpha.height,ceil((end-y)*alpha.height/h))
            if first>=last:
                continue
            bounds = alpha.crop((0,first,alpha.width,last)).getbbox()
            if bounds:
                right = (max(right,x+ceil(bounds[2]*w/alpha.width)+18) if after else
                         min(right,x+floor(bounds[0]*w/alpha.width)-18))
        return right
    return edge


def flow(node,area,column,plan,assets,rows,recipe,book,draw,ink,accent):
    x,y,w,h = area
    side = getattr(recipe,'sceneSide',None)
    left,_,span,_ = plan['region']
    edge = edge_reader(plan,assets)
    gutter = book['spacing']['gutter']
    if side=='center':
        cut = recipe.splitAfter
        if len(rows)<2 or (cut and cut>=len(rows)):
            raise ValueError('居中场景需要左右两组完整要点')
        cuts = [cut] if cut else range(1,len(rows))
    else:
        cuts = [0 if side=='left' else len(rows)]

    @lru_cache(maxsize=512)
    def measured(text,role,width):
        return measure(book,text,role,width)

    def layout(group,gap,after):
        cursor,lines,short = 0,[],[]
        for row in group:
            strong = row['id']==recipe.emphasis
            role = 'heading' if strong else 'body'
            pt = book['typePt'][role]
            height = ceil(pt*4/3*book['spacing']['leading'])+8
            for paragraph in row['text'].split('\n'):
                rest = paragraph
                if not rest:
                    cursor += height
                if after and rest:
                    lo = left+span+gutter
                    if recipe.wrapContour:
                        lo = left+span//2+gutter//2
                        # A narrower track may add lines. Recheck the entire paragraph
                        # until its common starting axis clears all occupied strips.
                        while True:
                            fit = measured(rest,role,(x+w-lo-12)/1.12)
                            if fit['status']!='measured':
                                raise ValueError('轮廓排版需要可实测字体')
                            bottom = y+cursor+len(fit['lines'])*height
                            safe = edge(y+cursor-10,bottom+10,lo,True)
                            if safe==lo:
                                break
                            lo = safe
                while rest:
                    if cursor+height>h:
                        return None
                    top = y+cursor
                    hi = x+w
                    if not after:
                        lo = x
                        hi = (edge(top-10,top+height+10,left+span//2-gutter//2 if side else x+w)
                              if recipe.wrapContour else left-gutter)
                    width = hi-lo
                    limit = (width-12)/1.12
                    fit = measured(rest,role,limit)
                    if fit['status']!='measured':
                        raise ValueError('轮廓排版需要可实测字体')
                    text = fit['lines'][0]
                    length = advance(text,pt,book['family'],strong)
                    if not text or length>limit:
                        return None
                    if rest!=paragraph and len(text.strip())<=2:
                        short.append(row['id'])
                    lines.append([row['id'],text,role,cursor,width,height,lo+ceil(length)+6,lo,after])
                    cursor += height
                    rest = rest[len(text):]
            cursor += gap
        return lines,short,max(0,cursor-gap)

    def choices():
        for cut in cuts:
            for gap in range(min(52,h//max(1,len(rows))),7,-4):
                a,b = layout(rows[:cut],gap,False),layout(rows[cut:],gap,True)
                if not a or not b or max(a[2],b[2])>h:
                    continue
                lines,short = a[0]+b[0],a[1]+b[1]
                if not lines:
                    continue
                delta = abs(a[2]-b[2]) if side=='center' else 0
                rank = (len(short),len(lines),delta//40,-gap)
                yield rank,lines,short,gap,cut,[a[2],b[2]]

    best = min(choices(),key=lambda t:t[0],default=None)
    if not best:
        raise ValueError('轮廓旁无法容纳完整正文，请改直排或减小场景占比')
    _,lines,short,gap,cut,depths = best
    records = []
    for key,text,role,top,width,height,end,lo,after in lines:
        draw(node,text,role,[lo-x,top,width,height],accent if role=='heading' else ink)
        records.append(dict(id=key,_copy=text,y=y+top,height=height,rightLimit=lo+width,estimatedEnd=end,
                            leftLimit=lo,after=after))
    return dict(lines=records,columnRight=x+column,columnLeft=left+span+gutter,gap=gap,shortEnds=short,
                borrowedLines=sum(line[7]+6<left+span+gutter if line[8] else line[6]>x+column for line in lines),
                splitAfter=cut,depths=depths,unusedBelow=h-max(depths))


def slide_scale(deck):
    from zipfile import ZipFile
    from lxml import etree as E
    with ZipFile(deck) as package:
        size = E.fromstring(package.read('ppt/presentation.xml')).find('{*}sldSz')
    return tuple(pixels*12700/int(size.get(key)) for pixels,key in [(1280,'cx'),(720,'cy')])


def check_render(plan, scene, assets, scale, report):
    """Compare actual PowerPoint glyph bounds with source alpha in slide coordinates."""
    sx,sy = scale
    edge = edge_reader(scene,assets)
    rows = [r for r in report['textBounds'] if r.get('coordinateSpace')=='slide']
    count = 0
    for line in plan['lines']:
        content = line.pop('_copy').strip()
        candidates = [r for r in rows if r['text'].strip()==content]
        if not candidates:
            raise ValueError('未定位轮廓排版正文 '+line['id'])
        row = min(candidates,key=lambda r:abs(r['bound'][1]*sy-line['y']))
        rows.remove(row)
        x,y,w,h = row['bound']
        right = (x+w)*sx
        limit = edge(y*sy,(y+h)*sy,1280)
        clearance = limit-right
        if line['after']:
            clearance = x*sx-edge(y*sy,(y+h)*sy,0,True)
        if clearance<0 or row.get('lineCount',1)>1:
            raise ValueError('实际文字侵入轮廓净空或新增换行，请调整场景或改直排 '+line['id'])
        line.update(renderedEnd=round(right,1),renderedStart=round(x*sx,1),clearanceRemaining=round(clearance,1))
        count += x*sx<plan['columnLeft'] if line['after'] else right>plan['columnRight']
    plan['renderedBorrowedLines'] = count


def critique(views):
    for view in views:
        plan = view.get('contourPlan')
        if not plan:
            continue
        review = view['sceneReview']
        if not view['recipe']['wrapContour']:
            review['moves'].append(['wrap','按实际透明边界重新分配空间'])
            continue
        review['moves'].append(['straighten','同素材恢复直排，核对句尾与主体间距'])
        notes = view['artDirection']
        if not plan['renderedBorrowedLines']:
            notes.append('文字没有用到扩展空间，优先保留整齐的直排')
        if plan['shortEnds']:
            notes.append('检查短尾行 '+','.join(plan['shortEnds'])+'，优先调整图宽或恢复直排')
        if plan['unusedBelow']>2*plan['lines'][0]['height']:
            notes.append('正文下方余量较大，检查首读重心及留白是否连接底景')
        notes.append('沿行尾核对轮廓和阴影，若眼睛被迫来回跳转则保留直排')
