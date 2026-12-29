"""Place a verified independent picture without guessing template-specific behavior."""
from io import BytesIO

from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls
from pptx.util import Pt

from ..office_bridge import walk_native_shapes
from ..runtime import write_json
from .marked_materials import material_bytes


def _picture(slide,item,blob,box):
    x,y,w,h=box
    ratio=item['sourceBoxPt'][2]/item['sourceBoxPt'][3]
    w1=min(w,h*ratio)
    h1=w1/ratio
    x+=.5*(w-w1)
    y+=.5*(h-h1)
    pic=slide.shapes.add_picture(BytesIO(blob),Pt(x),Pt(y),Pt(w1),Pt(h1))
    pic.name='原件 '+item['reference']+' · '+str(item['shapeId'])
    pic.crop_left,pic.crop_top,pic.crop_right,pic.crop_bottom=item['sourceCrop']
    if item.get('biLevel') is not None:
        blip=pic._element.xpath('./p:blipFill/a:blip')[0]
        blip.append(parse_xml('<a:biLevel '+nsdecls('a')+' thresh="'+str(item['biLevel'])+'"/>'))
    return dict(shapeId=pic.shape_id,boxPt=[round(n,3) for n in (x,y,w1,h1)])


def _free_position(slide,box,deck):
    x,y,w,h=box
    if min(x,y)<0 or w<8 or h<8 or x+w>deck.slide_width.pt+.1 or y+h>deck.slide_height.pt+.1:
        raise ValueError('素材位置越出原页。')
    for shape,_,_,other in walk_native_shapes(slide.shapes):
        if not other or not shape.has_text_frame or not shape.text.strip():continue
        a,b,c,d=other
        if min(a+c,x+w)>max(a,x)+1 and min(b+d,y+h)>max(b,y)+1:
            raise ValueError('独立对象会覆盖文字，请重新选择留白区。')


def apply_native(deck,pages,pack,folder,media):
    source=pack['adaptation']['sourceSha256']
    receipts=[]
    for slide,page in zip(deck.slides,pages,strict=True):
        sel=page.get('layoutSelection') or {}
        number=page['sourceSlide']
        item=sel.get('materialPlacement')
        version=sel.get('nativeTypography')
        if version in (1,2) and page.get('pageMode')!='svg-native':
            from .legacy_illustration import apply_typography
            apply_typography(slide,number,source,version)
        if not item:continue
        if ((source==item['sourceSha256'])!=(item['mode']=='pair') or number!=sel.get('sourceSlide')
                or page.get('pageMode')=='svg-native'):
            raise ValueError('插图与绑定的原页不匹配。')
        blob=material_bytes(media,item)
        if item['mode']=='spot':
            _free_position(slide,item['boxPt'],deck)
            pictures=[_picture(slide,item,blob,item['boxPt'])]
        else:
            from .legacy_illustration import render_variant
            pictures=render_variant(slide,item,blob,source,number,version)
        receipts.append(dict(slideId=page['slideId'],sourceSlide=number,reference=item['reference'],
                         sourceSha256=item['sourceSha256'],sourceShapeId=item['shapeId'],sourcePath=item['path'],
                         mediaSha256=item['mediaSha256'],mode=item['mode'],pictures=pictures))
    write_json(folder/'material-transfers.json',dict(baseSha256=source,transfers=receipts))
