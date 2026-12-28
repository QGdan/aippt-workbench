"""Original text geometry for on-demand PPTX packs. All dimensions here are local to a shape's group."""
from copy import deepcopy
import re

from lxml import etree as ET

from .native_template import NS
from .component_fit import width, wrap

EMU = 12700
A = '{'+NS['a']+'}'
P = '{'+NS['p']+'}'


def _rectangle(node):
    xf=node.find('p:spPr/a:xfrm',NS)
    if xf is None or int(xf.get('rot','0')) or xf.get('flipH','0') not in ('0','false'):
        return None
    off,ext=xf.find(A+'off'),xf.find(A+'ext')
    if off is not None and ext is not None:
        return tuple(int(item.get(key))/EMU for item,key in ((off,'x'),(off,'y'),(ext,'cx'),(ext,'cy')))


def _picture_edge(shape, box):
    """Only reserve side artwork in the same native card, never a background or overlapping photo."""
    group=shape.getparent()
    if group.tag!=P+'grpSp':
        return None
    x,y,w,h=box
    for picture in group.findall(P+'pic'):
        bounds=_rectangle(picture)
        if not bounds:
            continue
        px,py,pw,ph=bounds
        if min(py+ph,y+h)-max(y,py)<h*.35 or not .12*w<pw<.46*w:
            continue
        if abs(px-x)<w*.055:
            return 'lIns',px+pw-x+7
        if abs(px+pw-x-w)<w*.055:
            return 'rIns',x+w-px+7


def _unpainted(shape):
    props=shape.find(P+'spPr')
    if shape.find(P+'style') is not None or props is None:
        return False
    geom=props.find(A+'prstGeom')
    if geom is None or geom.get('prst')!='rect':
        return False
    return all(n.tag in (A+'xfrm',A+'noFill',A+'prstGeom') or
               (n.tag==A+'ln' and n.find(A+'noFill') is not None) for n in props)


def profile(row,slide):
    """Freeze safe word wrapping, native picture margins and invisible, centered caption limits."""
    frames={}
    for sp in slide.findall('.//p:sp',NS):
        ident=sp.find('p:nvSpPr/p:cNvPr',NS)
        if ident is None:
            continue
        sid=int(ident.get('id'))
        body=sp.find('p:txBody/a:bodyPr',NS)
        box=_rectangle(sp)
        if (not box or min(box[2:])<=0 or body is None or body.get('vert','horz') not in ('horz','eaVert')
                or body.get('rot','0')!='0' or body.get('numCol','1')!='1'):
            continue
        paragraphs=sp.findall('p:txBody/a:p',NS)
        text=[''.join(n.text or '' for n in p.findall('.//a:t',NS)) for p in paragraphs]
        if not any(t.strip() for t in text):
            continue
        ppr=paragraphs[0].find(A+'pPr')
        align=ppr.get('algn','l') if ppr is not None else 'l'
        x,y,w,h=box
        rule={}
        if body.get('vert')=='eaVert':
            rule['vertical']=True
            if len(text)>=2:
                rule['wrap']=True
            elif (sp.getparent().tag==P+'spTree' and _unpainted(sp) and
                  body.get('anchor','t')=='t' and body.get('wrap')=='none'):
                # CJK titles can overhang by a few points even at original length.
                # Preserve the top and the type size. Never extend into the next text frame.
                size=_font(paragraphs[0])[1]
                limits=[row['canvasPt'][1]-y,h+size*.6]
                left=x+int(body.get('lIns','91440'))/EMU
                right=x+w-int(body.get('rIns','91440'))/EMU
                top=max(0,y-size*.6)
                for other in row['texts']:
                    if other['shapeId']==sid:
                        continue
                    ox,oy,ow,oh=other['box']
                    # Overlapping transparent margins on adjacent columns are not a text obstacle.
                    if min(right,ox+ow)>max(left,ox):
                        if oy>y:
                            limits.append(oy-y-2)
                        elif oy+oh<=y:
                            top=max(top,oy+oh+2)
                if min(limits)>h:
                    rule['heightLimitPt']=round(min(limits),3)
                if len(text[0].strip())<=4 and body.get('anchorCtr','0')!='1':
                    for line in sp.getparent().findall(P+'cxnSp'):
                        band=_rectangle(line)
                        if not band or band[3]>.5 or band[0]>left or band[0]+band[2]<right:
                            continue
                        # The original bottom rule can cut into the last glyph of a short heading.
                        if y+.8*h<=band[1]<=y+h+2 and top+h<=band[1]-2:
                            rule.update(bottomRulePt=round(band[1],3),topLimitPt=round(top,3))
        elif len(text)>=2:
            if (align=='ctr' and w>=row['canvasPt'][0]*.5 and sp.getparent().tag==P+'spTree'
                    and all(p.find(A+'pPr') is None or p.find(A+'pPr').get('algn') in (None,'ctr') for p in paragraphs[1:])):
                rule['centerContinuation']=True
            if body.get('wrap')=='none':
                rule['wrap']=True
            edge=_picture_edge(sp,box)
            if edge and (edge[0],align) in (('lIns','r'),('rIns','l')):
                rule['reserve']={edge[0]:round(edge[1]*EMU)}
        elif align=='ctr' and sp.getparent().tag==P+'spTree' and _unpainted(sp):
            # Some original titles use a 60 pt glyph in a 43 pt invisible frame.
            # Allow the text frame to widen around the SAME center up to the next title.
            cx=x+w/2
            limits=[2*cx,2*(row['canvasPt'][0]-cx),max(2*w,1.4*h)]
            for other in row['texts']:
                if other['shapeId']==sid:
                    continue
                ox,oy,ow,oh=other['box']
                if min(oy+oh,y+h)>max(oy,y):
                    distance=abs(ox+ow/2-cx)
                    limits.append(min(distance,2*distance-ow)-2)
            if min(limits)>w:
                rule['centerLimitPt']=round(min(limits),3)
        elif align=='l' and re.search(r'[\u3400-\u9fff]\s{2,}[\u3400-\u9fff]\s{2,}',text[0]) and sp.getparent().tag==P+'grpSp':
            rule['centerLabel']=True
        if rule:
            frames[str(sid)]=rule
    return dict(revision=3,frames=frames)


