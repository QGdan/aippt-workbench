"""Approved, editable illustration variants on verified native slide layouts."""
from io import BytesIO

from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.oxml import parse_xml
from pptx.oxml.ns import nsdecls
from pptx.util import Pt

from ..office_bridge import walk_native_shapes
from ..runtime import write_json
from .marked_materials import material_bytes


INK='8d00f12f14861b16d77ec683532e453ce4b0362cff6702822494497b6274704d'
_STUDIES={
    10:dict(steps='水墨河岸三步示范。保留题头。三个原文字框 8、10、11 左到右，第一行是动作，随后至多两行。浓近岸、添淡远岸、再放入已核实的小舟。'),
    18:dict(comparison='河宽对照。题头下左甲右乙，借用同一小舟，船和近岸不动，只移远岸。左标签12、说明14，右标签11、说明13。说明各写一行完整短句，不剧透答案。底部8提问。'),
}
_NOTES={
    1:'原生封面有六枚独立题字。按横向顺序填 9、21、28、23、25、27 各一字，17 一句短引导。不要按 shapeId 排序。',
    4:'左右原画与两组题文配对。每组第一行为短题，后两行分别给可观察的依据。',
    5:'荷花图在左。右侧题8与文12，内侧题19与文21。两组正文各适合一句。',
    13:'12横排写完整前提，建议四到九字。13、14、15从左到右为三步，第一行是动作，后两行各不超过八字。保留下方山水。',
    14:'桥洞原画在左。11 首行短题，余下至多三句，每句不超过九字，横排显示在画右侧。',
    15:'竖题与大幅舟景。适合停顿或观察。勿在封面、观察与结束三次重复同一画面。',
    19:'六字收束页。按 9、21、28、23、25、27 每框一字，17 写短句。'
}


def variants(source,page,typography=1):
    if source==INK and page==4 and typography==2:
        return dict(pair='左侧原生舟景配本套其他标记页的独立宽幅山景。如需展示云雾，请查本套原页 17 的山景本体非题花。4、13 各填短题及两句依据。')
    return _STUDIES.get(page,{}) if source==INK else {}


def hints(source,page,typography=1):
    if source!=INK:return {}
    out={}
    if modes:=variants(source,page,typography):out['studyModes']=modes
    if page in _NOTES:out['readingOrder']=_NOTES[page]
    if typography==2 and page==2:out['readingOrder']='四个同级问题各用四至六字。保留左侧序号。为投影调整四行同宽。'
    if typography==2 and page==5:out['readingOrder']='右侧题8配文12，内侧题19配文21。短题给动作，竖排说明各约十四字，避免与短题重复。'
    return out


def _geometry(shape,x,y,w,h):
    shape.left,shape.top,shape.width,shape.height=map(Pt,(x,y,w,h))


def _caption(shape,rect,*,title=22,body=17,align=PP_ALIGN.CENTER,mode='heading',lines=3):
    """Re-use the actual source text frame and its text. No titles or lesson copy are synthesized."""
    tf=shape.text_frame
    text=[s.strip() for s in shape.text.replace('\v','\n').splitlines() if s.strip()]
    if not text:return
    _geometry(shape,*rect)
    shape.fill.background()
    shape.line.fill.background()
    for effect in shape._element.xpath('./p:spPr/a:effectLst|./p:spPr/a:effectDag|./p:style'):
        effect.getparent().remove(effect)
    tf.auto_size=MSO_AUTO_SIZE.NONE
    tf.margin_top=tf.margin_bottom=tf.margin_left=tf.margin_right=Pt(0)
    tf._txBody.bodyPr.set('vert','horz')
    tf.word_wrap=True
    tf.vertical_anchor=MSO_ANCHOR.TOP
    # The original paragraph styles may be vertical or carry explicit breaks from narrower columns.
    tf.clear()
    if len(text)>lines:text=text[:lines-1]+[''.join(text[lines-1:])]
    if mode=='sentence':text=[''.join(text)]
    for i,s in enumerate(text):
        p=tf.paragraphs[0] if not i else tf.add_paragraph()
        for node in list(p._p):
            p._p.remove(node)
        p.alignment=align
        header=not i and mode=='heading'
        size=title if header else body
        size=max(14,min(size,rect[2]/(len(s)+.5))) if len(s)*size>rect[2] else size
        p.space_after=Pt(6 if header else 1)
        p.space_before=Pt(0)
        p.line_spacing=Pt(size*1.38)
        r=p.add_run()
        r.text=s
        r.font.name='楷体' if header else '微软雅黑'
        r.font.size=Pt(size)
        r.font.bold=header
        r.font.color.rgb=RGBColor.from_string('633C2F' if header else '303D3D')
        r._r.get_or_add_rPr().append(parse_xml('<a:ea '+nsdecls('a')+' typeface="'+r.font.name+'"/>'))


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


