"""Reflow native decoration layers around new copy without importing sample text."""
from hashlib import sha256
from itertools import count
from zipfile import ZipFile
from lxml import etree as E
from ..runtime import read_json
from .native_template import NS

P, A = ('{'+NS[k]+'}' for k in ('p','a'))


def bounds(props):
    xf = props.find(A+'xfrm')
    if xf is None or xf.get('rot','0')!='0':
        return
    off,ext = xf.find(A+'off'),xf.find(A+'ext')
    if off is None or ext is None:
        return
    return tuple(int(n.get(k)) for n,k in ((off,'x'),(off,'y'),(ext,'cx'),(ext,'cy')))


def flatten(group):
    """Normalize axis-aligned decorative subgroups without changing paint order."""
    from copy import deepcopy
    result = E.Element(P+'grpSp')
    result.append(deepcopy(group.find(P+'nvGrpSpPr')))

    def walk(parent,dx=0,dy=0,sx=1,sy=1):
        for child in parent:
            if child.tag==P+'grpSp':
                xf = child.find('p:grpSpPr/a:xfrm',NS)
                if xf is None or any(xf.get(k,'0') not in ('0','false') for k in ('rot','flipH','flipV')):
                    return False
                off,ext,origin,size = [xf.find(A+k) for k in ('off','ext','chOff','chExt')]
                if any(n is None for n in (off,ext,origin,size)):
                    return False
                w,h = int(size.get('cx')),int(size.get('cy'))
                if min(w,h)<=0:
                    return False
                rx,ry = sx*int(ext.get('cx'))/w,sy*int(ext.get('cy'))/h
                if not walk(child,dx+sx*int(off.get('x'))-rx*int(origin.get('x')),
                            dy+sy*int(off.get('y'))-ry*int(origin.get('y')),rx,ry):
                    return False
            elif child.tag==P+'sp' and not child.xpath('.//a:t/text()',namespaces=NS):
                layer = deepcopy(child)
                props = layer.find(P+'spPr')
                if props is None or not bounds(props):
                    return False
                x,y,w,h = bounds(props)
                props.find('a:xfrm/a:off',NS).attrib.update(dict(x=str(round(dx+sx*x)),y=str(round(dy+sy*y))))
                props.find('a:xfrm/a:ext',NS).attrib.update(dict(cx=str(round(sx*w)),cy=str(round(sy*h))))
                result.append(layer)
            elif child.tag not in (P+'nvGrpSpPr',P+'grpSpPr',P+'sp',P+'extLst'):
                return False
        return True

    return result if walk(group) else None


