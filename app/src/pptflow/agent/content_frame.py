"""Source-verified content frames, empty areas and real native table output. No drawing of a slide."""
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import json, re, unicodedata
from lxml import etree as E
from pptx import Presentation
from .native_template import NS
from .chart_binding import verified_binding, C

A=NS['a']; P=NS['p'];R=NS['r'];TABLE='http://schemas.openxmlformats.org/drawingml/2006/table'

def table_demand(spec,page):
    """Use one grounded full rectangular source. Do not promise capacity for an unspecified grid."""
    blocks=[(d['sourceId'],b) for d in spec.get('documents',[]) if d.get('sourceId') in page.get('sourceIds',[]) for b in d.get('blocks',[]) if b.get('kind')=='table' and b.get('rows')]
    if len(blocks)!=1:raise ValueError('原生表需要一份可定位的源表；不能推断行列容量。')
    source,block=blocks[0];rows=block['rows'];cols=len(rows[0])
    if len(rows)<2 or not cols or any(len(v)!=cols for v in rows):raise ValueError('源表不是完整矩形。')
    hints=str(page.get('visualSuggestion',''))
    no_total=re.search(r'(?:不(?:含|设|需(?:要)?|显示|加|列)|无需|不要|省略)\s*(?:再|单列|单独)?\s*(?:合计|总计)|(?:no|without|omit)\s+(?:a\s+)?(?:grand\s+)?total(?:\s+row)?',hints,re.I)
    total=not no_total and bool(re.search(r'合计|总计|grand total|total row',hints,re.I)) and str(rows[-1][0]).strip().lower() not in ('合计','总计','total','grand total')
    # At least one line per native row; reserve a legible 18-point font (24 logical px),
    # horizontal cell insets, and equal column widths as emitted by the table materializer.
    units=lambda s:sum(1 if unicodedata.east_asian_width(c) in 'WF' else .56 for c in str(s))
    longest=max(units(c) for row in rows for c in row)
    return dict(sourceId=source,sourceRange=(block.get('locator') or {}).get('cell'),gridRows=len(rows)+int(total),gridColumns=cols,
                appendTotal=total,minWidth=round(cols*(24*longest+24),2),minHeight=round((len(rows)+int(total))*32,2),
                rowsDigest=sha256(json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode()).hexdigest())

