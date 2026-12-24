"""Verified, single-frame bindings for a native chart already present in an original slide."""
import posixpath, zipfile
from io import BytesIO
from hashlib import sha256
from lxml import etree as E
from .native_template import NS

C='http://schemas.openxmlformats.org/drawingml/2006/chart'
R=NS['r']; P=NS['p']; A=NS['a']
REL='http://schemas.openxmlformats.org/package/2006/relationships'
def _part(archive, part, rid, reltype):
    name=posixpath.join(posixpath.dirname(part),'_rels',posixpath.basename(part)+'.rels')
    if name not in archive.namelist():raise ValueError('缺少部件关系')
    found=[n for n in E.fromstring(archive.read(name)) if n.get('Id')==rid and n.get('Type')==R+'/'+reltype and n.get('TargetMode','Internal')=='Internal']
    if len(found)!=1:raise ValueError('图表或工作簿不属于唯一的内部关系')
    target=found[0].get('Target','')
    path=posixpath.normpath(posixpath.join(posixpath.dirname(part),target)).lstrip('/')
    if not target or path not in archive.namelist():raise ValueError('图表或工作簿关系不可达')
    return path

def frame_ref(root, ident):
    """A single top-level graphicFrame containing exactly one native chart reference."""
    tree=root.find('p:cSld/p:spTree',NS)
    if tree is None or len([x for x in tree.iter('{'+P+'}cNvPr') if x.get('id')==str(ident)])!=1:
        raise ValueError('原生图表框编号不是唯一')
    fs=[f for f in tree.findall('p:graphicFrame',NS) if f.find('p:nvGraphicFramePr/p:cNvPr',NS) is not None and f.find('p:nvGraphicFramePr/p:cNvPr',NS).get('id')==str(ident)]
    if len(fs)!=1:raise ValueError('需要顶层原生图表框')
    f=fs[0];g=f.find('a:graphic/a:graphicData',NS)
    if g is None or g.get('uri')!=C or len(g)!=1 or g[0].tag!='{'+C+'}chart' or not g[0].get('{'+R+'}id'):
        raise ValueError('原生图形不是单一可绑定图表')
    rid=g[0].get('{'+R+'}id')
    if sum(v==rid and k.startswith('{'+R+'}') for n in root.iter() for k,v in n.attrib.items())!=1:
        raise ValueError('原生图表关系被同页其他对象共用')
    return f,rid

def verified_binding(pack,profile,data,sid):
    slot=profile.get('nativeChartSlot')
    if not isinstance(slot,dict):raise ValueError(f'{sid}：缺少已登记的原生图表槽。')
    ident=slot.get('shapeId');kind=slot.get('chartType')
    if (type(ident)is not int or ident<=0 or ident not in profile.get('replaceableShapeIds',[]) or ident in profile.get('protectedTopLevelShapeIds',[]) or kind not in ('line','column','bar')):
        raise ValueError(f'{sid}：原生图表槽与适配声明冲突。')
    if sha256(data).hexdigest()!=pack.get('adaptation',{}).get('sourceSha256'):raise ValueError(f'{sid}：原生图表槽原件指纹不符。')
    with zipfile.ZipFile(BytesIO(data)) as z:
        pres='ppt/presentation.xml'; deck=E.fromstring(z.read(pres))
        pages=deck.findall('p:sldIdLst/p:sldId',NS);num=profile['sourceSlide']
        if not 1<=num<=len(pages):raise ValueError('原件没有该页')
        part=_part(z,pres,pages[num-1].get('{'+R+'}id'),'slide');root=E.fromstring(z.read(part))
        frame,rid=frame_ref(root,ident)
        chart=_part(z,part,rid,'chart');cx=E.fromstring(z.read(chart))
        external=cx.findall('{'+C+'}externalData')
        if len(external)!=1:raise ValueError('原页图表未绑定一个内嵌工作簿')
        _part(z,chart,external[0].get('{'+R+'}id'),'package')
        timing=root.find('p:timing',NS)
        if timing is not None:
            for n in timing.iter():
                if not any(E.QName(k).localname.lower()=='spid' and v==str(ident) for k,v in n.attrib.items()):continue
                if n.tag=='{'+P+'}spTgt' and not len(n):continue
                if n.tag=='{'+P+'}bldGraphic' and len(n)==1 and n[0].tag=='{'+P+'}bldAsOne' and not len(n[0]):continue
                raise ValueError(f'{sid}：图表含序列、点或未识别动画，只支持整对象绑定。')
        xf=frame.find('p:xfrm',NS);size=deck.find('p:sldSz',NS)
        if xf is None or size is None or any(xf.get(k,'0') not in ('0','false') for k in ('rot','flipH','flipV')):raise ValueError('原图表框几何不可核验')
        off=xf.find('a:off',NS);ext=xf.find('a:ext',NS)
        if off is None or ext is None:raise ValueError('原图表框缺少边界')
        w,h=pack['adaptation'].get('canvas',[1280,720]);sx=w/int(size.get('cx'));sy=h/int(size.get('cy'))
        x,y,cw,ch=[int(el.get(k))*m for el,k,m in [(off,'x',sx),(off,'y',sy),(ext,'cx',sx),(ext,'cy',sy)]]
        box=profile.get('contentBox')
        if not box or len(box)!=4 or min(cw,ch)<=0 or x<box[0]-.5 or y<box[1]-.5 or x+cw>box[0]+box[2]+.5 or y+ch>box[1]+box[3]+.5:
            raise ValueError(f'{sid}：原图表框不在许可内容区内。')
        return dict(shapeId=ident,chartType=kind,sourceSlide=num,frameBox=[round(v,3) for v in (x,y,cw,ch)])