def _mark(shapes,name,x,y,scale,ink,alpha,points):
    """A tapered closed Bézier stroke. Coordinates are points in the teaching diagram."""
    xy=[(round(a*scale*12700),round(b*scale*12700)) for a,b in points]
    left,top=min(a for a,b in xy),min(b for a,b in xy)
    w=max(a for a,b in xy)-left
    h=max(b for a,b in xy)-top
    def pt(pair):return f'<a:pt x="{pair[0]-left}" y="{pair[1]-top}"/>'
    commands='<a:moveTo>'+pt(xy[0])+'</a:moveTo>'
    for i in range(1,len(xy),3):
        commands+='<a:cubicBezTo>'+''.join(pt(p) for p in xy[i:i+3])+'</a:cubicBezTo>'
    shape=parse_xml(f'<p:sp {nsdecls("a","p")}><p:nvSpPr><p:cNvPr id="{shapes._next_shape_id}" name="{name}"/>'
        f'<p:cNvSpPr/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="{int(Pt(x))+left}" y="{int(Pt(y))+top}"/>'
        f'<a:ext cx="{w}" cy="{h}"/></a:xfrm><a:custGeom><a:avLst/><a:gdLst/><a:ahLst/><a:cxnLst/>'
        f'<a:rect l="l" t="t" r="r" b="b"/><a:pathLst><a:path w="{w}" h="{h}" stroke="0">'
        f'{commands}<a:close/></a:path></a:pathLst></a:custGeom>'
        f'<a:solidFill><a:srgbClr val="{ink}"><a:alpha val="{alpha}"/></a:srgbClr></a:solidFill>'
        '<a:ln><a:noFill/></a:ln></p:spPr></p:sp>')
    shapes._spTree.insert_element_before(shape,'p:extLst')


def _bank(slide,x,y,scale,far):
    # Reuse the same coordinates in both studies so only the distance between banks changes.
    name='远岸' if far else '近岸'
    def mark(ink,alpha,*points):_mark(slide.shapes,name,x,y,scale,ink,alpha,points)
    if far:
        mark('6C8083',22000,(60,21),(93,13),(99,19),(124,10),(160,-10),(157,9),(184,7),
             (204,8),(211,0),(223,3),(208,16),(210,29),(166,24),(131,21),(98,25),(60,21))
        mark('526565',42000,(75,21),(121,20),(120,12),(151,15),(180,17),(188,4),(223,7),
             (201,12),(205,19),(169,19),(132,19),(126,23),(75,21))
        mark('334647',56000,(110,22),(147,18),(197,19),(220,13),(194,20),(183,21),(110,22))
        mark('415358',37000,(97,19),(111,15),(119,18),(139,11),(118,20),(119,16),(97,19))
        mark('546769',50000,(142,16),(156,11),(162,14),(177,8),(164,16),(152,12),(142,16))
        mark('3F5656',38000,(180,11),(186,8),(195,12),(213,5),(204,11),(192,10),(180,11))
        mark('849391',35000,(117,26),(126,24),(149,26),(171,23),(154,27),(131,26),(117,26))
    else:
        mark('566665',28000,(0,3),(22,4),(34,19),(55,14),(79,11),(87,22),(138,21),
             (100,26),(102,29),(48,31),(28,36),(21,29),(0,33))
        mark('243635',80000,(0,8),(22,9),(35,25),(59,18),(86,12),(90,27),(148,20),
             (135,23),(127,23),(119,23),(91,31),(60,22),(36,27),(22,30),(13,20),(0,21))
        mark('1F2728',92000,(1,10),(11,4),(20,17),(35,17),(58,19),(46,12),(78,18),
             (65,16),(45,25),(33,21),(24,21),(9,11),(1,10))
        mark('4E605B',61000,(45,31),(79,27),(88,29),(120,26),(98,29),(63,30),(45,31))
        mark('294441',70000,(11,15),(17,15),(28,20),(32,30),(28,23),(16,18),(11,15))
        mark('192E30',75000,(3,20),(10,26),(25,27),(42,26),(30,25),(19,28),(3,20))
        mark('345652',83000,(23,14),(42,20),(47,14),(59,14),(42,19),(40,20),(23,14))
        mark('253D3C',68000,(20,19),(22,11),(26,3),(24,-6),(27,2),(23,15),(20,19))
        mark('2A3C39',87000,(26,21),(28,11),(34,7),(42,2),(34,9),(30,12),(26,21))
        mark('456661',56000,(31,20),(33,8),(36,8),(34,-2),(38,9),(34,11),(31,20))
        mark('152E30',71000,(14,20),(14,13),(11,4),(7,0),(12,4),(16,14),(14,20))
        mark('455855',75000,(65,27),(82,25),(84,27),(105,24),(99,25),(78,27),(65,27))
        mark('697B79',45000,(92,31),(121,28),(154,31),(169,27),(164,31),(118,29),(92,31))


