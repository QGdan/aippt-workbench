"""Read rendered silhouette contrast and compare whole-page evidence across proofs."""
from PIL import Image, ImageStat, ImageChops


def shadow_style(asset, footprint):
    # Tint a restrained shadow with the local ground, without recoloring the source.
    with Image.open(asset['path']) as im:
        rgb = im.convert('RGB')
        x,y = [min(size-1,max(0,round(size*v))) for size,v in zip(rgb.size,footprint)]
        r = max(2,min(rgb.size)//18)
        patch = rgb.crop((max(0,x-r),max(0,y-r),min(rgb.width,x+r),min(rgb.height,y+r)))
        return ''.join(f'{round(12+.18*c):02X}' for c in ImageStat.Stat(patch).median)


def place_middle(alpha, box, mask, fx, fy, starts):
    """Prefer the landing with more visible middle-layer detail."""
    _,my,mw,mh = box
    opacity = alpha.resize((mw,mh))
    def visible(mx):
        covered = mask.crop((mx-fx,my-fy,mx-fx+mw,my-fy+mh))
        return ImageStat.Stat(ImageChops.subtract(opacity,covered)).sum[0]
    return max(starts,key=visible)


def contact_shadow(node,mask,fx,fy,ground,tint,light):
    """Place an editable penumbra under the supported portion of a cutout."""
    from lxml import etree as E
    x,y,w,h = ground
    bounds = mask.getbbox()
    if not bounds:
        return None
    l,t,r,b = bounds
    strip = mask.crop((0,max(t,b-max(2,(b-t)//14)),mask.width,b)).getbbox()
    if not strip:
        return None
    foot = fx+(strip[0]+strip[2])/2
    depth = min(8,(b-t)*.024,fy+b-y,y+h-fy-b)
    radius = min((r-l)*.48,(strip[2]-strip[0])*.65)
    cx = foot+radius*{'left':.12,'right':-.12}.get(light,0)
    radius = min(radius,cx-x,x+w-cx)
    if radius<3 or depth<1:
        return None
    for scale,alpha in [(1,.09),(.72,.14),(.43,.19)]:
        E.SubElement(node,'ellipse',cx=str(round(cx,1)),cy=str(fy+b),rx=str(round(radius*scale,1)),
                     ry=str(round(depth*scale,1)),fill='#'+tint,**{'fill-opacity':str(alpha)})
    return [round(cx,1),fy+b,round(radius,1),round(depth,1)]


def observe(view,path,assets):
    plan = view['scenePlan']
    x,y,_,_ = plan['region']
    fx,fy,w,h = plan['frontBox']
    with Image.open(assets[plan['subject']]['path']) as im:
        mask = im.convert('RGBA').getchannel('A').resize((w,h)).point(lambda a:255 if a>=128 else 0)
    with Image.open(path) as im:
        gray = im.convert('L').resize((1280,720))
    joint = view.get('jointPlan')
    if joint:
        from .scene_layers import detail
        edges = detail(gray)
        mass = {}
        for role,(u,v,width,height) in joint['boxes'].items():
            mass[role] = ImageStat.Stat(edges.crop((u,v,u+width,v+height))).sum[0]
        total = sum(mass.values()) or 1
        joint['detailPct'] = {role:round(100*m/total) for role,m in mass.items()}
    samples = []
    for j in range(0,h,max(1,h//60)):
        bounds = mask.crop((0,j,w,j+1)).getbbox()
        if not bounds or bounds[2]-bounds[0]<10:
            continue
        for side in [bounds[0],bounds[2]]:
            u,v = x+fx+side,y+fy+j
            if 4<=u<1276 and 0<=v<720:
                samples.append(abs(gray.getpixel((u-4,v))-gray.getpixel((u+4,v))))
    plan['edgeSamples'] = len(samples)
    if samples:
        plan['medianEdgeDelta'] = sorted(samples)[len(samples)//2]


def compare(views):
    for view in views:
        plan = view.get('scenePlan')
        if not plan:
            continue
        advice = view['artDirection']
        if 'contactFootprint' in plan and not plan['contactFootprint']:
            advice.append('脚点缺少地面净空，未添加接触影，请检查落点或保留无影稿')
        joint = view.get('jointPlan')
        if joint:
            detail = joint['detailPct']
            if detail['scene']>detail['chart']+detail['metric']:
                advice.append('场景细节多于图表和数字之和，缩看检查读者能否先看到结论，必要时减弱中景')
            advice.append('先找关键数字与限定，再核对图表单位和分类标签，确认场景没有被当作数据证据')
        flow = view.get('contourPlan',{})
        depths = flow.get('depths',[])
        if depths and min(depths)>0 and abs(depths[0]-depths[1])>2*flow['lines'][0]['height']:
            advice.append('双列下沿相差超过两行，核对是否有明确主次，可按语义调整 splitAfter')
        if plan.get('medianEdgeDelta',255)<24:
            advice.append('主体边缘与周边明度接近，放大检查轮廓，尝试移动落点或撤去中景')
        starts = [r['renderedStart'] for r in flow.get('lines',[]) if r['after']]
        if starts and max(starts)-min(starts)>flow['lines'][0]['height']:
            advice.append('右侧段首偏移超过一行高度，和直排对照检查扫读是否被打断')
        other = next((v for v in views if v is not view),None)
        if not other:
            continue
        comparison = dict(sameMaterials=view['assets']==other['assets'])
        current,previous = view['visualEvidence'],other['visualEvidence']
        comparison['quietDelta'] = current['quiet']-previous['quiet']
        comparison['centerDelta'] = [a-b for a,b in zip(current['center'],previous['center'])]
        if 'medianEdgeDelta' in plan and 'medianEdgeDelta' in other.get('scenePlan',{}):
            comparison['edgeDelta'] = plan['medianEdgeDelta']-other['scenePlan']['medianEdgeDelta']
            if comparison['edgeDelta']<0 and comparison['quietDelta']<0:
                advice.append('比对照稿留白更少且主体边缘变弱，先看中景是否干扰识别，再决定是否保留')
        if comparison['quietDelta']>0 and view.get('overflow'):
            advice.append('留白增加但文字溢出，优先把空间还给正文')
        for key,mass in view['balance']['leftTopPct'].items():
            previous = other['balance']['leftTopPct'][key]
            if mass and previous:
                comparison[key] = [a-b for a,b in zip(mass,previous)]
        if flow and other.get('contourPlan'):
            peer = other['contourPlan']
            comparison.update(lineDelta=len(flow['lines'])-len(peer['lines']),
                              shortEndDelta=len(flow['shortEnds'])-len(peer['shortEnds']))
            if comparison['shortEndDelta']>0:
                advice.append('比对照稿增加短尾，除非改善主张识别，否则优先另一稿')
        peer = other.get('jointPlan')
        if joint and peer and joint['dataset']==peer['dataset']:
            boxes = joint['boxes']
            comparison['areaDelta'] = {role:w*h-peer['boxes'][role][2]*peer['boxes'][role][3]
                                       for role,(_,_,w,h) in boxes.items()}
            if comparison['areaDelta']['chart']<0:
                advice.append('图表获得的面积更小，确认读者仍可对照每个标签，若图像只作陪衬则让图表优先')
        view['sceneReview']['pageDelta'] = comparison
