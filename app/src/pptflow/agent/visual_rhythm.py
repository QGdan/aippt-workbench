"""Deck reading cues and placement of local evidence. No template matching or image generation."""
from collections import Counter
from PIL import Image
from lxml import etree as E


def continuity(pages,outlines,selections,decisions,*,compare_roles=False):
    """Compare only declared geometry in outline order. Never assume missing boxes are aligned."""
    index = {p['slideId']:p['blueprint'] for p in pages}
    sequence = []
    for outline in outlines:
        sid = outline['slideId']
        bp = index[sid]
        relation = decisions[sid]['relation']
        selection = selections.get(sid) or {}
        exempt = relation=='cover' or selection.get('sourceSlide') or bp.get('pageMode')=='template'
        flow = (bp.get('layoutPlan') or {}).get('flow',[])
        title = next((f['box'] for f in flow if f.get('box') and
                      ('title' in f.get('contentIds',[]) or f.get('role') in ('标题','题名'))),None)
        anchor = tuple(title[:2]) if title and not exempt else None
        signature = tuple(tuple(f['box']) for f in flow if f.get('box'))
        sequence.append((sid,relation,anchor,signature,exempt))
    anchors = Counter(r[2] for r in sequence if r[2])
    common = anchors.most_common(2)
    stable = common and common[0][1]>=2 and (len(common)==1 or common[0][1]>common[1][1])
    result = {}
    prev = None
    precedents = {}
    for sid,task,anchor,boxes,exempt in sequence:
        cue = dict(task=task,inspect=[])
        if exempt:
            cue['scope'] = '独立封面或模板权限优先'
        elif anchor:
            cue['origin'] = list(anchor)
            if stable and common[0][0]!=anchor:
                cue['usualOrigin'] = list(common[0][0])
                cue['inspect'].append('标题起点偏离常用位置，确认是否有意转场或避让主体')
        else:
            cue['scope'] = '缺少题头坐标，实图核对'
        if prev and not exempt:
            prior,old_task,old_anchor,old_boxes,_ = prev
            cue['previous'] = prior
            if old_task==task:
                if anchor and old_anchor and anchor!=old_anchor and not stable:
                    cue['inspect'].append('连续同类页题头移动，核对标题轴')
                cue['inspect'].append('延续同维数据的读序、单位位置和强调色含义')
            elif boxes==old_boxes and len(boxes)>1:
                cue['inspect'].append('任务改变但分区未变，检查主证据和首读是否仍合适')
            elif task=='decision':
                cue['inspect'].append('转入决策，集中呈现请求及限定，弱化前页背景')
        if compare_roles and not exempt:
            tracks = {}
            for item in (index[sid].get('layoutPlan') or {}).get('flow',[]):
                role,box = item.get('role'),item.get('box')
                if box and role in ('chart','table','关键数字','主体与环境','要点与限定'):
                    tracks.setdefault(role,[]).append(box)
            if tracks:
                cue['tracks'] = tracks
                for role,current in tracks.items():
                    key = task,role
                    if key in precedents:
                        source,prior_boxes = precedents[key]
                        if len(current)!=len(prior_boxes) or any(a[0]!=b[0] or a[2]!=b[2] for a,b in zip(current,prior_boxes)):
                            label = {'chart':'图表','table':'表格'}.get(role,role)
                            cue['inspect'].append(f'对照 {source} 的 {label} 数量、起点与宽度，核对换位是否服务新重点')
                    else:
                        precedents[key] = sid,current
        result[sid] = cue
        prev = None if exempt else (sid,task,anchor,boxes,exempt)
    return result


def linked_images(recipe,assets,needs,book):
    links = getattr(recipe,'imageLinks',{})
    if not links:
        return
    groups = {key:len(group) for group in recipe.bands for key in group}
    if recipe.structure!='grid' or not links.keys()<=groups.keys():
        raise ValueError('imageLinks 需要 grid 与包含对应要点的 bands')
    if recipe.plate or recipe.badge or links.keys() & recipe.clusters.keys():
        raise ValueError('局部证据图需要净区，请撤去同项组合、底板或编号')
    if len(set(links.values()))!=len(links) or set(links.values()) & {p.ref for p in recipe.parts if p.kind=='image'}:
        raise ValueError('多项共用的图请用 parts 展示一次')
    book['localImages'] = {}
    book['imagePairs'] = []
    for key,ref in links.items():
        asset = assets.get(ref)
        if not asset or not asset.get('registered'):
            raise ValueError('局部证据只接受已登记的来源图，请核对图片 ID')
        with Image.open(asset['path']) as im:
            ratio = im.width/im.height
        needs.append(f'image {ref} 对应 {key}')
        book['localImages'][key] = (ref,ratio)


def image_width(cell_width,ratio,gap):
    # Scale with the available cell. Keep more space for reading than for the thumbnail.
    return round(min(cell_width*.4,ratio*cell_width*.32))+gap


def place(node,key,book,x,y,w,h,gap):
    ref,ratio = book['localImages'][key]
    reserved = image_width(w,ratio,gap)
    width = min(reserved-gap,(h-16)*ratio)
    height = width/ratio
    if min(width,height)<40:
        raise ValueError('证据图过小，请改用更宽行组或独立大图')
    box = [round(x+reserved-gap-width),round(y+(h-height)/2),round(width),round(height)]
    E.SubElement(node,'image',href='asset:'+ref,**dict(zip(('x','y','width','height'),map(str,box))))
    book['imagePairs'].append(dict(contentId=key,assetId=ref,localBox=box,cell=[x,y,w,h]))
    return reserved
