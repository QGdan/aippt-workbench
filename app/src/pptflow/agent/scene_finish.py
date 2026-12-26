"""Plan clear space for cross-region pictures and apply non-destructive Office effects."""
from io import BytesIO
from pathlib import PurePosixPath
from zipfile import ZipFile
from PIL import Image
from lxml import etree as E
from ..runtime import read_json
from .native_template import NS


def negotiate(recipe,title,area,visuals,protected,fit,role,text,mark,gutter):
    """Reserve a continuous foreground lane through unused title and body space."""
    if not recipe.sceneAnchor or not visuals:
        raise ValueError('跨区主体需要完整场景和 sceneAnchor')
    original = list(visuals)
    if protected:
        return dict(original=original,reason='保留受保护背景的原分区')
    # A right hand illustration can rise into the title. A full-width foot scene
    # can rise through both body and title, keeping its environment below.
    bottom = visuals[1]>=area[1]+area[3]
    if bottom:
        lane = round(visuals[2]*recipe.subjectShare/100)
        start = visuals[0]+visuals[2]-lane
    else:
        start = visuals[0]
    if start<=title[0] or visuals[1]<=title[1]:
        return dict(original=original,reason='主体已与题头并排')
    width = start-title[0]-gutter
    inset = 38 if mark and mark!='rule' else 0
    if width<=inset+24:
        return dict(original=original,reason='题头净空不足')
    check = fit(text,role,width-inset)
    before = fit(text,role,title[2]-inset)
    if (check['status']!='measured' or check['minWidth']>width-inset-12
            or len(check['lines'])>len(before['lines'])):
        return dict(original=original,reason='保持标题完整，避免新增折行')
    title[2] = width
    if bottom:
        area[2] = start-area[0]-gutter
    visuals[3] += visuals[1]-title[1]
    visuals[1] = title[1]
    return dict(original=original,lane=start-visuals[0],reason='底景上穿正文与题头' if bottom else '侧图上穿题头')


def review(views):
    for v in views:
        plan = v.get('scenePlan')
        if not plan:
            continue
        extra = plan.get('extension') or {}
        moves = []
        if v.get('composition'):
            moves.append(['structure','复看另一种空间分组'])
        elif v.get('jointPlan'):
            moves.append(['structure','切换数字与图表或场景的相邻关系'])
        elif extra.get('crossed'):
            moves.append(['confine','检查跨界轮廓是否挤压标题或导致正文折行'])
        elif not v['recipe'].get('freeScene') and not v['recipe'].get('sceneSide'):
            moves.append(['extend','主体需要更大尺度时先核对题头空白'])
        if plan.get('finish')!='clean' or plan.get('contactFootprint'):
            moves.append(['cleanEdges','检查原图自带阴影及关键细节损失'])
        else:
            moves.append(['soften','仅在环境硬边割裂画面时尝试柔边'])
        review = dict(reason=extra.get('reason','常规分区'),moves=moves)
        other = next((o for o in views if o is not v),None)
        if other:
            review['against'] = other['proofId']
            review['wrapChange'] = v['visualEvidence']['longestWrap']-other['visualEvidence']['longestWrap']
            if review['wrapChange']>0:
                v['artDirection'].append('最长折行增加，先检查限定语与金额，再决定保留跨区效果')
        v['sceneReview'] = review


A = '{'+NS['a']+'}'


def trim(pic, data):
    """Crop only fully transparent padding and preserve the original visible coordinates."""
    with Image.open(BytesIO(data)) as image:
        w,h = image.size
        bounds = image.convert('RGBA').getchannel('A').getbbox()
    if not bounds or bounds==(0,0,w,h):
        return
    fill = pic.find('p:blipFill',NS)
    crop = fill.find(A+'srcRect')
    if crop is not None and any(int(n) for n in crop.attrib.values()):
        return
    if crop is None:
        crop = E.Element(A+'srcRect')
        fill.find(A+'blip').addnext(crop)
    xf = pic.find('p:spPr/a:xfrm',NS)
    for axis,size,near,far,total,k1,k2 in [('x','cx',bounds[0],bounds[2],w,'l','r'),
                                           ('y','cy',bounds[1],bounds[3],h,'t','b')]:
        off,ext = xf.find(A+'off'),xf.find(A+'ext')
        span = int(ext.get(size))
        off.set(axis,str(int(off.get(axis))+round(span*near/total)))
        ext.set(size,str(round(span*(far-near)/total)))
        crop.set(k1,str(round(100000*near/total)))
        crop.set(k2,str(round(100000*(total-far)/total)))


def finish(deck,trace,svg):
    marks = E.parse(str(svg),E.XMLParser(resolve_entities=False)).xpath('//*[@id and starts-with(@id,"sceneFinish_")]/@id')
    if not marks:
        return
    if len(marks)!=1 or marks[0].split('_')[-1] not in ('clean','soft','shadow','both'):
        raise ValueError('场景图层效果标识无效')
    effect = marks[0].split('_')[-1]
    events = [e for e in read_json(trace)['slides'][0]['events'] if e.get('id')==marks[0] and e.get('tag')=='g']
    if len(events)!=1:
        raise ValueError('未定位场景组合')
    name = 'ppt/slides/slide1.xml'
    tmp = deck.with_suffix('.scene')
    with ZipFile(deck) as z:
        root = E.fromstring(z.read(name))
        pics = root.xpath('.//p:grpSp[p:nvGrpSpPr/p:cNvPr/@id=$sid]/p:pic',
                          namespaces=NS,sid=str(events[0]['shape_id']))
        if len(pics)!=(3 if marks[0].startswith('sceneFinish_multi_') else 2):
            raise ValueError('场景图片图层数量不符')
        back,front = pics[0],pics[-1]
        rid = front.find('p:blipFill/a:blip',NS).get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed')
        rels = E.fromstring(z.read('ppt/slides/_rels/slide1.xml.rels'))
        target = next(r.get('Target') for r in rels if r.get('Id')==rid)
        trim(front,z.read('ppt/media/'+PurePosixPath(target).name))
        for pic,enabled in [(back,effect in ('soft','both')),(front,effect in ('shadow','both'))]:
            if not enabled:
                continue
            props = pic.find('p:spPr',NS)
            effects = props.find(A+'effectLst')
            if effects is None:
                effects = E.SubElement(props,A+'effectLst')
            if pic is back:
                E.SubElement(effects,A+'softEdge',rad='76200')
            else:
                parts = marks[0].split('_')
                direction,tint = '5400000','172335'
                if len(parts)>=4 and parts[-3] in ('left','right') and len(parts[-2])==6 and all(c in '0123456789ABCDEF' for c in parts[-2]):
                    direction = '2700000' if parts[-3]=='left' else '8100000'
                    tint = parts[-2]
                shadow = E.SubElement(effects,A+'outerShdw',blurRad='57150',dist='28575',
                                      dir=direction,algn='ctr',rotWithShape='0')
                E.SubElement(E.SubElement(shadow,A+'srgbClr',val=tint),A+'alpha',val='21000')
        with ZipFile(tmp,'w') as out:
            for entry in z.infolist():
                out.writestr(entry,E.tostring(root,encoding='UTF-8',xml_declaration=True) if entry.filename==name else z.read(entry))
    tmp.replace(deck)
