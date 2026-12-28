"""Resolve real template contracts and materialize typed native object requests."""
from copy import deepcopy
from pathlib import Path
from typing import Literal
import json
import sys
from functools import lru_cache
from decimal import Decimal
from lxml import etree as E
from pydantic import Field
from ..contracts import Model,Id,Box,contained
from ..runtime import APP,run,write_json
from ..template_library import prototype as template_svg,render_colors

VENDOR=APP/'vendor/ppt-master'
SVG='http://www.w3.org/2000/svg'
def tag(name):return '{'+SVG+'}'+name
def xml(text):return E.fromstring(text.encode('utf-8'),E.XMLParser(resolve_entities=False,no_network=True))

def expand_group_markers(root,inherited=None):
    """Materialize SVG presentation-attribute inheritance for the native exporter."""
    inherited=dict(inherited or {});changed=0
    local=E.QName(root).localname
    if local in ('g','svg'):
        for key in ('marker-start','marker-mid','marker-end'):
            if key in root.attrib:inherited[key]=root.attrib.pop(key);changed+=1
    elif local in ('line','path','polyline','polygon'):
        for key,value in inherited.items():
            if key not in root.attrib:root.set(key,value)
    for child in root:
        if isinstance(child.tag,str):changed+=expand_group_markers(child,inherited)
    return changed


class NativeObject(Model):
    id:Id
    kind:Literal['preset','icon','chart','table']
    box:Box
    preset:str=''
    icon:str=''
    dataRef:str=''
    chartType:Literal['column','line']='column'
    showValues:bool=True
    lineValueLabels:Literal['auto','all']=Field(default='auto',description='For a multi-series line chart, use all if every point must have a visible value label. Auto can use readable anchors on crowded curves. showValues=false hides all labels.',exclude_if=lambda v:v=='auto')
    majorUnit:float|None=Field(default=None,gt=0)
    axisTitle:str=''
    categoryLabel:str=''
    includePeriod:bool=True
    tableHeaders:list[str]=Field(default_factory=list,max_length=12)
    tableTotal:bool=Field(default=False,description='Append a computed total row for additive numeric amounts only; keep the original dataset unchanged.')
    fill:str='#246B98'
    stroke:str='none'


@lru_cache(maxsize=1)
def object_catalog():
    names=['arrow-right','arrows-exchange','bulb','chart-bar','chart-line','check','circle-check','database','file-text','heart','hierarchy','lock','network','report','search','settings','shield-check','target','users','world']
    icons=[f'tabler-outline/{n}' for n in names if (VENDOR/'templates/icons/tabler-outline'/f'{n}.svg').is_file()]
    presets=run([sys.executable,'-X','utf8',VENDOR/'scripts/preset_shape_svg.py','list'],timeout=30).stdout.splitlines()
    return dict(icons=icons,presets=presets)


def template_contract(path,prototype_svg=None):
    root=xml(prototype_svg if prototype_svg is not None else template_svg(path))
    return dict(identity={k:v for k,v in root.attrib.items() if k.startswith('data-pptx-')},
        slots=[dict(id=e.get('id'),type=e.get('data-pptx-placeholder'),bounds=e.get('data-pptx-bounds'),carrierTag=E.QName(next(c for c in e if c.get('data-pptx-carrier')=='true')).localname) for e in root if e.get('data-pptx-placeholder')])