def _scene(slide,x,y,k,step,near,far,item,blob,boat):
    _bank(slide,x,y+near*k,k,False)
    if step>=2:_bank(slide,x,y+far*k,k,True)
    if step==3:
        return _picture(slide,item,blob,(x+87*k,y+boat*k,64*k,26*k))


def _study(slide,mode,item,blob):
    parts={s.shape_id:s for s,_,_,_ in walk_native_shapes(slide.shapes)}
    # The two transformed bodies replace animated groups. Orphan spids break PowerPoint loading.
    for sequence in slide._element.xpath('./p:timing'):
        slide._element.remove(sequence)
    placed=[]
    parts.update({s.shape_id:s for s in slide.shapes})
    if mode=='steps':
        # Keep the title and source text IDs, release three frames from their decorative groups.
        for i,id_ in enumerate((8,10,11)):
            s=parts[id_]
            slide.shapes._spTree.insert_element_before(s._element,'p:extLst')
            _caption(s,(47+i*295,334,276,125),title=23,body=17)
        for id_ in (15,16,17):
            obj=parts[id_]._element
            obj.getparent().remove(obj)
        for i in range(3):
            pic=_scene(slide,59+295*i,148,1.13,i+1,89,3,item,blob,68)
            if pic:placed.append(pic)
    else:
        s=parts[10]._element
        s.getparent().remove(s)
        for i,(head,text) in enumerate(((12,14),(11,13))):
            x=66+i*424
            _caption(parts[head],(x,106,404,44),title=23,lines=1)
            _caption(parts[text],(x,374,404,50),body=17,mode='sentence')
            placed.append(_scene(slide,x+16,153,1.67,3,89,43 if not i else 3,item,blob,68))
        _caption(parts[8],(91,435,778,79),title=22,lines=1)
    return placed


def _legibility(slide,page):
    """Only on the named source: make the observed pale labels readable and clarify reading order."""
    parts={s.shape_id:s for s,_,_,_ in walk_native_shapes(slide.shapes)}
    if page in (4,5,6,7,8,9,10,11,12,13,14,16,17,18):
        for s in parts.values():
            if s.has_text_frame and s.text and 45<s.top.pt<62 and 350<s.left.pt<450:
                for p in s.text_frame.paragraphs:
                    for r in p.runs:
                        r.font.color.rgb=RGBColor.from_string('293A39')
                        if len(s.text)<=7:r.font.size=Pt(22)
    if page==13:
        for i,id_ in enumerate((13,14,15)):
            _caption(parts[id_],(59+i*284,145,274,108),title=21,body=17)
        _caption(parts[12],(200,95,560,39),body=17,mode='sentence')
    if page==14:
        _caption(parts[11],(458,195,212,191),title=22,body=17,align=PP_ALIGN.LEFT,lines=4)
    if page==17:
        _caption(parts[10],(128,395,704,100),title=21,body=17,lines=2)
    for id_ in {5:(12,21),4:(4,13),12:(16,17),15:(11,)}.get(page,()):
        shape=parts[id_]
        for i,p in enumerate(shape.text_frame.paragraphs):
            for r in p.runs:
                if page in (4,12) and not i:continue
                r.font.color.rgb=RGBColor.from_string('364340')
                if page==5 and len(p.text.strip())<=14:r.font.size=Pt(17)
                if page==4 and len(p.text.strip())<=7:r.font.size=Pt(18)



def check_panorama(item,source_slide):
    x,y,w,h=item.get('sourceBoxPt') or item['boxPt']
    if (item['reference'].endswith('#P'+str(source_slide)) or not 2<=w/h<=4.3
            or item['pixels'][0]*(1-item['sourceCrop'][0]-item['sourceCrop'][2])<760):
        raise ValueError('对照图要来自本套其他标记页。请核对宽幅山景本体，避免小题花。')