def extract(group, digest, number, library):
    from .layout_system import surface
    # Only siblings share the same child coordinate system. Text subgroups are rebound separately.
    layers = []
    for shape in group.findall(P+'sp'):
        if shape.xpath('.//a:t/text()',namespaces=NS):
            continue
        props = shape.find(P+'spPr')
        if props is None or not bounds(props):
            return
        if any(c.tag not in {A+k for k in ('xfrm','prstGeom','custGeom','solidFill','gradFill','ln')}
               for c in props):
            return
        if props.xpath('.//@r:*|.//a:schemeClr|.//a:blip',namespaces={**NS,'r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}):
            return
        layers.append((shape,props,bounds(props)))
    if len(layers)<2:
        return
    plate = surface(layers[0][0])
    if not plate or plate['kind']=='ellipse':
        return
    x,y,w,h = layers[0][2]
    if any(min(sw,sh)<=0 or u<x or v<y or u+sw>x+w or v+sh>y+h
           for _,_,(u,v,sw,sh) in layers[1:]):
        return
    props = [E.tostring(p,encoding='unicode') for _,p,_ in layers]
    key = 'art'+sha256(''.join(props).encode()).hexdigest()[:12]
    signature = [E.tostring(c,method='c14n',exclusive=True) for _,p,_ in layers[1:]
                 for c in p if c.tag in (A+'prstGeom',A+'custGeom')]
    library[key] = dict(motif=sha256(b''.join(signature)).hexdigest()[:12],source=digest,slide=number,group=group.find('p:nvGrpSpPr/p:cNvPr',NS).get('id'),
                        layers=props,stops=plate['stops'],kind=plate['kind'],
                        paths=sum(p.find(A+'custGeom') is not None for _,p,_ in layers))


def harmonize(item, palette):
    # Preserve gradient direction, stop spacing and internal lightness differences.
    from .cover_preview import luminance
    def mix(a,b,ratio):
        start,end = (bytes.fromhex(c[1:]) for c in (a,b))
        return ''.join(f'{round(u+(v-u)*ratio):02X}' for u,v in zip(start,end))
    layers = []
    for i,xml in enumerate(item['layers']):
        props = E.fromstring(xml.encode())
        for color in props.xpath('./a:solidFill/a:srgbClr|./a:gradFill/a:gsLst/a:gs/a:srgbClr',namespaces=NS):
            t = luminance(bytes.fromhex(color.get('val')))
            color.set('val',mix(palette['accent'],palette['background'],.84+.14*t) if not i
                      else mix(palette['body'],palette['accent'],t))
        layers.append(E.tostring(props,encoding='unicode'))
    stops = [[pos,'#'+mix(palette['accent'],palette['background'],.84+.14*luminance(bytes.fromhex(v[1:])))]
             for pos,v in item['stops']]
    return dict(item,layers=layers,stops=stops)


def adapt(marker, item, ids, key):
    x,y,w,h = bounds(marker.find(P+'spPr'))
    group = E.Element(P+'grpSp')
    nv = E.SubElement(group,P+'nvGrpSpPr')
    E.SubElement(nv,P+'cNvPr',id=marker.find('p:nvSpPr/p:cNvPr',NS).get('id'),name=key)
    E.SubElement(nv,P+'cNvGrpSpPr')
    E.SubElement(nv,P+'nvPr')
    xf = E.SubElement(E.SubElement(group,P+'grpSpPr'),A+'xfrm')
    for tag,attrs in [('off',dict(x=x,y=y)),('ext',dict(cx=w,cy=h)),
                      ('chOff',dict(x=0,y=0)),('chExt',dict(cx=w,cy=h))]:
        E.SubElement(xf,A+tag,**{k:str(v) for k,v in attrs.items()})
    layers = [E.fromstring(p.encode()) for p in item['layers']]
    boxes = [bounds(p) for p in layers[1:]]
    left,top = min(b[0] for b in boxes),min(b[1] for b in boxes)
    width = max(u+sw for u,v,sw,sh in boxes)-left
    height = max(v+sh for u,v,sw,sh in boxes)-top
    # The SVG reserves an 80 logical pixel rail in the 1280-wide canvas.
    unit = min(w/112,h/72,9525)
    scale = min(56*unit/width,56*unit/height)
    for i,props in enumerate(layers):
        if i:
            u,v,sw,sh = boxes[i-1]
            box = (40*unit+(u-left-width/2)*scale,h/2+(v-top-height/2)*scale,sw*scale,sh*scale)
        else:
            box = (0,0,w,h)
        u,v,sw,sh = map(round,box)
        props.find('a:xfrm/a:off',NS).attrib.update(dict(x=str(u),y=str(v)))
        props.find('a:xfrm/a:ext',NS).attrib.update(dict(cx=str(sw),cy=str(sh)))
        shape = E.SubElement(group,P+'sp')
        nv = E.SubElement(shape,P+'nvSpPr')
        E.SubElement(nv,P+'cNvPr',id=str(next(ids)),name=f'{key}-{i}')
        E.SubElement(nv,P+'cNvSpPr')
        E.SubElement(nv,P+'nvPr')
        shape.append(props)
    marker.getparent().replace(marker,group)


def materialize(deck, trace, library, languages, svg):
    row = read_json(trace)['slides'][0]
    events = [e for e in row['events'] if (e.get('id') or '').startswith('nativeCluster_') and e.get('tag')=='rect']
    expected = E.parse(str(svg),E.XMLParser(resolve_entities=False)).xpath('//*[@id and starts-with(@id,"nativeCluster_")]/@id')
    if sorted(expected)!=sorted(e['id'] for e in events):
        raise ValueError('组合图层未按预期转换')
    if not events:
        return
    name = 'ppt/slides/slide1.xml'
    with ZipFile(deck) as z:
        root = E.fromstring(z.read(name))
        ids = count(max(map(int,root.xpath('.//p:cNvPr/@id',namespaces=NS)))+1)
        for event in events:
            key = event['id'].split('_')[1]
            matches = root.xpath('.//p:sp[p:nvSpPr/p:cNvPr/@id=$sid]',namespaces=NS,sid=str(event.get('shape_id')))
            if key not in library or len(matches)!=1 or event.get('decision')!='native':
                raise ValueError('原生组合图层无法匹配当前导出')
            item = library[key]
            tokens = event['id'].split('_')
            if len(tokens)==4:
                if tokens[-1] not in languages:
                    raise ValueError('组合图层风格源不可用')
                item = harmonize(item,languages[tokens[-1]]['palette'])
            adapt(matches[0],item,ids,key)
        tmp = deck.with_suffix('.tmp')
        with ZipFile(tmp,'w') as out:
            for entry in z.infolist():
                out.writestr(entry,E.tostring(root,encoding='UTF-8',xml_declaration=True) if entry.filename==name else z.read(entry))
    tmp.replace(deck)
