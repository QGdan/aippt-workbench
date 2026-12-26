"""Compose separate scene layers and describe rendered balance without ranking aesthetics."""
from lxml import etree as E
from PIL import Image, ImageChops, ImageFilter, ImageStat


def detail(gray):
    return ImageChops.difference(gray,gray.filter(ImageFilter.GaussianBlur(2)))


def balance(path):
    """Independent signals. Color intensity, value contrast and detail may disagree."""
    with Image.open(path) as source:
        image = source.convert('RGB').resize((320,180),Image.Resampling.LANCZOS)
    gray = image.convert('L')
    median = ImageStat.Stat(gray).median[0]
    value = ImageChops.difference(gray,Image.new('L',gray.size,median))
    r,g,b = image.split()
    color = ImageChops.subtract(ImageChops.lighter(ImageChops.lighter(r,g),b),
                                ImageChops.darker(ImageChops.darker(r,g),b))
    def halves(channel):
        mass = ImageStat.Stat(channel).sum[0]
        if not mass:
            return None
        return [round(100*ImageStat.Stat(channel.crop(box)).sum[0]/mass)
                for box in ((0,0,160,180),(0,0,320,90))]
    return dict(leftTopPct={k:halves(v) for k,v in
                [('detail',detail(gray)),('color',color),('value',value)]})