def apply_template(svg,path,prototype_svg=None,theme=None):
    """Keep actual fixed layers and slot identities; page content remains native."""
    authored=xml(svg);prototype=xml(prototype_svg if prototype_svg is not None else template_svg(path))
    contract=template_contract(path,prototype_svg)
    groups={e.get('id'):e for e in authored if e.get('data-pptx-placeholder')}
    expected={s['id'] for s in contract['slots']}
    if set(groups)!=expected:raise ValueError('模板槽位必须完整且匹配：'+', '.join(sorted(expected)))
    root=E.Element(tag('svg'),nsmap={None:SVG});root.attrib.update(dict(width='1280',height='720',viewBox='0 0 1280 720',lang='zh-CN'))
    root.set('font-family',authored.get('font-family','Microsoft YaHei'))
    root.attrib.update(contract['identity'])
    for element in prototype:
        if E.QName(element).localname=='defs' or element.get('data-pptx-layer') in ('master','layout'):root.append(deepcopy(element))
    fixed={e.get('id') for e in root if e.get('id')}
    for element in authored:
        if element.get('data-pptx-layer') in ('master','layout') or element.get('id') in fixed:continue
        if E.QName(element).localname=='rect' and element.get('x','0')=='0' and element.get('y','0')=='0' and element.get('width')=='1280' and element.get('height')=='720':continue
        if element.get('data-pptx-placeholder'):
            original=next(e for e in prototype if e.get('id')==element.get('id'));element.attrib.update(original.attrib)
            carriers=[e for e in element if e.get('data-pptx-carrier')=='true']
            wanted=next(s for s in contract['slots'] if s['id']==element.get('id'))
            if len(carriers)!=1 or E.QName(carriers[0]).localname!=wanted['carrierTag']:raise ValueError('模板槽位应有一个匹配的原生carrier：'+wanted['id'])
        if theme:
            carrier=next((e for e in prototype if e.get('id')==element.get('id')),None)
            font=None
            if carrier is not None:
                text=next((e for e in carrier if E.QName(e).localname=='text'),None)
                if text is not None:font=text.get('font-family')
            for node in element.iter():
                if E.QName(node).localname in ('text','tspan'):
                    inherited=next((parent.get('font-family') for parent in node.iterancestors() if parent.get('font-family')),None)
                    requested=(font or node.get('font-family') or inherited or '').split(',')[0].strip(' "\'')
                    node.set('font-family',requested if requested in theme['typography'].values() else theme['typography']['body'])
        root.append(element)
    if theme:root.set('font-family',theme['typography']['body'])
    text=''.join(root.itertext())
    if '{{' in text:raise ValueError('模板占位文字尚未替换')
    return E.tostring(root,encoding='unicode')


def export_bindings(project,pages,bindings):
    value=deepcopy(bindings)
    for index,page in enumerate(pages,1):
        path=project/'svg_output'/f'{index:03d}.svg'
        if not path.is_file():continue
        current=value.get(page['slideId'],{});root=xml(path.read_text(encoding='utf-8'))
        for slot in root:
            if slot.get('data-pptx-placeholder')!='chart':continue
            for metadata in slot.iter(tag('metadata')):
                name=json.loads(metadata.text)['name']
                if name in current:current[slot.get('id')+' Placeholder Carrier']=current[name]
    return value


def element(parent,name,**attributes):
    return E.SubElement(parent,tag(name),{k.replace('_','-'):str(v) for k,v in attributes.items()})


def common_axis(items):
    """Derive bounds from the union of the plotted values, never from user-entered extrema."""
    from math import ceil, floor, log10
    signatures = {(d.get('unit'),tuple(s['name'] for s in d['series'])) for d in items}
    if len(items)<2 or len(signatures)!=1 or not items[0].get('unit'):
        raise ValueError('共同刻度需要至少两张同单位、同系列口径的图表')
    values = [float(v) for d in items for s in d['series'] for v in s['values']]
    low,high = min(0,min(values)),max(0,max(values))
    raw = (high-low)/5 or 1
    decade = 10**floor(log10(raw))
    step = next(f*decade for f in (1,2,2.5,5,10) if f*decade>=raw)
    return dict(minimum=floor(low*1.08/step)*step,maximum=ceil(high*1.08/step)*step or (step if not low else 0),
                major_unit=step)


