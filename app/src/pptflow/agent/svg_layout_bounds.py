"""Bind @26 free SVG regions to the geometry the real converter actually emitted."""
import math
from pathlib import Path
from pptx import Presentation
from .native_template import NS
from ..runtime import read_json,write_json,sha256

A='{'+NS['a']+'}';P='{'+NS['p']+'}';MC='{http://schemas.openxmlformats.org/markup-compatibility/2006}'
IDENTITY=(1.,0.,0.,1.,0.,0.)
# Logical design px on a 1280×720 page; unrelated to raster size or font size.
TOLERANCE_PX=1.0

def group_requests(direction_by_id,pages,folder,canvas):
    """Free groups and source-verified narrative strips; legacy local fixtures and bound content are untouched."""
    out={}
    for number,row in enumerate(pages,1):
        sid=row['slideId'];bp=(direction_by_id.get(sid) or {}).get('blueprint') or {}
        if not bp.get('layoutPlan') or not any(q.get('newIds') for q in bp['layoutPlan']['flow']):continue
        if bp.get('pageMode')!='svg-native':
            path=folder/'pages'/sid/'template.json'
            if bp.get('pageMode')!='template' or not path.is_file() or not (read_json(path).get('layoutSelection') or {}).get('narrativeBinding'):continue
        authored=read_json(folder/'pages'/sid/'authored.json')
        objects={o['id'] for o in authored.get('nativeObjects',[])}
        zones={key:v['box'] for v in bp['layoutPlan']['flow'] for key in v.get('newIds',()) if key not in objects}
        if zones:out[f'{number:03d}.svg']=dict(slideId=sid,canvas=list(canvas),regions=zones)
    return out

def _mul(x,y):
    a,b,c,d,e,f=x;g,h,i,j,k,l=y
    return a*g+c*h,b*g+d*h,a*i+c*j,b*i+d*j,a*k+c*l+e,b*k+d*l+f
def _shift(x,y):return (1.,0.,0.,1.,x,y)
def _orient(xf,x,y,w,h):
    angle=math.radians(int(xf.get('rot','0'))/60000);co,si=math.cos(angle),math.sin(angle)
    fx=-1 if xf.get('flipH') in ('1','true') else 1
    fy=-1 if xf.get('flipV') in ('1','true') else 1
    return _mul(_shift(x+w/2,y+h/2),_mul((co*fx,si*fx,-si*fy,co*fy,0.,0.),_shift(-x-w/2,-y-h/2)))
def _pair(xf,name,keys):
    e=xf.find(A+name)
    if e is None:raise ValueError('转换后对象缺少可核验的原生变换')
    return tuple(int(e.attrib[k]) for k in keys)
def _desc(e):
    """Select one MC rendering branch; never count both the native and fallback image."""
    for child in e:
        if child.tag==MC+'AlternateContent':
            branch=child.find(MC+'Choice')
            if branch is None:branch=child.find(MC+'Fallback')
            if branch is not None:yield from _desc(branch)
        elif child.tag in (P+'sp',P+'cxnSp',P+'pic',P+'graphicFrame',P+'grpSp'):yield child

def _visible(leaf):
    if leaf.tag!=P+'sp' or any((t.text or '').strip() for t in leaf.iter(A+'t')):return True
    pr=leaf.find(P+'spPr')
    if pr is None or pr.find(A+'noFill') is None or leaf.find(P+'style') is not None:return True
    ln=pr.find(A+'ln')
    return ln is not None and ln.find(A+'noFill') is None