def scene(recipe,assets,box,group,needs,extension=None):
    if len(recipe.parts)!=2 or any(p.kind!='image' for p in recipe.parts):
        raise ValueError('场景融合需要两张图片，依次为环境和透明主体')
    back,front = [p.ref for p in recipe.parts]
    if back==front or any(k not in assets for k in (back,front)):
        raise ValueError('需要两个独立的可用图层 ID')
    _,_,w,h = box
    lane = (extension or {}).get('lane',0)
    ground_h = extension['original'][3] if extension else h
    with Image.open(assets[back]['path']) as source:
        scale = min(w/source.width,ground_h/source.height)
        bw,bh = round(source.width*scale),round(source.height*scale)
        if min(bw,bh)<40:
            raise ValueError('环境图过窄，请换分区')
        field = detail(source.convert('L').resize((bw,bh)))
    bx,by = (w-bw if lane else (w-bw)//2),h-bh
    with Image.open(assets[front]['path']) as source:
        alpha = source.convert('RGBA').getchannel('A')
        core = alpha.point(lambda x:255 if x>=32 else 0)
        bounds = core.getbbox()
        if not bounds or core.getextrema()[0]!=0:
            raise ValueError('主体需要可辨认的透明轮廓，普通照片请用分开展示')
        left,top,right,bottom = bounds
        # Keep the complete original image on canvas, including soft shadows and padding.
        scale = min((w-lane)/source.width,h/source.height,bw*.86/(right-left),h*.88/(bottom-top))
        fw,fh = round(source.width*scale),round(source.height*scale)
        if min((right-left)*scale,(bottom-top)*scale)<40:
            raise ValueError('主体有效轮廓过小，改用大图或减少素材透明留边')
        l,t,r,b = [round(n*scale) for n in bounds]
        mask = core.resize((fw,fh),Image.Resampling.NEAREST)
    fy = min(h-fh,max(0,h-round(bh*getattr(recipe,'groundPct',8)/100)-b))
    # Align the visible footprint, not the center of a padded file.
    low,high = max(lane,bx-l),min(w-fw,bx+bw-r)
    if low>high or fy+b<=by:
        raise ValueError('主体与场景没有可用的共同落点，换素材或画幅')
    def probe(fx):
        region = (fx-bx,fy-by,fx-bx+fw,fy-by+fh)
        local = field.crop(region)
        valid = Image.new('L',(bw,bh),255).crop(region)
        rim = ImageChops.subtract(mask.filter(ImageFilter.MaxFilter(5)),mask)
        visible = ImageChops.multiply(valid,rim)
        clutter = ImageStat.Stat(local,visible).mean[0] if visible.getbbox() else 255
        return clutter,abs(fx+(l+r)/2-w/2)
    candidates = [low,(low+high)//2,high]
    anchor = recipe.sceneAnchor
    fx = (min(candidates,key=probe) if anchor=='auto' else
          candidates[('left','center','right').index(anchor)])
    finish = getattr(recipe,'photoFinish',None)
    key = 'sceneFinish_'+finish if finish else 'visual1'
    layers = [(back,[bx,by,bw,bh]),(front,[fx,fy,fw,fh])]
    middle = getattr(recipe,'middleImage',None)
    if middle:
        if middle in (back,front) or middle not in assets:
            raise ValueError('中景需要独立的可用素材 ID')
        with Image.open(assets[middle]['path']) as image:
            opacity = image.convert('RGBA').getchannel('A')
            if opacity.getextrema()[0]!=0 or opacity.getextrema()[1]<32:
                raise ValueError('中景需要透明背景和可见内容')
            scale = min(.65*bw/image.width,min(ground_h,.82*bh)/image.height)
            mw,mh = round(image.width*scale),round(image.height*scale)
            if min(mw,mh)<12:
                raise ValueError('中景过窄，请调整素材比例')
        mx = bx if fx+(l+r)/2>bx+bw/2 else bx+bw-mw
        my = max(h-ground_h,by-round(mh*.24))
        midbox = [mx,my,mw,mh]
        if hasattr(recipe,'groundPct'):
            from .scene_direction import place_middle
            midbox[0] = place_middle(opacity,midbox,mask,fx,fy,[mx,2*bx+bw-mw-mx])
        layers.insert(1,(middle,midbox))
        key = 'sceneFinish_multi_'+finish
    light = getattr(recipe,'lightFrom',None)
    contact = getattr(recipe,'contact',False)
    if light or contact:
        from .scene_direction import shadow_style
        tint = shadow_style(assets[back],((fx+(l+r)/2-bx)/bw,(fy+b-by)/bh))
    if light:
        key = key.removesuffix(finish)+light+'_'+tint+'_'+finish
    node = group(key,box,'主体与环境',[],'support')
    for key,frame in layers:
        if contact and key==front:
            from .scene_direction import contact_shadow
            landing = contact_shadow(node,mask,fx,fy,[bx,by,bw,bh],tint,light)
        needs.append('image '+key)
        E.SubElement(node,'image',href='asset:'+key,**dict(zip(('x','y','width','height'),map(str,frame))))
    extra = dict(finish=finish) if finish else {}
    if contact:
        extra.update(contactFootprint=landing)
    if light:
        extra.update(lightFrom=light,shadowColor=tint)
    if middle:
        extra.update(middle=middle,middleBox=midbox)
    if extension:
        extra['extension'] = dict(extension,crossed=fy+t<h-ground_h)
    return dict(**extra,environment=back,subject=front,region=box,backBox=[bx,by,bw,bh],
                frontBox=[fx,fy,fw,fh],visibleBox=[fx+l,fy+t,r-l,b-t],
                overlapDepth=fy+b-max(by,fy+t),groundGap=h-fy-b)


def assess(views):
    for view in views:
        advice = view['artDirection']
        signals = view['balance']['leftTopPct']
        for i,axis in enumerate(('左右','上下')):
            shares = [v[i] for v in signals.values() if v is not None]
            if len(shares)>=2 and min(shares)<40 and max(shares)>60:
                advice.append(axis+'方向的明暗、色彩或纹理重心分离，核对首读与次读是否争抢')
            elif shares and (min(shares)>65 or max(shares)<35):
                advice.append(axis+'分布偏向一侧，检查对侧留白能否引向主张')
        plan = view.get('scenePlan')
        if plan:
            advice.append('看主体脚下与场景是否接地，放大检查边缘、透视、光向和误遮关键证据')
            if plan['visibleBox'][1]<plan['backBox'][1]:
                advice.append('主体跨出环境上沿，复核交界线是否切过关键轮廓')
        if not plan and any(v.get('scenePlan') for v in views):
            advice.append('比较分开放置是否更容易核对两份材料，避免合成造成错误关联')
