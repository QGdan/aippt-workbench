"""Measure flow endpoints against DrawingML geometry and Office ink on the same render."""
from itertools import pairwise
from math import hypot
from pptx import Presentation

from .svg_layout_bounds import A,P,IDENTITY,_desc,_mul,_orient,_pair
from ..runtime import read_json,sha256

EMU_PT=12700


def _geometry(shape,w,h):
    """Return local vertices, closed flag. Unsupported curves are not rectangular nodes."""
    pr=shape.find(P+'spPr')
    preset=pr.find(A+'prstGeom')
    if preset is not None:
        name=preset.get('prst')
        if name in ('rect','roundRect'):return [(0,0),(w,0),(w,h),(0,h),(0,0)],True
        if name in ('diamond','flowChartDecision'):return [(w/2,0),(w,h/2),(w/2,h),(0,h/2),(w/2,0)],True
        if name in ('line','straightConnector1'):return [(0,0),(w,h)],False
    paths=pr.findall(A+'custGeom/'+A+'pathLst/'+A+'path')
    if len(paths)!=1:return None
    path=paths[0];pw=int(path.get('w','0'));ph=int(path.get('h','0'))
    if not pw or not ph:return None
    pts=[]
    for item in path:
        if item.tag==A+'close' and len(pts)>2:return pts+[pts[0]],True
        if item.tag!=(A+'lnTo' if pts else A+'moveTo'):return None
        pt=item.find(A+'pt')
        if pt is None:return None
        # DrawingML also permits formula names here. Do not interpret them as numbers.
        try:point=(w*int(pt.get('x'))/pw,h*int(pt.get('y'))/ph)
        except (TypeError,ValueError):return None
        pts.append(point)
    return (pts,pts[0]==pts[-1]) if len(pts)>1 else None


def _walk(parent,skipped,matrix=IDENTITY):
    for shape in _desc(parent):
        if shape.tag not in (P+'grpSp',P+'sp',P+'cxnSp'):continue
        nv=shape[0].find(P+'cNvPr')
        if nv is None or nv.get('hidden') in ('true','1'):continue
        ident=int(nv.get('id'));group=shape.tag==P+'grpSp'
        pr=shape.find(P+('grpSpPr' if group else 'spPr'))
        xf=pr.find(A+'xfrm') if pr is not None else None
        if xf is None:continue
        x,y=_pair(xf,'off',('x','y'));w,h=_pair(xf,'ext',('cx','cy'))
        mat=_mul(matrix,_orient(xf,x,y,w,h))
        if group:
            u,v=_pair(xf,'chOff',('x','y'));cw,ch=_pair(xf,'chExt',('cx','cy'))
            if not cw or not ch:continue
            sx,sy=w/cw,h/ch
            yield from _walk(shape,skipped,_mul(mat,(sx,0,0,sy,x-sx*u,y-sy*v)))
            continue
        line=pr.find(A+'ln')
        if line is not None and line.find(A+'noFill') is not None:line=None
        ends=[k for k in ('headEnd','tailEnd') if line is not None and
              line.find(A+k) is not None and line.find(A+k).get('type','none')!='none']
        geom=_geometry(shape,w,h)
        if not geom:
            if ends:skipped.append(ident)
            continue
        pts,closed=geom
        if not ends and (not closed or (line is None and pr.find(A+'noFill') is not None)):continue
        a,b,c,d,e,f=mat
        points=[((a*(x+i)+c*(y+j)+e)/EMU_PT,(b*(x+i)+d*(y+j)+f)/EMU_PT) for i,j in pts]
        bindings={part:node.get('id') for part,tag in [('headEnd','stCxn'),('tailEnd','endCxn')]
                  if (node:=shape.find('.//'+A+tag)) is not None}
        yield dict(id=ident,points=points,ends=ends,bindings=bindings,
                   width=int(line.get('w','0'))/EMU_PT if line is not None else 0)


def distance(point,segment):
    (x,y),(u,v)=segment;dx=u-x;dy=v-y
    t=max(0,min(1,((point[0]-x)*dx+(point[1]-y)*dy)/(dx*dx+dy*dy or 1)))
    return hypot(x+t*dx-point[0],y+t*dy-point[1])


def crosses(segment,box):
    """Clip the centre line to the interior of Office's measured ink rectangle."""
    lo,hi=0.,1.
    for a,b,start,size in zip(*segment,box[:2],box[2:]):
        if a==b:
            if not start<a<start+size:return False
        else:
            u,v=sorted(((start-a)/(b-a),(start+size-a)/(b-a)))
            lo,hi=max(lo,u),min(hi,v)
    return hi>lo


def diagnose(shapes,rows):
    arrows=[s for s in shapes if s['ends']];tips=[];labels=[]
    for line in arrows:
        for end in line['ends']:
            tip=line['points'][0 if end=='headEnd' else -1]
            gaps=[(min(distance(tip,p) for p in pairwise(s['points'])),s['id'],s['width'])
                  for s in shapes if s is not line]
            gap,near,width=min(gaps,default=(None,None,0))
            if gap is None or gap>(width+line['width'])/2+1:
                tips.append(dict(shapeId=line['id'],end=end,tipPt=[round(x,2) for x in tip],
                            nearestShapeId=near,gapPt=None if gap is None else round(gap,2)))
        for row in rows:
            if any(crosses(segment,row['bound']) for segment in pairwise(line['points'])):
                labels.append(dict(arrow=line['id'],textShape=row['shapeId'],label=row['text'][:60]))
    return dict(arrowPaths=len(arrows),tips=sum(len(s['ends']) for s in arrows),
                bothEndsBound=sum(len(s['bindings'])==2 for s in arrows),
                unmatchedTips=tips,textIntersections=labels)


def geometry(deck,number):
    slide=Presentation(deck).slides[number-1]
    skipped=[]
    return list(_walk(slide.shapes._spTree,skipped)),skipped


def report_for(snapshot,office,number):
    shapes,skipped=snapshot
    rows=[r for r in office['textBounds'] if r['slide']==number and r.get('coordinateSpace')=='slide'
          and r.get('bound') and r.get('text','').strip()]
    return dict(**diagnose(shapes,rows),unsupportedArrowIds=skipped,
                scope='只查直线、折线、矩形（圆角近似）与直边闭合轮廓，含组变换。交点未扣遮挡；靠近路径不证明语义正确。')


def is_flow(tools,sid):
    return (tools.ctx.metadata.get('orchestration',{}).get('revision',0)>=5 and
            (tools.art.get('pages',{}).get(sid) or {}).get('kind')=='mechanism' and
            not (tools.ctx.metadata.get('layoutSelections',{}).get(sid) or {}).get('sourceSlide'))


def signals(snapshot,office,number):
    """Compact evidence, not a score. A missing endpoint is a prompt to check the receiving action."""
    result=report_for(snapshot,office,number)
    result['inspect']='沿实图确认每条回流接到正确动作；核对文字和线段是否互相遮挡。不能仅凭接近或几何检测判定通过。'
    return result


def preview(tools,sid,deck,path,render):
    # The shared renderer removes temporary PPTX files after export. Capture geometry first.
    if not is_flow(tools,sid):return render(tools,path,deck),None
    digest=sha256(deck);snapshot=geometry(deck,1)
    image=render(tools,path,deck)
    office=read_json(path/'render/office-result.json')
    if office.get('sourceSha256')!=digest or not office.get('sourceUnchanged'):
        raise ValueError('流程图试排与实际 PowerPoint 来源不一致')
    return image,signals(snapshot,office,1)