def data_object(item,data,theme=None,shared=None,*,plain_total=False):
    b=item.box;x,y,w,h=b.x,b.y,b.w,b.h
    if min(w,h)<80:raise ValueError('数据对象的显示区域过小')
    root=E.Element(tag('g'),id=item.id,nsmap={None:SVG});root.set('data-pptx-bounds',f'{x} {y} {w} {h}');root.set('data-pptx-replace-with',item.kind)
    root.set('data-pptx-native-authority','json')
    required=(('soft',) if item.tableTotal else ()) if item.kind=='table' else ('tertiary',)
    colors=render_colors(theme,*required) if theme else dict(paper='#FFFFFF',surface='#FFFFFF',ink='#193746',muted='#91A4AE',line='#CBD5E1',soft='#E2E8F0',accent=item.fill,secondary='#91B1C7',tertiary='#C89036',inverse='#FFFFFF')
    font=theme['typography']['body'] if theme else 'Microsoft YaHei';size=24 if theme else 20
    if item.kind=='table':
        def display(value):return str(int(value)) if float(value).is_integer() else str(value)
        period=[str(data['period'])] if item.includePeriod and data.get('period') else []
        rows=[[str(category),*[display(s['values'][i]) for s in data['series']],*period] for i,category in enumerate(data['categories'])]
        headers=[item.categoryLabel or data.get('categoryLabel') or '类别']+[s['name'] for s in data['series']]+(['报告期'] if period else [])
        if item.tableHeaders:
            if len(item.tableHeaders)!=len(headers):raise ValueError('tableHeaders必须与实际表格列数一致')
            headers=item.tableHeaders
        if item.tableTotal:rows.append(['合计',*[display(sum(Decimal(str(v)) for v in s['values'])) for s in data['series']],*period])
        metadata=dict(schema='ppt-master.semantic-table.v2',name=item.id,x=x,y=y,width=w,height=h,strict_grid=True,columns=[dict(text=v) for v in headers],rows=rows,style=dict(font_family=font,font_size=size,header_font_size=size,header_fill=colors['accent'] if theme else colors['soft'],header_text=colors['inverse'] if theme else colors['ink'],body_fill=colors['surface'],body_text=colors['ink'],border_color=colors['line'],border_width=1))
        metadata['columns']=[dict(text=v,align='r' if c else 'l') for c,v in enumerate(headers)]
        metadata['rows']=[[dict(text=v,align='r' if c else 'l') for c,v in enumerate(row)] for row in rows]
        if item.tableTotal:
            for c,cell in enumerate(metadata['rows'][-1]):cell.update(bold=not plain_total or c==0,fill=colors['soft'])
        cells=[headers,*rows];cw=w/len(cells[0]);rh=h/len(cells)
        for r,row in enumerate(cells):
            for c,value in enumerate(row):
                total=item.tableTotal and r==len(cells)-1
                element(root,'rect',x=x+c*cw,y=y+r*rh,width=cw,height=rh,fill=metadata['style']['header_fill'] if r==0 else colors['soft'] if total else colors['surface'],stroke=colors['line'])
                node=element(root,'text',x=x+(c+1)*cw-12 if c else x+12,y=y+r*rh+rh*.6,font_size=size,font_family=font,font_weight='bold' if total and (not plain_total or c==0) else 'normal',text_anchor='end' if c else 'start',fill=metadata['style']['header_text'] if r==0 else colors['ink']);node.text=value
    else:
        series_colors=[colors[k] for k in ('accent','secondary','tertiary')]
        multi_line=item.chartType=='line' and len(data['series'])>1
        if multi_line:
            from .native_line_style import readable_color
            surface=colors.get('surface','#FFFFFF')
            series_colors=[readable_color(v,surface) for v in series_colors]
            root.set('data-pptflow-line-policy',item.lineValueLabels if item.showValues else 'off')
        values=[v for s in data['series'] for v in s['values']]
        style=dict(colors=series_colors,font_family=font,font_size=20 if theme else 18,text_color=colors['ink'])
        if theme:style.update(chart_area_fill=colors['surface'],plot_area_fill=colors['surface'],grid_color=colors['line'],axis_color=colors['line'])
        # Office clips the two columns/category labels below a top key in these short
        # template slots. A side key preserves the metric and gives height back to the plot.
        legend='top' if theme else 'bottom'
        if (theme and item.chartType=='column' and len(data['series'])==1 and
                len(data['categories'])==2 and w>=360 and h<=96):
            legend='right'
        metadata=dict(name=item.id,x=x,y=y,width=w,height=h,type=item.chartType,categories=data['categories'],series=data['series'],show_legend=True,legend_position=legend,style=style)
        metadata['data_labels']=dict(show_value=True,font_size=22,number_format='General') if item.showValues else False
        if item.majorUnit:metadata['axes']=dict(value=dict(major_unit=item.majorUnit))
        if multi_line:
            style.update(chart_area_fill=surface,plot_area_fill=surface)
            scale=metadata.setdefault('axes',{}).setdefault('value',{})
            if min(values)>=0:scale['minimum']=0
            elif max(values)<=0:scale['maximum']=0
        if item.axisTitle:metadata['axis_titles']=dict(value=item.axisTitle)
        minimum=min(0,min(values));maximum=max(max(values),1)
        if shared:
            metadata['axes'] = dict(value=shared)
            minimum,maximum = shared['minimum'],shared['maximum']
        left=x+44;top=y+30;plotw=w-64;ploth=h-100;count=len(data['categories']);series_count=len(data['series']);baseline=top+ploth-(0-minimum)/(maximum-minimum)*ploth
        element(root,'line',x1=left,y1=baseline,x2=left+plotw,y2=baseline,stroke=colors['muted'])
        for series_index,series in enumerate(data['series']):
            color=series_colors[series_index%len(series_colors)];points=[]
            for i,value in enumerate(series['values']):
                px=left+(i+.5)*plotw/count;py=top+ploth-(value-minimum)/(maximum-minimum)*ploth
                if item.chartType=='column':
                    bw=plotw/count/(series_count+1);element(root,'rect',x=px+(series_index-series_count/2)*bw,y=min(py,baseline),width=bw*.85,height=max(.1,abs(baseline-py)),fill=color)
                else:points.append(f'{px},{py}');element(root,'circle',cx=px,cy=py,r=4,fill=color)
            if points:element(root,'polyline',points=' '.join(points),fill='none',stroke=color,stroke_width=3)
        for i,category in enumerate(data['categories']):
            node=element(root,'text',x=left+(i+.5)*plotw/count,y=top+ploth+28,text_anchor='middle',font_size=18,font_family=font,fill=colors['ink']);node.text=category
        for i,series in enumerate(data['series']):
            node=element(root,'text',x=x+20+i*w/series_count,y=y+h-10,font_size=18,font_family=font,fill=colors['ink']);node.text=series['name']
    node=E.Element(tag('metadata'),type='application/json');node.text=json.dumps(metadata,ensure_ascii=False);root.insert(0,node)
    return root