def source_plan(pack,profile,data,role,sid,table=None):
    from .template_adaptation import _source_nodes
    output={'trend':'chart:line','comparison':'chart:column','table':'table'}[role]
    decl=profile.get('nativeContentSlot');old=profile.get('nativeChartSlot');binding=None
    if decl is not None:
        if not isinstance(decl,dict) or decl.get('sourceKind')!='chart' or decl.get('animationPolicy')!='whole-object-only':
            raise ValueError('内容框来源类型或动画策略未受支持。')
        ident=decl.get('shapeId');kind=decl.get('sourceChartType');allowed=decl.get('allowedOutputs')
        if kind not in ('column','bar','line') or not isinstance(allowed,list):
            raise ValueError('缺少可复核的输入图种或允许的输出类型。')
        if old and (old.get('shapeId')!=ident or 'chart:'+str(old.get('chartType')) not in allowed):
            raise ValueError('新旧原生框声明不一致。')
        if role=='comparison' and 'chart:column' not in allowed and 'chart:bar' in allowed:output='chart:bar'
        if output not in allowed:raise ValueError('原位内容框未声明支持本次输出类型。')
        # The old chartType denotes the authorized *output*. It is not evidence
        # of which chart exists in the source (e.g. original column -> new line).
        expected=output.split(':',1)[1] if output.startswith('chart:') else kind
        binding=verified_binding(pack,dict(profile,nativeChartSlot={'shapeId':ident,'chartType':expected}),data,sid)
    elif old:
        binding=verified_binding(pack,profile,data,sid)
        if not (role=='trend' and binding['chartType']=='line' or role=='comparison' and binding['chartType'] in ('bar','column')):
            raise ValueError('原生图表槽的类型不适合当前数据关系。')
    source=Presentation(BytesIO(data));slide=source.slides[profile['sourceSlide']-1]
    if decl:
        frame=next((sh for sh in slide.shapes if sh.shape_id==ident),None)
        area=frame.chart._chartSpace.find('.//{'+C+'}plotArea') if frame is not None and frame.has_chart else None
        plots=[el for el in area if E.QName(el).namespace==C and E.QName(el).localname.endswith('Chart')] if area is not None else []
        actual=None
        if len(plots)==1:
            plot=plots[0]
            if plot.tag=='{'+C+'}lineChart':actual='line'
            elif plot.tag=='{'+C+'}barChart':
                direction=plot.find('{'+C+'}barDir')
                if direction is not None:actual={'col':'column','bar':'bar'}.get(direction.get('val'))
        if actual!=kind:raise ValueError('原件实际输入图种与内容框声明不符，不能推测动画或转换能力。')
    canvas=pack['adaptation'].get('canvas',[1280,720]);sx=source.slide_width.pt/canvas[0];sy=source.slide_height.pt/canvas[1]
    x,y,w,h=profile['contentBox'];logical=binding['frameBox'] if binding else [x,y,w,h]
    if role=='table':
        if not table or table.get('gridRows',0)<2 or table.get('gridColumns',0)<1:raise ValueError('未冻结来源表格行列。')
        if logical[2]<table['minWidth'] or logical[3]<table['minHeight']:raise ValueError('实际原生区域不足以清晰容纳来源表格行列。')
    text={q['shapeId'] for q in profile.get('foregroundText',())}
    fixed=set(profile.get('preservedBusinessForegroundIds',()))
    left,top,right,bottom=x*sx,y*sy,(x+w)*sx,(y+h)*sy
    # An optional safely removable, local sample is not a permanent obstacle.
    from .template_adaptation import _local_source_ids
    legacy_area=not binding and role!='table';removable=set();occupied=[]
    if legacy_area:
        for n in profile.get('replaceableShapeIds',[]):
            try:_local_source_ids(slide,profile,{n},(left,top,right,bottom),sid)
            except ValueError:continue
            removable.add(n)
    frame_z=None;frame_bounds=None
    if role=='table' and binding:
        frame_z=next(i for i,r in enumerate(slide.shapes) if r.shape_id==binding['shapeId'])
        fx,fy,fw,fh=logical;frame_bounds=fx*sx,fy*sy,(fx+fw)*sx,(fy+fh)*sy
    for z,root in enumerate(slide.shapes):
        if root.shape_id in removable:continue
        for obj,bb,_,_ in _source_nodes(root):
            if obj.shape_type==6 or binding and obj.shape_id==binding['shapeId']:continue
            if not bb:raise ValueError('原页含无法核验的前景范围。')
            if frame_bounds:
                l,t,r,b=bb;fx,fy,fr,fb=frame_bounds
                if l<fr and r>fx and t<fb and b>fy:
                    # An opaque table may hide material that a transparent chart revealed.
                    # Only a blank rectangular panel behind the original frame is a backdrop;
                    # crossing foreground shapes, even textless shapes, are not a free region.
                    backdrop=(z<frame_z and obj.shape_type==1 and int(obj.auto_shape_type) in (1,5)
                              and not obj.text.strip() and l<=fx+sx and t<=fy+sy and r>=fr-sx and b>=fb-sy)
                    if not backdrop:raise ValueError('原位表会遮住其他原生前景，或被其遮挡。')
            if not binding:
                l,t,r,b=bb
                if l<right and r>left and t<bottom and b>top:
                    if not legacy_area:raise ValueError('声明内容区被保留的原生前景占用，不能保证实际可用。')
                    occupied.append((max(l,left),max(t,top),min(r,right),min(b,bottom)))
            if legacy_area:
                # Historical local chart contracts can carry known protected brand objects,
                # editable text roles and layered foreground. The final converted geometry gate
                # still checks the chosen stacking order. No implicit removal is authorized.
                if obj.has_chart or obj.has_table:raise ValueError('已有原生数据对象但未核验绑定许可。')
                if obj.shape_type==13 and root.shape_id not in set(profile.get('protectedTopLevelShapeIds',()))|fixed:raise ValueError('含未声明的前景图片。')
                continue
            if (obj.has_text_frame and obj.text.strip() and obj.shape_id not in text|fixed) or (obj.shape_type==13 and obj.shape_id not in fixed):
                raise ValueError('原页仍有未声明处理方式的样例文字或照片。')
    if role=='table' and not binding:
        raise ValueError('无已核验可承载原生表的内容框；仅有空白区域不是可执行的表格制作声明。')
    if legacy_area:
        mw,mh=80*sx,80*sy
        if not any(xx+mw<=right and yy+mh<=bottom and not any(xx<rr and xx+mw>ll and yy<bb and yy+mh>tt for ll,tt,rr,bb in occupied)
                   for xx in {left,*(b[2] for b in occupied)} for yy in {top,*(b[3] for b in occupied)}):
            raise ValueError('原页的可核验空余区域不足以放置原生数据对象。')
        return {}  # preserve previously frozen unbound-chart overlay shape
    plan={'dataRole':role}
    if binding:
        if role=='table':
            plan['nativeContentBinding']=dict(shapeId=binding['shapeId'],sourceSlide=binding['sourceSlide'],sourceKind='chart',
                outputKind='table',frameBox=binding['frameBox'],animationPolicy='whole-object-only')
        else:plan['nativeChartBinding']=binding
    if table is not None:plan['nativeTableDemand']=table
    return plan

