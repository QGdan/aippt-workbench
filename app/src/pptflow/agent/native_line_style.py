"""Style only new, typed multi-series lines; preserve editable values and the template frame."""
from collections import Counter
from copy import deepcopy
from io import BytesIO
import json,math,re
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
from lxml import etree as E
from pptx import Presentation
from ..runtime import write_bytes,write_json

A="http://schemas.openxmlformats.org/drawingml/2006/main"
C="http://schemas.openxmlformats.org/drawingml/2006/chart"
S="http://www.w3.org/2000/svg"
def tag(ns,key):return '{'+ns+'}'+key
def rgb(color):
    v=str(color).lstrip('#')
    if len(v)==3:v=''.join(c*2 for c in v)
    if not re.fullmatch('[a-fA-F0-9]{6}',v):raise ValueError('折线颜色应为可计算的主题 RGB 色值')
    return tuple(int(v[i:i+2],16) for i in (0,2,4))
def luminance(color):
    def linear(x):
        x=x/255
        return x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4
    return sum(linear(v)*w for v,w in zip(rgb(color),(.2126,.7152,.0722)))
def contrast(a,b):
    x,y=sorted((luminance(a),luminance(b)))
    return (y+.05)/(x+.05)
def readable_color(color,background):
    """Preserve hue; choose nearest black/white tint that clears the actual surface."""
    if contrast(color,background)>=4.5:return color
    channels=rgb(color)
    for pct in range(1,101):
        for target in (0,255):
            candidate='#'+''.join(f'{round(v+(target-v)*pct/100):02X}' for v in channels)
            if contrast(candidate,background)>=4.5:return candidate
    raise ValueError('图表前景与底色无法达到对比要求')

STYLE=(('solid','circle'),('dash','diamond'),('dashDot','square'),('dot','triangle'),('lgDash','x'),('lgDashDot','star'))
def _values(line):
    # Parse whole decimal tokens, not digits inside other values such as 1,560 / 48.7%.
    values=re.findall(r'(?<![\d.,])[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\d.,])|(?<![\d.,])[-+]?\d+(?:\.\d+)?(?![\d.,])',line)
    return Counter(float(x.replace(',','')) for x in values)
def _period_alias(category):
    cat=str(category);result=[cat]
    iso=re.fullmatch(r'\d{4}[-/](0?[1-9]|1[0-2])',cat)
    if iso:result.extend([str(int(iso[1]))+'月',iso[1]+'月'])
    return result
def _endpoint_repeated(categories,series,context):
    # Conservative: one actual visible line binds the period and every end value together.
    aliases=_period_alias(categories[-1]);needed=Counter(float(s['values'][-1])for s in series)
    for line in context:
        for period in aliases:
            if period and period in line and not needed-_values(line.replace(period,' ')):
                return True
    return False

def line_plan(meta,mode,context):
    cats=meta['categories'];series=meta['series'];n=len(cats);k=len(series)
    if k<2 or not n or any(len(s['values'])!=n for s in series):raise ValueError('多系列折线需要一致的类别与数据范围')
    width=float(meta['width']);height=float(meta['height']);values=[float(v) for s in series for v in s['values']]
    if not all(math.isfinite(v) for v in values):raise ValueError('折线值必须是有限数')
    axes=meta.get('axes',{}).get('value',{});low=min(0,min(values));high=max(0,max(values))
    step=axes.get('major_unit')
    if step and step>0:low=math.floor(low/step)*step;high=math.ceil(high/step)*step
    span=max(1.,high-low); ph=max(1.,height-108);pw=max(1.,width-90);spacing=pw/max(1,n-1)
    nearest=min((abs(v-w)*ph/span for i in range(n) for j,v in enumerate([float(s['values'][i])for s in series])
                 for w in [float(s['values'][i])for s in series[j+1:]]), default=math.inf)
    longest=max(len(format(float(v),'g')) for v in values)
    # Units here are the author's 1280x720 logical pixels. A 22px label is 16.5pt.
    crowded=nearest<30 or spacing<max(44,14*longest+12) or n*k*26*max(26,12*longest)>.32*pw*ph
    repeated=_endpoint_repeated(cats,series,context)
    # All is a hard request. Auto keeps all on roomy charts, or non-duplicated endpoints on dense ones.
    indices=([] if mode=='off' else list(range(n)) if mode=='all' or not crowded else
             [0] if repeated or n==1 else [0,n-1])
    # At a shared category, put the larger value above and the smaller below. At crossings the
    # point, not the series index, determines the side. Intermediate marks get side lanes.
    positions=[['t']*n for _ in range(k)]
    for i in indices:
        order=sorted(range(k),key=lambda j:(-float(series[j]['values'][i]),j))
        for rank,j in enumerate(order):
            positions[j][i]='t' if rank==0 or not crowded else 'b' if rank==k-1 else 'l' if rank%2 else 'r'
    return dict(crowded=crowded,endRepeated=repeated,mode=mode,shown=[list(indices)for _ in series],positions=positions,
                labelPt=12 if crowded else 16.5,styles=[STYLE[i%len(STYLE)] for i in range(k)],
                minimumPairGapPx=round(nearest,1),approxCategorySpacingPx=round(spacing,1))

