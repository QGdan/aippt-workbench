"""从本机缓存预览提取色系、明暗分布和像素尺寸，按图片哈希复用。"""
from collections import Counter, defaultdict
from colorsys import rgb_to_hsv
import json

from PIL import Image, ImageDraw

try:
    import cv2
    import numpy as np
except (ImportError, OSError):
    cv2 = None


REVISION = 7 if cv2 is not None else 8
# Upper hue bounds in degrees. Values are descriptive gallery filters only.
HUES = ((15,'红色'),(42,'橙色'),(68,'黄色'),(162,'绿色'),(192,'青色'),
        (255,'蓝色'),(288,'紫色'),(344,'粉色'),(361,'红色'))


def family(rgb):
    high, low = max(rgb), min(rgb)
    if high < 32:
        return '黑色'
    if high-low < max(15, high*.11):
        return '白色' if low >= 222 else '黑色' if high < 64 else '灰色'
    hue = rgb_to_hsv(*rgb)[0]*360
    if 12 <= hue < 48 and high < 150:
        return '棕色'
    return next(name for upper,name in HUES if hue < upper)


def qr_regions(image):
    """Locate QR polygons only. No content decoding or following links."""
    if cv2 is None:
        return None
    try:
        detector = cv2.QRCodeDetector()
        gray = np.asarray(image.convert('L'))
        h,w = gray.shape
        polygons = []
        # Contact sheets can make whole-image detectors confuse layout grids with QR markers.
        # A second pass on the lower corners picks up small publisher overlays.
        for x0,y0,x1,y1 in [(0,0,w,h),(w*2//3,h*2//3,w,h),(0,h*2//3,w//3,h)]:
            if min(x1-x0,y1-y0)<60:
                continue
            region = gray[y0:y1,x0:x1]
            region = cv2.copyMakeBorder(region,12,12,12,12,cv2.BORDER_CONSTANT,value=255)
            found, points = detector.detectMulti(region)
            if not found:
                found, point = detector.detect(region)
                points = point if found else []
            for quad in points:
                quad = quad + np.array([x0-12,y0-12],dtype=np.float32)
                lengths = np.linalg.norm(quad-np.roll(quad,1,axis=0),axis=1)
                if (lengths.min()<12 or lengths.max()>1.35*lengths.min() or
                    quad.min()<0 or quad[:,0].max()>=w or quad[:,1].max()>=h or
                    cv2.contourArea(quad)>.25*w*h):
                    continue
                # Reject grid lines with few transitions in either direction.
                target = np.array([[0,0],[127,0],[127,127],[0,127]],dtype=np.float32)
                patch = cv2.warpPerspective(gray,cv2.getPerspectiveTransform(quad,target),(128,128))
                if patch.std()<50 or min(np.mean(np.count_nonzero(np.diff(patch>128,axis=ax),axis=ax)) for ax in (0,1))<8:
                    continue
                normalized = [[round(float(x)/w,5),round(float(y)/h,5)] for x,y in quad]
                if not any(np.linalg.norm(np.mean(old,axis=0)-np.mean(normalized,axis=0))<.015 for old in polygons):
                    polygons.append(normalized)
        return polygons
    except cv2.error:
        return None


def describe(image, *, overview=False):
    width,height = image.size
    regions = [] if overview else qr_regions(image)
    sample = image.convert('RGB')
    sample.thumbnail((224,224),Image.Resampling.BOX)
    mask = Image.new('L',sample.size,255)
    draw = ImageDraw.Draw(mask)
    for shape in regions or []:
        draw.polygon([(round(x*sample.width),round(y*sample.height)) for x,y in shape],fill=0)
    flags = []
    if regions:
        flags.append('疑似二维码，已排除区域取色')
    hist = sample.convert('L').histogram(mask)
    total = sum(hist)
    if total==0:
        return dict(width=width,height=height,tone='无法判断',palette=[],flags=['二维码遮挡，无法取色'],
                    qr=regions,excluded=100,light=None,dark=None)
    light, dark = sum(hist[180:])/total, sum(hist[:96])/total
    tone = '偏亮' if light >= .55 else '偏暗' if dark >= .55 else '明暗混合'
    if min(width,height)<640:
        flags.append('短边不足 640 像素')
    if max(width,height)>=3*min(width,height):
        flags.append('长图，建议放大查看')
    def percentile(fraction):
        cumulative = 0
        for value, count in enumerate(hist):
            cumulative += count
            if cumulative >= total*fraction:
                return value
    if percentile(.95)-percentile(.05)<55:
        flags.append('整体明暗范围较窄')
    # Count by hue first so that a large white background cannot displace all accents.
    counts, bins = Counter(), defaultdict(Counter)
    if regions:
        rgba = sample.convert('RGBA')
        rgba.putalpha(mask)
        colors = [(count,pixel[:3],family(pixel[:3])) for count,pixel in rgba.getcolors(maxcolors=sample.width*sample.height) if pixel[3]]
    else:
        colors = [(count,rgb,family(rgb)) for count,rgb in sample.getcolors(maxcolors=total)]
    for count,rgb,name in colors:
        counts[name] += count
        bins[name][tuple(c//24 for c in rgb)] += count
    peaks = {name:vals.most_common(1)[0][0] for name,vals in bins.items()}
    channels = defaultdict(lambda:[0,0,0])
    for count,rgb,name in colors:
        if tuple(c//24 for c in rgb)==peaks[name]:
            for i,channel in enumerate(rgb):
                channels[name][i] += channel*count
    palette = []
    for name,n in counts.most_common():
        if n/total < .025:
            break
        peak_count = bins[name][peaks[name]]
        color = '#'+''.join(f'{round(c/peak_count):02X}' for c in channels[name])
        palette.append(dict(name=name,hex=color,percent=round(100*n/total,1)))
    return dict(width=width,height=height,tone=tone,palette=palette,flags=flags,qr=regions,
                excluded=round(100*(1-total/(sample.width*sample.height)),1),
                light=round(light*100,1),dark=round(dark*100,1))


def profiles(index, filenames, *, folder=None):
    """Only inspect local cache entries. Keep these measurements separate from model labels."""
    if not filenames:
        return {}
    with index.connect() as db:
        db.execute('''CREATE TABLE IF NOT EXISTS preview_profiles(
            hash TEXT PRIMARY KEY, revision INTEGER, modified_ns INTEGER, bytes INTEGER, profile TEXT)''')
        saved = {h:(mtime,size,data) for h,mtime,size,data in db.execute(
            'SELECT hash,modified_ns,bytes,profile FROM preview_profiles WHERE revision=?',(REVISION,))}
    result, pending = {}, []
    for name in sorted(filenames):
        path = (folder or index.root/'previews')/name
        try:
            stat = path.stat()
            old = saved.get(path.stem)
            if old and old[:2]==(stat.st_mtime_ns,stat.st_size):
                result[name] = json.loads(old[2])
                continue
            with Image.open(path) as img:
                profile = describe(img)
        except (OSError,Image.DecompressionBombError):
            continue
        result[name] = profile
        pending.append((path.stem, REVISION,stat.st_mtime_ns,stat.st_size,json.dumps(profile,ensure_ascii=False)))
    if pending:
        with index.connect() as db:
            db.executemany('INSERT OR REPLACE INTO preview_profiles VALUES(?,?,?,?,?)',pending)
    return result