def _landscape_pair(slide,item,blob):
    parts={s.shape_id:s for s in slide.shapes}
    check_panorama(item,4)
    # Retain the destination ID and z-order to preserve that picture's animation and reading order.
    portrait,prior=parts[3],parts[5]
    _geometry(portrait,119,116,173,260)
    pic=_picture(slide,item,blob,(352,115,535,260))
    added=slide.shapes[-1]
    added._element.xpath('./p:nvPicPr/p:cNvPr')[0].set('id',str(prior.shape_id))
    pic['shapeId']=prior.shape_id
    prior._element.getparent().replace(prior._element,added._element)
    _caption(parts[4],(57,387,297,137),title=24,body=18)
    _caption(parts[13],(400,387,439,137),title=24,body=18)
    return [pic]


def _ink_text(shape,*,font=None,size=None,color='253433',bold=None):
    for p in shape.text_frame.paragraphs:
        for r in p.runs:
            if size:r.font.size=Pt(size)
            if bold is not None:r.font.bold=bold
            r.font.color.rgb=RGBColor.from_string(color)
            if font:
                r.font.name=font
                pr=r._r.get_or_add_rPr()
                for child in pr.xpath('./a:ea'):pr.remove(child)
                pr.append(parse_xml('<a:ea '+nsdecls('a')+' typeface="'+font+'"/>'))


def _projected_reading(slide,page):
    """Projection adjustments for the declared source. Preserve the original copy and drawing order."""
    parts={s.shape_id:s for s,_,_,_ in walk_native_shapes(slide.shapes)}
    if page==2:
        # All four rows occupy the same clear corridor before the right-hand artwork.
        # Keep the group's original transformation. Adjust both ext and chExt, not its scale.
        for group_id,text_id in ((15,5),(16,18),(20,22),(24,26)):
            group=next(s for s in slide.shapes if s.shape_id==group_id)
            frame=parts[text_id]
            tr=group._element.xpath('./p:grpSpPr/a:xfrm')[0]
            ext,child=tr.xpath('./a:ext')[0],tr.xpath('./a:chExt')[0]
            scale=int(ext.get('cx'))/int(child.get('cx'))
            width=round(Pt(235)/scale)
            diff=width-frame.width
            ext.set('cx',str(int(ext.get('cx'))+round(diff*scale)))
            child.set('cx',str(int(child.get('cx'))+diff))
            frame.width=width
            _ink_text(frame,size=30 if len(frame.text)>6 else 32)
    elif page in (1,19):
        for i in (9,21,28,23,25,27):
            shape=parts.get(i)
            if shape is not None and len(shape.text.strip())==1:
                _ink_text(shape,font='楷体',size=54,color='443B31',bold=True)
                shape.text_frame.vertical_anchor=MSO_ANCHOR.MIDDLE
        if 17 in parts:
            _ink_text(parts[17],font='楷体',size=22,color='81392D',bold=False)
    elif page==15:
        # Leave room for the last vertical glyph at PowerPoint's actual font metrics.
        parts[11].height+=Pt(8)
    elif page==5:
        for id_ in (12,21):
            frame=parts[id_]
            frame.height=Pt(333)
            _ink_text(frame,size=19 if len(frame.text.strip())<=15 else 18,bold=False)
        for id_ in (8,19):
            _ink_text(parts[id_],size=22,color='623C30',bold=True)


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
        if version in (1,2) and source==INK and page.get('pageMode')!='svg-native':
            _legibility(slide,number)
            if version==2:_projected_reading(slide,number)
        if not item:continue
        if ((source==item['sourceSha256'])!=(item['mode']=='pair') or number!=sel.get('sourceSlide')
                or page.get('pageMode')=='svg-native'):
            raise ValueError('插图与绑定的原页不匹配。')
        blob=material_bytes(media,item)
        if item['mode']=='spot':
            _free_position(slide,item['boxPt'],deck)
            pictures=[_picture(slide,item,blob,item['boxPt'])]
        elif item['mode']=='pair' and 'pair' in variants(source,number,version):
            pictures=_landscape_pair(slide,item,blob)
        elif item['mode'] in variants(source,number):
            pictures=_study(slide,item['mode'],item,blob)
        else:raise ValueError('原页未声明此示范方式。')
        receipts.append(dict(slideId=page['slideId'],sourceSlide=number,reference=item['reference'],
                         sourceSha256=item['sourceSha256'],sourceShapeId=item['shapeId'],sourcePath=item['path'],
                         mediaSha256=item['mediaSha256'],mode=item['mode'],pictures=pictures))
    write_json(folder/'material-transfers.json',dict(baseSha256=source,transfers=receipts))