def _child(parent,ns,name,*,val=None):
    node=parent.find(tag(ns,name))
    if node is None:node=E.SubElement(parent,tag(ns,name))
    if val is not None:node.set('val',str(val))
    return node
def _series_style(ser,plan,index):
    dash,symbol=plan['styles'][index]
    sp=ser.find(tag(C,'spPr'))
    if sp is None:raise ValueError('生成的折线缺少系列样式')
    ln=sp.find(tag(A,'ln'))
    if ln is None:raise ValueError('生成的折线缺少线条样式')
    _child(ln,A,'prstDash',val=dash)
    ln.set('w',str(max(25400,int(ln.get('w','0')))))
    marker=ser.find(tag(C,'marker'))
    if marker is None:raise ValueError('生成的折线缺少标记位置')
    for child in list(marker):marker.remove(child)
    _child(marker,C,'symbol',val=symbol);_child(marker,C,'size',val=5)
    # Markers use the same high-contrast color as their line rather than a viewer default.
    color=ln.find('{'+A+'}solidFill')
    if color is not None:
        style=E.SubElement(marker,tag(C,'spPr'));style.append(deepcopy(color));outline=E.SubElement(style,tag(A,'ln'));outline.append(deepcopy(color))
def _labels(ser,default,plan,index):
    if default is None:return
    override=deepcopy(default)
    for d in list(override.findall(tag(C,'dLbl'))):override.remove(d)
    for node in override.iter(tag(A,'defRPr')):node.set('sz',str(round(100*plan['labelPt'])))
    positions=plan['positions'][index];shown=set(plan['shown'][index]); insert=0
    default_pos=Counter(positions[i] for i in sorted(shown)).most_common(1)[0][0] if shown else 't'
    _child(override,C,'dLblPos',val=default_pos)
    for point,where in enumerate(positions):
        # Unlisted values are deleted as *display labels* only. Never touch c:ser/c:val, the cache or the XLSX.
        if point in shown and where==default_pos:continue
        item=E.Element(tag(C,'dLbl'));_child(item,C,'idx',val=point)
        if point not in shown:_child(item,C,'delete',val=1)
        else:
            _child(item,C,'dLblPos',val=where)
            # PowerPoint may enable its other label constituents when a per-point flag is omitted.
            for key in ('showLegendKey','showVal','showCatName','showSerName','showPercent','showBubbleSize'):
                _child(item,C,key,val=1 if key=='showVal' else 0)
        override.insert(insert,item);insert+=1
    # CT_LineSer: marker,dPt*,dLbls?,trendline*,errBars?,cat?,val?,smooth?
    after={tag(C,key) for key in ('trendline','errBars','cat','val','smooth','extLst')}
    idx=next((i for i,node in enumerate(ser)if node.tag in after),len(ser))
    ser.insert(idx,override)
