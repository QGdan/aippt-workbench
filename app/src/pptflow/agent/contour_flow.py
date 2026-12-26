"""Editable narrative lines beside the union of positioned picture silhouettes."""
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

    def edge(start,end,right):
        # Sample the full source strip, including thin extremities and faint edges.
        for alpha,x,y,w,h in masks:
            first = max(0,floor((start-y)*alpha.height/h))
            last = min(alpha.height,ceil((end-y)*alpha.height/h))
            if first>=last:
                continue
            bounds = alpha.crop((0,first,alpha.width,last)).getbbox()
            if bounds:
                right = min(right,x+floor(bounds[0]*w/alpha.width)-18)
        return right
    return edge


def flow(node,area,column,plan,assets,rows,recipe,book,draw,ink,accent):
    x,y,w,h = area
    edge = edge_reader(plan,assets)
    def layout(gap):
        cursor,lines,short = 0,[],[]
        for row in rows:
            strong = row['id']==recipe.emphasis
            role = 'heading' if strong else 'body'
            pt = book['typePt'][role]
            height = ceil(pt*4/3*book['spacing']['leading'])+8
            for paragraph in row['text'].split('\n'):
                rest = paragraph
                if not rest:
                    cursor += height
                while rest:
                    if cursor+height>h:
                        return None
                    top = y+cursor
                    width = edge(top-10,top+height+10,x+w)-x
                    limit = (width-12)/1.12
                    fit = measure(book,rest,role,limit)
                    if fit['status']!='measured':
                        raise ValueError('轮廓排版需要可实测字体')
                    text = fit['lines'][0]
                    length = advance(text,pt,book['family'],strong)
                    if not text or length>limit:
                        return None
                    if rest!=paragraph and len(text.strip())<=2:
                        short.append(row['id'])
                    lines.append((row['id'],text,role,cursor,width,height,ceil(length)+6))
                    cursor += height
                    rest = rest[len(text):]
            cursor += gap
        return lines,short,cursor-gap,gap

    # Favor coherent endings before extra breathing room. Never shrink the type.
    options = [item for gap in range(min(52,h//max(1,len(rows))),7,-4)
               if (item:=layout(gap)) and item[2]<=h and item[0]]
    if not options:
        raise ValueError('轮廓旁无法容纳完整正文，请改直排或减小场景占比')
    lines,short,used,gap = min(options,key=lambda t:(len(t[1]),len(t[0]),-t[3]))
    records = []
    for key,text,role,top,width,height,end in lines:
        draw(node,text,role,[0,top,width,height],accent if role=='heading' else ink)
        records.append(dict(id=key,_copy=text,y=y+top,height=height,rightLimit=x+width,estimatedEnd=x+end))
    return dict(lines=records,columnRight=x+column,gap=gap,shortEnds=short,
                borrowedLines=sum(line[-1]>column for line in lines),unusedBelow=h-used)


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
        if right>limit or row.get('lineCount',1)>1:
            raise ValueError('实际文字侵入轮廓净空或新增换行，请调整场景或改直排 '+line['id'])
        line.update(renderedEnd=round(right,1),clearanceRemaining=round(limit-right,1))
        count += right>plan['columnRight']
    plan['renderedBorrowedLines'] = count


def critique(views):
    for view in views:
        plan = view.get('contourPlan')
        if not plan:
            continue
        review = view['sceneReview']
        review['moves'].append(['straighten','同素材恢复直排，核对句尾与主体间距'])
        notes = view['artDirection']
        if not plan['renderedBorrowedLines']:
            notes.append('文字没有用到扩展空间，优先保留整齐的直排')
        if plan['shortEnds']:
            notes.append('检查短尾行 '+','.join(plan['shortEnds'])+'，优先调整图宽或恢复直排')
        if plan['unusedBelow']>2*plan['lines'][0]['height']:
            notes.append('正文下方余量较大，检查首读重心及留白是否连接底景')
        notes.append('沿行尾核对轮廓和阴影，若眼睛被迫来回跳转则保留直排')