def _native_ink(shape,affine):
    """Real DrawingML leaf frames, through group child-space scale, translation, flips and rotation."""
    nv=next((n.find(P+'cNvPr') for n in shape if isinstance(n.tag,str) and n.tag.startswith(P+'nv') and n.find(P+'cNvPr') is not None),None)
    if nv is None:raise ValueError('转换后缺少原生对象编号')
    if nv.get('hidden') in ('1','true'):return []
    group=shape.tag==P+'grpSp';xf=shape.find(P+'grpSpPr/'+A+'xfrm') if group else (shape.find(P+'xfrm') if shape.tag==P+'graphicFrame' else shape.find(P+'spPr/'+A+'xfrm'))
    if xf is None:raise ValueError('转换后缺少原生对象范围')
    x,y=_pair(xf,'off',('x','y'));w,h=_pair(xf,'ext',('cx','cy'))
    if min(w,h)<0:raise ValueError('原生对象范围无效')
    matrix=_mul(affine,_orient(xf,x,y,w,h))
    if group:
        cx,cy=_pair(xf,'chOff',('x','y'));cw,ch=_pair(xf,'chExt',('cx','cy'))
        if (cw<=0 and w>0) or (ch<=0 and h>0):raise ValueError('不能证明组内坐标比例')
        sx=w/cw if cw else 1.;sy=h/ch if ch else 1.
        m=_mul(matrix,(sx,0.,0.,sy,x-sx*cx,y-sy*cy))
        return [v for child in _desc(shape) for v in _native_ink(child,m)]
    if not _visible(shape):return []
    # A surviving visible stroke may run past the path centre, even for a vertical/horizontal line.
    ln=shape.find(P+'spPr/'+A+'ln');pad=int(ln.get('w','0'))/2 if ln is not None and ln.find(A+'noFill') is None else 0
    xx=(x-pad,x+w+pad);yy=(y-pad,y+h+pad);a,b,c,d,e,f=matrix
    # A flat-ended segment projects only along its normal. The exporter
    # gives zero-height paths a nonzero transform, so read the actual path.
    if pad and ln.get('cap')=='flat' and ln.find(A+'headEnd') is None and ln.find(A+'tailEnd') is None:
        paths=shape.findall(P+'spPr/'+A+'custGeom/'+A+'pathLst/'+A+'path')
        if len(paths)==1 and [n.tag for n in paths[0]]==[A+'moveTo',A+'lnTo']:
            path=paths[0]
            pw,ph=int(path.get('w','0')),int(path.get('h','0'))
            if pw>0 and ph>0:
                points=[(x+w*int(pt.get('x'))/pw,y+h*int(pt.get('y'))/ph) for pt in path.iter(A+'pt')]
                if len(points)==2:
                    (x1,y1),(x2,y2)=points
                    if y1==y2 and x1!=x2:xx=(x1,x2);yy=(y1-pad,y1+pad)
                    if x1==x2 and y1!=y2:xx=(x1-pad,x1+pad);yy=(y1,y2)
    pts=[(a*u+c*v+e,b*u+d*v+f) for u in xx for v in yy]
    return [(int(nv.get('id')),(min(z[0] for z in pts),min(z[1] for z in pts),max(z[0] for z in pts),max(z[1] for z in pts)))]

def verify_converted_groups(pptx,trace_file,requests,receipt):
    """Use the converter's own SVG ID -> actual shape ID receipt, including flattened one-child groups."""
    result={'status':'blocked','converterPptxSha256':sha256(pptx),'toleranceLogicalPx':TOLERANCE_PX,'regions':[]}
    try:
        trace=read_json(trace_file);result['traceSha256']=sha256(trace_file)
        if Path(trace['output']).resolve()!=Path(pptx).resolve():raise ValueError('转换收据与实际输出不一致')
        prs=Presentation(pptx)
        if len(prs.slides)!=trace.get('slide_count'):raise ValueError('转换收据页数与实际输出不符')
        violations=[]
        for source,req in requests.items():
            hits=[v for v in trace['slides'] if Path(v['svg']).name==source]
            if len(hits)!=1:raise ValueError('转换后不能唯一定位语义组所属页 '+source)
            row=hits[0];slide=prs.slides[row['slide_num']-1];cw,ch=req['canvas'];sx,sy=cw/prs.slide_width,ch/prs.slide_height
            roots={}
            for obj in _desc(slide._element.find(P+'cSld/'+P+'spTree')):
                nv=next((n.find(P+'cNvPr') for n in obj if isinstance(n.tag,str) and n.tag.startswith(P+'nv') and n.find(P+'cNvPr') is not None),None)
                if nv is not None:roots.setdefault(int(nv.attrib['id']),[]).append(obj)
            for key,box in req['regions'].items():
                events=[v for v in row['events'] if v.get('id')==key and v.get('tag')=='g' and v.get('decision')=='native']
                if len(events)!=1 or not events[0].get('bounds_emu') or len(roots.get(events[0].get('shape_id'),[]))!=1:
                    raise ValueError(f"{req['slideId']} / {key}: 无法由实际转换收据唯一核验语义组")
                sid=events[0]['shape_id'];leaves=_native_ink(roots[sid][0],IDENTITY)
                if not leaves:raise ValueError(f"{key}: 转换后没有可见原生内容")
                l,t,r,b=min(v[0] for _,v in leaves)*sx,min(v[1] for _,v in leaves)*sy,max(v[2] for _,v in leaves)*sx,max(v[3] for _,v in leaves)*sy
                actual=[l,t,r-l,b-t];x,y,w,h=box;e=TOLERANCE_PX
                bad=[n for n,(l0,t0,r0,b0) in leaves if l0*sx<x-e or t0*sy<y-e or r0*sx>x+w+e or b0*sy>y+h+e]
                result['regions'].append(dict(slideId=req['slideId'],groupId=key,shapeId=sid,planBox=box,actualBox=[round(v,3) for v in actual],visibleLeafCount=len(leaves),outsideShapeIds=bad))
                if bad:
                    inset=[round(max(0,v),2) for v in (x-l,y-t,r-x-w,b-y-h)]
                    violations.append(f"{req['slideId']} / {key}: 转换后可见原生对象超出布局蓝图区域 {box}，实际范围 {[round(v,2) for v in actual]}，左上右下越界量(px) {inset}")
        if violations:
            raise ValueError('；'.join(violations)+'；未导入或发布')
        result['status']='passed'
    except (ValueError,KeyError,IndexError,OSError) as exc:
        result['error']=str(exc);write_json(receipt,result);raise ValueError('LAYOUT_REGION: '+str(exc)) from exc
    write_json(receipt,result);return result