def _style_chart(raw,meta,mode,context):
    doc=E.fromstring(raw);plots=doc.findall('.//'+tag(C,'lineChart'))
    if len(plots)!=1:raise ValueError('新生成的原生折线图与单一图表计划不符')
    plot=plots[0];series=plot.findall(tag(C,'ser'));original=plot.find(tag(C,'dLbls'))
    if len(series)!=len(meta['series']) or any(s.find(tag(C,'dLbls')) is not None for s in series):
        raise ValueError('新折线图的系列或原生数据标签与生成契约不一致')
    plan=line_plan(meta,mode,context)
    for i,ser in enumerate(series):
        _series_style(ser,plan,i);_labels(ser,original,plan,i)
    if original is not None:plot.remove(original)
    return E.tostring(doc,xml_declaration=True,encoding='UTF-8',standalone=True),plan

def _visible_text(project,stem,root,name):
    # Do not treat notes, the input CSV or hidden/template sample text as a visible call-out.
    visible=[''.join(node.itertext()) for node in root.iter(tag(S,'text')) if not any(
        a.get('data-pptx-replace-with') in ('chart','table') for a in node.iterancestors())]
    design=project/'design.json'
    if stem.isdigit() and design.is_file():
        pages=json.loads(design.read_text(encoding='utf-8-sig')).get('pages',[])
        number=int(stem)-1
        if 0<=number<len(pages):
            sid=pages[number].get('slideId','')
            if re.fullmatch('[A-Za-z0-9_.-]+',sid) and sid not in ('.','..'):
                f=project/'pages'/sid/'template.json'
                if f.is_file():
                    d=json.loads(f.read_text(encoding='utf-8-sig'))
                    if any(item.get('id')==name and item.get('kind')=='chart' for item in d.get('nativeObjects',[])):
                        visible+= [str(row['text']) for row in d.get('texts',[]) if row.get('text')]
    return visible

def style_exported_lines(pptx,project):
    """Match only chart frames emitted by the workbench's own typed data marker. No Office roundtrip."""
    project=Path(project);jobs=[]
    for page,file in enumerate(sorted((project/'svg_output').glob('*.svg')),1):
        root=E.fromstring(file.read_bytes(),parser=E.XMLParser(resolve_entities=False,no_network=True))
        for g in root.iter(tag(S,'g')):
            mode=g.get('data-pptflow-line-policy')
            if mode is None:continue
            if mode not in ('all','off','auto') or g.get('data-pptx-replace-with')!='chart':raise ValueError('未知的新折线显示策略')
            data=g.find(tag(S,'metadata'));meta=json.loads(data.text) if data is not None else {}
            if meta.get('type')!='line' or len(meta.get('series',[]))<2 or meta.get('name')!=g.get('id'):
                raise ValueError('新折线标记与元数据不一致')
            jobs.append((page,meta,mode,_visible_text(project,file.stem,root,meta['name'])))
    if not jobs:return
    pres=Presentation(pptx);changes={};receipt=[]
    def all_shapes(shapes):
        for s in shapes:
            if s.shape_type==6:yield from all_shapes(s.shapes)
            else:yield s
    with ZipFile(pptx) as src:
        for page,meta,mode,visible in jobs:
            matches=[s for s in all_shapes(pres.slides[page-1].shapes) if s.name==meta['name'] and s.has_chart]
            if len(matches)!=1:raise ValueError('新折线图与实际导出的原生图框不唯一：'+meta['name'])
            chart=matches[0].chart
            expected=[(s['name'],list(map(float,s['values']))) for s in meta['series']]
            if [(s.name,list(s.values)) for s in chart.series]!=expected:raise ValueError('实际图表与来源系列不一致，不应用展示样式')
            part=str(chart.part.partname).lstrip('/')
            if part in changes:raise ValueError('不同新图框意外共享同一图表引用')
            raw,plan=_style_chart(src.read(part),meta,mode,visible)
            changes[part]=raw;receipt.append(dict(page=page,name=meta['name'],chartPart=part,**plan))
        out=BytesIO()
        with ZipFile(out,'w',ZIP_DEFLATED) as dest:
            for item in src.infolist():dest.writestr(item,changes[item.filename] if item.filename in changes else src.read(item))
    write_bytes(pptx,out.getvalue());write_json(project/'line-readability.json',dict(charts=receipt))
