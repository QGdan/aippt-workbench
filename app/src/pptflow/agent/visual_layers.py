"""Layer isolation, previews and independent Office evidence for generated artwork."""
import base64
from hashlib import sha256
from io import BytesIO
import posixpath
from zipfile import ZipFile

from lxml import etree as E
from PIL import Image, ImageChops, ImageOps

from ..runtime import read_json, write_bytes
from .native_template import NS


def isolate(image):
    """Keep native transparency, or remove the requested green studio backing."""
    rgba=ImageOps.exif_transpose(image).convert('RGBA')
    alpha=rgba.getchannel('A')
    if alpha.histogram()[0] > rgba.width*rgba.height*.02:
        method='native-alpha'
    else:
        r,g,b,_=rgba.split()
        dominance=ImageChops.subtract(g,ImageChops.lighter(r,b))
        matte=dominance.point(lambda v:max(0,min(255,(v-18)*3)))
        # Require a key-coloured border before removing green from an opaque image.
        w,h=rgba.size
        corners=[matte.getpixel((x,y)) for x in (1,w-2) for y in (1,h-2)]
        if sum(v>180 for v in corners)<3:
            return rgba,'opaque-review'
        clean=ImageChops.darker(g,ImageChops.lighter(r,b).point(lambda v:min(255,v+12)))
        rgba=Image.merge('RGBA',(r,clean,b,ImageChops.invert(matte)))
        method='green-key'
    bounds=rgba.getchannel('A').point(lambda v:255 if v>40 else 0).getbbox()
    if not bounds:raise ValueError('图层没有可见主体，请查看已保存的生成结果')
    return ImageOps.expand(rgba.crop(bounds),border=4,fill=(0,0,0,0)),method


def save_layer(result,folder,asset_id,role):
    from pathlib import Path
    with Image.open(result['file']) as original:
        layer,method=isolate(original)
    buf=BytesIO()
    layer.save(buf,'PNG')
    path=Path(folder)/'layer.png'
    write_bytes(path,buf.getvalue())
    return dict(assetId=asset_id,path=str(path),width=layer.width,height=layer.height,
                mime='image/png',role=role,matte=method,sha256=sha256(buf.getvalue()).hexdigest())


def layer_preview(path):
    with Image.open(path) as layer:
        layer.thumbnail((480,480))
        bg=Image.new('RGBA',layer.size,'#23486e')
        bg.alpha_composite(layer.convert('RGBA'))
        out=BytesIO()
        bg.convert('RGB').save(out,'JPEG',quality=91)
    return base64.b64encode(out.getvalue()).decode()


def measured_review(build,report,folder,index):
    """Measure the exported slide, not assumptions from the design blueprint."""
    from ..audit import text_overflows
    bounds=[t for t in read_json(report)['textBounds'] if t['slide']==index]
    layers={a['sha256']:a for f in (folder/'authoring/images').glob('*/asset.json')
            if (a:=read_json(f)).get('matte')}
    pictures=[]
    with ZipFile(build/'deck.pptx') as z:
        name=f'slide{index}.xml'
        doc=E.fromstring(z.read('ppt/slides/'+name))
        rels={r.get('Id'):r.get('Target') for r in E.fromstring(z.read('ppt/slides/_rels/'+name+'.rels'))
              if r.get('Type','').endswith('/image') and not r.get('TargetMode')}
        for pic in doc.findall('.//p:pic',NS):
            ref=pic.find('p:blipFill/a:blip',NS)
            rid=ref.get('{'+NS['r']+'}embed') if ref is not None else None
            if rid not in rels:continue
            part=posixpath.normpath(posixpath.join('ppt/slides',rels[rid])).lstrip('/')
            digest=sha256(z.read(part)).hexdigest()
            asset=layers.get(digest,{})
            pictures.append(dict(sha256=digest,assetId=asset.get('assetId'),role=asset.get('role'),
                                 matte=asset.get('matte')))
        result=dict(textCount=len(bounds),overflowIds=[t['shapeId'] for t in bounds if text_overflows(t)],
                    pictures=pictures,matchedLayers=sum(bool(p['assetId']) for p in pictures),
                    scope='仅核对指定构建的文字框和图片引用。视觉遮挡、边缘与审美仍以读图为准。')
        bars=doc.xpath('//p:grpSp[starts-with(p:nvGrpSpPr/p:cNvPr/@name,"allocation-")]/p:sp'
                       '[p:spPr/a:prstGeom[@prst="rect"] and not(.//a:t)]',namespaces=NS)
        if len(bars)==4:
            widths=[int(b.find('p:spPr/a:xfrm/a:ext',NS).get('cx')) for b in bars]
            if sum(widths):
                result['segmentPercent']=[round(w*100/sum(widths),2) for w in widths]
    return result