def materialize_objects(svg,requests,datasets,folder,config,theme=None,*,allow_shared=False,plain_total=False):
    root=xml(svg);known={d['datasetId']:d for d in datasets};receipts=[]
    if len({item.id for item in requests})!=len(requests):raise ValueError('原生对象请求ID应唯一')
    ids = set(root.xpath('//*[@data-workbench-scale="shared"]/@data-workbench-object')) if allow_shared else set()
    common = None
    if ids:
        linked = [item for item in requests if item.id in ids]
        if any(i.kind!='chart' or i.dataRef not in known for i in linked) or len({i.chartType for i in linked})!=1:
            raise ValueError('共同刻度只能用于同类型的已登记图表')
        common = common_axis([known[i.dataRef] for i in linked])
    for item in requests:
        markers=root.xpath('//*[@data-workbench-object=$id]',id=item.id)
        if len(markers)!=1:raise ValueError('原生对象须有一个实际位置标记：'+item.id)
        marker=markers[0];b=item.box
        if b.x+b.w>1280 or b.y+b.h>720:raise ValueError('原生对象超出画布')
        if item.kind=='preset':
            result=run([config['python'],'-X','utf8',VENDOR/'scripts/preset_shape_svg.py','render',item.preset,'--id',item.id,'--frame',b.x,b.y,b.w,b.h,'--fill',item.fill,'--stroke',item.stroke],timeout=30)
            node=xml(result.stdout)
        elif item.kind=='icon':
            source=contained(VENDOR/'templates/icons',item.icon+'.svg');icon=xml(source.read_text(encoding='utf-8'));vx,vy,vw,vh=map(float,icon.get('viewBox','0 0 24 24').split())
            node=E.Element(tag('g'),id=item.id,transform=f'translate({b.x} {b.y}) scale({b.w/vw} {b.h/vh}) translate({-vx} {-vy})')
            for key in ('fill','stroke','stroke-width','stroke-linecap','stroke-linejoin'):
                if icon.get(key):node.set(key,icon.get(key))
            for child in icon:
                if isinstance(child.tag,str):node.append(deepcopy(child))
            for e in node.iter():
                for k,v in list(e.attrib.items()):
                    if v=='currentColor':e.set(k,item.fill)
        else:
            if item.dataRef not in known:raise ValueError('图表或表格必须引用已有数据集：'+item.dataRef)
            node=data_object(item,known[item.dataRef],theme,common if item.id in ids else None,plain_total=plain_total)
        if marker.get('data-pptx-carrier'):node.set('data-pptx-carrier','true')
        marker.getparent().replace(marker,node);receipts.append(dict(id=item.id,kind=item.kind,dataRef=item.dataRef or None,resource=item.preset or item.icon or None))
    if root.xpath('//*[@data-workbench-object]'):raise ValueError('存在未实现的原生对象标记')
    markers=expand_group_markers(root)
    write_json(folder/'native-tools.json',dict(objects=receipts,expandedGroupMarkerAttributes=markers))
    return E.tostring(root,encoding='unicode')