def writing_frames(rows,fit):
    """Keep the original reading direction, font hierarchy and a conservative Chinese line budget."""
    frames=[]
    for row in rows:
        rule=fit.get('frames',{}).get(str(row['shapeId']),{})
        vertical=rule.get('vertical',False)
        fonts=list(dict.fromkeys(r['sizePt'] for r in row.get('fontRuns',[]) if r['sizePt']))
        margin=row['marginsPt']
        if vertical:
            extent=rule.get('heightLimitPt',row['box'][3]/row['groupScale'][1])-margin['top']-margin['bottom']
        else:
            extent=rule.get('centerLimitPt',row['box'][2]/row['groupScale'][0])-margin['left']-margin['right']
            extent-=sum(max(0,v/EMU-7.2) for v in rule.get('reserve',{}).values())
        compact={k:row[k] for k in ('shapeId','groupPath','text','boxPt') if k in row}
        compact.update(direction='竖排' if vertical else '横排',fontSizesPt=fonts,
                       charsPerLine=[max(1,int(extent/(size*(1.08 if vertical else 1)))) for size in (fonts or [18])])
        frames.append(compact)
    return frames


def _font(p):
    run=p.find('a:r/a:rPr',NS)
    if run is None:
        return '',18,0
    ea=run.find(A+'ea')
    return (ea.get('typeface','') if ea is not None else '', int(run.get('sz','1800'))/100,
            int(run.get('spc','0'))/100)


