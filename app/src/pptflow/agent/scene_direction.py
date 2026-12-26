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


def observe(view,path,assets):
    plan = view['scenePlan']
    x,y,_,_ = plan['region']
    fx,fy,w,h = plan['frontBox']
    with Image.open(assets[plan['subject']]['path']) as im:
        mask = im.convert('RGBA').getchannel('A').resize((w,h)).point(lambda a:255 if a>=128 else 0)
    with Image.open(path) as im:
        gray = im.convert('L').resize((1280,720))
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
        view['sceneReview']['pageDelta'] = comparison