def check_authored(page,binding):
    if (not page.svg or len(page.nativeObjects)!=1 or page.nativeObjects[0].kind!='chart' or
            page.nativeObjects[0].chartType!=binding['chartType'] or not page.nativeObjects[0].dataRef or
            page.replaceShapeIds not in ([],[binding['shapeId']]) or page.allowFullCanvas):
        raise ValueError(f'{page.slideId}：本页须原位绑定指定类型与来源数据的一个原生图表，不移除其他对象。')
    root=E.fromstring(page.svg.encode(),parser=E.XMLParser(resolve_entities=False,no_network=True))
    shapes=[c for c in root if isinstance(c.tag,str) and E.QName(c).localname not in ('defs','metadata','title','desc')]
    if len(shapes)!=1 or shapes[0].get('data-workbench-object')!=page.nativeObjects[0].id or len(shapes[0]):
        raise ValueError(f'{page.slideId}：原位图表页只能提交该数据对象的一个空占位。')

def output_chart(archive,part,root,binding):
    tree=root.find('p:cSld/p:spTree',NS)
    shapes=[x for x in tree if x.tag not in ('{'+P+'}nvGrpSpPr','{'+P+'}grpSpPr')]
    if len(shapes)!=1:raise ValueError('原位绑定只能包含一个最终原生图表')
    nv=shapes[0].find('p:nvGraphicFramePr/p:cNvPr',NS)
    if nv is None:raise ValueError('未生成原生图表')
    _,rid=frame_ref(root,int(nv.get('id')))
    chart=_part(archive,part,rid,'chart');doc=E.fromstring(archive.read(chart))
    plots=doc.findall('.//{'+C+'}plotArea')
    kinds=[o for plot in plots for o in plot if isinstance(o.tag,str) and E.QName(o).localname.endswith('Chart')]
    expected='lineChart' if binding['chartType']=='line' else 'barChart'
    if len(kinds)!=1 or kinds[0].tag!='{'+C+'}'+expected or not kinds[0].findall('{'+C+'}ser'):raise ValueError('生成的图表类型或系列与冻结槽不符')
    if expected=='barChart':
        mode=kinds[0].find('{'+C+'}barDir')
        if mode is None or mode.get('val')!=('bar' if binding['chartType']=='bar' else 'col'):raise ValueError('图表方向与冻结槽不符')
    ex=doc.findall('{'+C+'}externalData')
    if len(ex)!=1:raise ValueError('新图表未绑定唯一内嵌工作簿')
    _part(archive,chart,ex[0].get('{'+R+'}id'),'package')
    return chart


def publication_binding_args(folder, pages, selections):
    """Build Office-import bindings from frozen frame identities, not a template's display names."""
    from ..runtime import read_json
    from .native_workspace import export_bindings
    from .table_lineage import publication_table
    legacy, frames, tables = {}, {}, {}
    for page in pages:
        sid = page['slideId']
        authored = folder/'pages'/sid/'authored.json'
        author = read_json(authored) if authored.is_file() else {}
        objects = author.get('nativeObjects', [])
        charts = [obj for obj in objects if obj['kind'] == 'chart']
        selected = (selections or {}).get(sid) or {}
        slot = selected.get('nativeChartBinding')
        receipt_file = folder/'pages'/sid/'template.json'
        receipt = read_json(receipt_file) if receipt_file.is_file() else {}
        saved = receipt.get('layoutSelection') or {}
        table = publication_table(page, selected, receipt, author)
        if table is not None:
            tables[sid] = table
            continue
        if slot is None:
            if saved.get('nativeChartBinding'):
                raise ValueError(f'CHART_SOURCE_BINDING: {sid} 缺少与已制作原生图框对应的冻结来源承诺')
            legacy[sid] = {obj['id']: obj['dataRef'] for obj in charts}
            continue
        signature = lambda obj: (obj.get('id'),obj.get('chartType'),obj.get('dataRef'))
        saved_charts = [signature(obj) for obj in receipt.get('nativeObjects',[]) if obj.get('kind')=='chart']
        if (saved != selected or receipt.get('slideId') != sid or
                receipt.get('sourceSlide') != slot.get('sourceSlide') or selected.get('sourceSlide') != slot.get('sourceSlide') or
                [signature(obj) for obj in charts] != saved_charts):
            raise ValueError(f'CHART_SOURCE_BINDING: {sid} 制作收据与冻结的原页、图框或来源不符')
        if (len(charts) != 1 or not charts[0].get('dataRef') or
                charts[0].get('chartType') != slot['chartType']):
            raise ValueError(f'CHART_SOURCE_BINDING: {sid} 缺少与冻结原框对应的唯一作者数据图表')
        frames[sid] = dict(shapeId=slot['shapeId'], chartType=slot['chartType'], dataRef=charts[0]['dataRef'])
    options = dict(dataset_bindings=export_bindings(folder, pages, legacy))
    if frames: options['frozen_chart_bindings'] = frames
    if tables: options['frozen_table_bindings'] = tables
    return options