def _soft_breaks(paragraph,limit):
    """Split only text runs. Every character, style, link and original paragraph survives."""
    runs=paragraph.findall(A+'r')
    if not runs or paragraph.find(A+'br') is not None or paragraph.find(A+'fld') is not None:
        return
    text=''.join(r.findtext(A+'t','') for r in runs)
    if not re.search(r'[\u3400-\u9fff]',text):
        return
    face,size,tracking=_font(paragraph)
    if limit<4*size or tracking!=0:
        return
    lines=wrap(text,face,size,limit)
    if len(lines)<2:
        return
    breaks=set()
    pos=0
    for line in lines[:-1]:
        pos+=len(line)
        breaks.add(pos)
    pos=0
    for run in runs:
        old=run.findtext(A+'t','')
        start=pos
        pos+=len(old)
        cuts=sorted(i-start for i in breaks if start<=i<pos)
        if not cuts:
            continue
        index=paragraph.index(run)
        paragraph.remove(run)
        for left,right in zip([0,*cuts],[*cuts,len(old)]):
            # A break at the start of a run has an empty leading interval.
            if left==right:
                continue
            if left in cuts:
                br=ET.Element(A+'br')
                fmt=run.find(A+'rPr')
                if fmt is not None:
                    br.append(deepcopy(fmt))
                paragraph.insert(index,br)
                index+=1
            piece=deepcopy(run)
            piece.find(A+'t').text=old[left:right]
            paragraph.insert(index,piece)
            index+=1


def _paragraph_properties(paragraph):
    props=paragraph.find(A+'pPr')
    if props is None:
        props=ET.Element(A+'pPr')
        paragraph.insert(0,props)
    return props


def apply(root,fit,changed):
    """Apply only the operations declared for changed native text IDs in a frozen runtime pack."""
    if fit.get('revision') not in (1,2,3):
        return
    for sp in root.findall('.//p:sp',NS):
        ident=sp.find('p:nvSpPr/p:cNvPr',NS)
        if ident is None or int(ident.get('id')) not in changed:
            continue
        rule=fit['frames'].get(ident.get('id'))
        if not rule:
            continue
        paras=sp.findall('p:txBody/a:p',NS)
        body=sp.find('p:txBody/a:bodyPr',NS)
        x,y,w,h=_rectangle(sp)
        if 'heightLimitPt' in rule and len(paras)==1:
            _,size,tracking=_font(paras[0])
            count=sum(len(t.text or '') for t in paras[0].findall('.//a:t',NS))
            extent=min(rule['heightLimitPt'],(size*1.08+max(0,tracking))*count+10)
            if extent>h:
                sp.find('p:spPr/a:xfrm/a:ext',NS).set('cy',str(round(extent*EMU)))
        if 'bottomRulePt' in rule and len(paras)==1:
            xf=sp.find('p:spPr/a:xfrm',NS)
            actual=int(xf.find(A+'ext').get('cy'))/EMU
            raised=max(rule['topLimitPt'],rule['bottomRulePt']-actual-2)
            if raised<y:
                xf.find(A+'off').set('y',str(round(raised*EMU)))
        if rule.get('centerContinuation'):
            for p in paras[1:]:
                _paragraph_properties(p).set('algn','ctr')
        if 'centerLimitPt' in rule and len(paras)==1:
            face,size,tracking=_font(paras[0])
            text=''.join(t.text or '' for t in paras[0].findall('.//a:t',NS))
            advance=width(text,face,size)+max(0,len(text)-1)*tracking
            if advance>w-14.4:
                extent=min(rule['centerLimitPt'],advance+max(14.4,.65*size)+14.4)
                if extent>w:
                    xf=sp.find('p:spPr/a:xfrm',NS)
                    xf.find(A+'off').set('x',str(round((x+(w-extent)/2)*EMU)))
                    xf.find(A+'ext').set('cx',str(round(extent*EMU)))
        if rule.get('centerLabel') and len(paras)==1:
            _paragraph_properties(paras[0]).set('algn','ctr')
        if rule.get('wrap') or rule.get('reserve'):
            body.set('wrap','square')
            # A full-width comma may hang one glyph beyond a very narrow body.
            for p in paras:
                _paragraph_properties(p).set('hangingPunct','0')
            auto=body.find(A+'spAutoFit')
            if auto is not None:
                auto.tag=A+'noAutofit'
            for attr,value in rule.get('reserve',{}).items():
                body.set(attr,str(max(int(body.get(attr,'91440')),value)))
            if rule.get('reserve'):
                limit=w-sum(int(body.get(k,'91440'))/EMU for k in ('lIns','rIns'))
                for p in paras[1:]:
                    _soft_breaks(p,limit*.98)
