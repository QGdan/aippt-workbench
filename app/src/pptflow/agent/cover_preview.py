"""Compare a cover and a quieter composition using the actual PowerPoint export."""
import subprocess
from pathlib import Path

from lxml import etree as E
from PIL import Image

from ..runtime import read_json, sha256, write_json


def luminance(pixel):
    def linear(v):
        v=v/255
        return v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4
    return sum(w*linear(v) for w,v in zip((.2126,.7152,.0722),pixel))


def white_contrast(region):
    # Brighter regions are the weak point for light text. Ignore isolated glints.
    values=sorted(luminance(p) for p in region.convert('RGB').resize((24,16)).getdata())
    return round(1.05/(values[int(.9*len(values))]+.05),2)


def background_guide(tools,sid):
    # Render the inherited layout. The embedded JPEG is flipped and overlaid with a gradient.
    from pptx import Presentation
    from .template_adaptation import compose
    path=tools.folder/'covers/background'
    path.mkdir(exist_ok=True,parents=True)
    image=path/'render/slide-001.png'
    if not image.is_file():
        blank=Presentation()
        blank.slide_width=12192000
        blank.slide_height=6858000
        blank.slides.add_slide(blank.slide_layouts[6])
        blank.save(path/'deck.pptx')
        deck=compose(tools.pack,[cover_row(tools,sid)],path,path/'deck.pptx',[1])
        render(tools,path,deck)
    with Image.open(image) as im:
        bg=im.resize((1280,720))
    return dict(whiteContrast=[[white_contrast(bg.crop((x,y,x+320,y+120))) for x in range(0,1280,320)]
                               for y in range(0,720,120)],
                guide='底图分格从上到下，每格320×120。估算白字对较亮底色的对比度，正文优先选≥4.5，低值区用局部深色底衬。')


def inset_rules(svg):
    """Inset plain horizontal dividers by half their stroke at group edges."""
    import re
    root=E.fromstring(svg.encode(),parser=E.XMLParser(resolve_entities=False))
    changed=False
    for group in root:
        box=group.get('data-pptx-bounds','').split()
        if len(box)!=4:continue
        width=float(box[2])
        for line in group:
            if not isinstance(line.tag,str) or E.QName(line).localname!='path' or line.get('transform'):continue
            match=re.fullmatch(r'M\s*([0-9.]+)[ ,]+([0-9.]+)\s*H\s*([0-9.]+)',line.get('d',''))
            if not match or not re.fullmatch(r'[0-9.]+',line.get('stroke-width','')):continue
            left,y,right=map(float,match.groups())
            radius=float(line.get('stroke-width'))/2
            if not 0<=left<right<=width or right-left<=2*radius:continue
            if left<radius or right>width-radius:
                line.set('d',f'M{max(left,radius):g} {y:g} H{min(right,width-radius):g}')
                changed=True
    return E.tostring(root,encoding='unicode') if changed else svg


def quieter(svg):
    """Reduce the complete scene about a common centre, preserving contact points."""
    root=E.fromstring(svg.encode(),parser=E.XMLParser(resolve_entities=False))
    images=root.xpath('//*[local-name()="image"]')
    if not images or len({i.getparent() for i in images})!=1 or any(i.get('transform') for i in images):
        return None
    try:
        boxes=[[float(i.get(k,'0')) for k in ('x','y','width','height')] for i in images]
    except ValueError:
        return None
    for axis in (0,1):
        start=min(b[axis] for b in boxes)
        end=max(b[axis]+b[axis+2] for b in boxes)
        centre=(start+end)/2
        for node,b in zip(images,boxes):
            node.set(('x','y')[axis],str(round(centre+.80*(b[axis]-centre),3)))
            node.set(('width','height')[axis],str(round(.80*b[axis+2],3)))
    return E.tostring(root,encoding='unicode')


def render(tools,path,deck):
    config=tools.ctx.metadata['config']
    plan=path/'plan.json'
    write_json(plan,[])
    output=path/'render'
    script=Path(__file__).resolve().parents[3]/'scripts/render-office.ps1'
    result=subprocess.run([config['powershell'],'-NoProfile','-File',str(script),'-InputPptx',str(deck),
                           '-OutputDir',str(output),'-PlanFile',str(plan),'-MeasureGroups'],capture_output=True)
    image=output/'slide-001.png'
    if result.returncode or not image.is_file():raise ValueError('封面 PowerPoint 实图导出未完成')
    for name in ('original.pptx','adapted.pptx','deck.pptx'):
        (path/name).unlink(missing_ok=True)
    return image


def cover_row(tools,sid):
    spec=tools.ctx.metadata['layoutSelections'][sid]['hybridBackground']
    return dict(slideId=sid,sourceSlide=1,pageMode='svg-native',hybridBackground=spec,
                preserveTemplateBackground=True,texts=[],replaceShapeIds=[],explanation='封面实图比较')


def compare(tools,value):
    from .template_adaptation import compose
    from .upstream_studio import export_native
    from ..audit import text_overflows
    sid=value.slideId
    config=tools.ctx.metadata['config']
    source=tools.folder/'svg_output/001.svg'
    folder=tools.folder/'covers'/sha256(source)[:12]
    from .svg_layout_bounds import group_requests
    design=read_json(tools.folder/'design.json')
    regions=group_requests({d['slideId']:d for d in design['pages']},tools.pages,tools.folder,[1280,720])
    row=cover_row(tools,sid)
    views=[]
    svg=source.read_text(encoding='utf-8')
    for variant,art in [('original',svg),('quiet',quieter(svg))]:
        if not art:continue
        path=folder/variant
        (path/'svg_output').mkdir(parents=True,exist_ok=True)
        (path/'svg_output/001.svg').write_text(art,encoding='utf-8')
        native=export_native(path,config,native=True,anchor_text=True,theme=tools.theme,local_font_metrics=True,layout_regions=regions)
        deck=compose(tools.pack,[row],path,native,[1])
        image=render(tools,path,deck)
        report=read_json(path/'render'/'office-result.json')
        views.append(dict(coverChoice=variant,scale=1 if variant=='original' else .8,
                          shortContinuations=[t['text'] for t in report['textBounds']
                                              if t.get('text','').startswith(('与','和','及','或')) and len(t['text'])<=7],
                          overflow=[t['name'] for t in report['textBounds'] if text_overflows(t)],
                          imageFile=str(image.relative_to(tools.ctx.root)),sha256=sha256(image)))
    write_json(tools.folder/'covers/latest.json',dict(source=sha256(source),views=views))
    return views