def authored_table(page,binding,demand):
    if (len(page.nativeObjects)!=1 or not page.svg or page.allowFullCanvas or page.replaceShapeIds or
        page.nativeObjects[0].kind!='table' or not page.nativeObjects[0].dataRef):
        raise ValueError('冻结表格框只接受一个来源原生表，不删除原图框或重绘画布。')
    o=page.nativeObjects[0];bb=[o.box.x,o.box.y,o.box.w,o.box.h]
    if any(abs(a-b)>1 for a,b in zip(bb,binding['frameBox'])) or bool(o.tableTotal)!=demand['appendTotal']:
        raise ValueError('表格尺寸或合计策略与冻结能力不符。')
    if o.tableHeaders and len(o.tableHeaders)!=demand['gridColumns']:raise ValueError('表头列数与冻结能力不符。')
    svg=E.fromstring(page.svg.encode(),parser=E.XMLParser(resolve_entities=False,no_network=True))
    marks=[c for c in svg if isinstance(c.tag,str) and E.QName(c).localname not in ('defs','metadata','title','desc')]
    if len(marks)!=1 or marks[0].get('data-workbench-object')!=o.id or len(marks[0]):raise ValueError('绑定页只允许一个空的来源表格占位。')

def native_table_data(root,binding,demand,canvas,actual_size):
    tree=root.find('p:cSld/p:spTree',NS)
    shapes=[c for c in tree if E.QName(c).localname not in ('nvGrpSpPr','grpSpPr')]
    if len(shapes)!=1 or shapes[0].tag!='{'+P+'}graphicFrame':raise ValueError('最终内容须为唯一原生可编辑表，不能用形状或图片替代。')
    frame=shapes[0];gd=frame.find('a:graphic/a:graphicData',NS)
    if (gd is None or gd.get('uri')!=TABLE or len(gd)!=1 or gd[0].tag!='{'+A+'}tbl' or
        any(k.startswith('{'+R+'}') for n in gd.iter() for k in n.attrib)):raise ValueError('原生表结构无效或有未授权外部关系。')
    tr=gd[0].findall('a:tr',NS);grid=gd[0].findall('a:tblGrid/a:gridCol',NS)
    if (len(tr)!=demand['gridRows'] or len(grid)!=demand['gridColumns'] or
        any(len(row.findall('a:tc',NS))!=len(grid) for row in tr)):raise ValueError('实际原生表的行/列与冻结源表不符。')
    off=frame.find('p:xfrm/a:off',NS);ext=frame.find('p:xfrm/a:ext',NS)
    if off is None or ext is None:raise ValueError('实际表格缺少原生尺寸。')
    factors=[canvas[0]/actual_size[0],canvas[1]/actual_size[1]]
    vals=[int(off.get('x'))*factors[0],int(off.get('y'))*factors[1],int(ext.get('cx'))*factors[0],int(ext.get('cy'))*factors[1]]
    if any(abs(a-b)>1 for a,b in zip(vals,binding['frameBox'])):raise ValueError('实际原生表的原点或尺寸与冻结图形框不符。')
    if (abs(sum(int(c.get('w')) for c in grid)*factors[0]-vals[2])>1 or
        abs(sum(int(c.get('h')) for c in tr)*factors[1]-vals[3])>1):raise ValueError('原生表内部网格与冻结图形框尺寸不一致。')
    return deepcopy(gd)
