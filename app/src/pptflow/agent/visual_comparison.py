"""Report visible tradeoffs from a rendered page, never an automatic beauty score."""
from PIL import Image, ImageChops, ImageFilter
from ..runtime import read_json


def evidence(path, image, guided=False):
    rows = read_json(path/'render/office-result.json')['textBounds']
    sizes = sorted({round(r['fontSize'],1) for r in rows if r.get('fontSize',0)>0})
    with Image.open(image) as source:
        gray = source.convert('L').resize((480,270),Image.Resampling.LANCZOS)
    edges = ImageChops.difference(gray,gray.filter(ImageFilter.GaussianBlur(2)))
    values = []
    for y in range(3):
        for x in range(3):
            tile = edges.crop((x*160,y*90,x*160+160,y*90+90))
            values.append(sum(tile.histogram()[14:]))
    mass = sum(values)
    shares = [round(100*v/mass) if mass else 0 for v in values]
    extra = {}
    if guided:
        gray = gray.resize((384,216))
        mask = ImageChops.difference(gray,gray.filter(ImageFilter.GaussianBlur(2))).point(lambda x:255 if x>=14 else 0)
        grid = list(mask.resize((16,9),Image.Resampling.BOX).getdata())
        total = sum(grid) or 1
        extra = dict(quiet=round(100*sum(v<5 for v in grid)/len(grid)),
                     center=[round(100*sum((i%16+.5)*v for i,v in enumerate(grid))/total/16),
                             round(100*sum((i//16+.5)*v for i,v in enumerate(grid))/total/9)])
    return dict(**extra,edgeSharePct=shares, typePt=sizes,
                longestWrap=max((r.get('lineCount') or 0 for r in rows),default=0))


def critique(views,book):
    notes = []
    for view in views:
        signal = view['visualEvidence']
        shares = signal['edgeSharePct']
        peak = shares.index(max(shares))
        prompts = []
        recipe = view['recipe']
        motifs = {}
        for cid,key in recipe['clusters'].items():
            motifs.setdefault(book['clusters'][key]['motif'],[]).append(cid)
        for repeated in motifs.values():
            if len(repeated)>1:
                prompts.append('、'.join(repeated)+' 共用同形图案，核对语义，必要时用 removeClusters')
        if motifs and recipe['language'] and not recipe['harmonize']:
            prompts.append('对照供体原色和页面主色，冲突时试 harmonize')
        if view['overflow']:
            prompts.append('文字越界，检查受影响组，放大正文区')
        if len(signal['typePt'])<2:
            prompts.append('字级接近，检查标题与正文区分')
        if max(shares)>35:
            prompts.append('局部细节集中，检查图案是否压过关键句')
        if sum(shares[:3])<10:
            prompts.append('顶部细节较少，核对首读位置是否符合意图')
        notes.append(dict(proofId=view['proofId'],detailPeak='上中下'[peak//3]+'左中右'[peak%3],
                          inspect=prompts or ['看实际图验证首读、图文关联与留白']))
    return notes
