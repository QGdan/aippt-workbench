"""Source-bound native narrative groups plus ONE proven empty strip for their qualifications."""
from __future__ import annotations
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
import re

from lxml import etree as E
from pptx import Presentation

from .template_library import local_content_box

RANGE=re.compile(r'(?:第\s*)?(\d{1,3})\s*[—–−~～至到-]\s*(?:第\s*)?(\d{1,3})\s*(周|月|天|季度)')
ASK=re.compile(r'是否|要不要|能否(?:同意|批准|启动)|请(?:批准|决定|确认|表决)')
GATE=re.compile(r'(?:再|另行|随后|据此|评估后).{0,12}(?:决定|决策|表决)|(?:再决定|另行决策)')
BOUND=re.compile(r'条件|边界|若|如未|未达|暂停|目标|复测|基线|尚未|未获|待决|未批准')

def demand(page):
    """Count explicit semantic units, never infer a period/decision from a bullet count."""
    bullets=page.get('bullets') or []
    if not bullets:return None
    brief=' '.join(str(page.get(k,'')) for k in ('title','objective','visualSuggestion'))
    periods=[];period_bullets=[];terminal=[];supp=[];questions=[]
    for i,line in enumerate(bullets):
        seen=[(int(a),int(b),u) for a,b,u in RANGE.findall(line)]
        periods.extend(seen)
        if seen:period_bullets.append(i)
        if GATE.search(line):terminal.append(i)
        if BOUND.search(line):supp.append(i)
        if ASK.search(line):questions.append(i)
    if re.search('时间轴|分阶段|实施步骤|里程碑|进度计划',brief) and periods and (terminal or supp or len(periods)!=len(bullets)):
        # Repeats/overlaps, mixed units, or reversed intervals are not a proven simple sequence.
        valid=all(0<a<=b for a,b,_ in periods) and len({u for _,_,u in periods})==1 and all(p[1]<q[0] for p,q in zip(periods,periods[1:]))
        return dict(kind='phases-then-decision' if terminal and supp else 'sequence-without-proven-terminal-or-conditions',primaryCount=len(periods),valid=valid,
            intervals=[list(x) for x in periods],primaryBullets=period_bullets,terminalBullets=terminal,
            remainingBullets=[i for i in range(len(bullets)) if i not in period_bullets],qualificationBullets=supp,bulletCount=len(bullets))
    if re.search('待决|决策|表决|批准|待确认',brief) and len(questions)>=2 and any(i not in questions for i in supp):
        return dict(kind='decision-requests',primaryCount=len(questions),valid=True,primaryBullets=questions,
            remainingBullets=[i for i in range(len(bullets)) if i not in questions],qualificationBullets=[i for i in supp if i not in questions],bulletCount=len(bullets))
    return None

def source_plan(pack,profile,data,need,sid):
    from .agent.template_adaptation import NS,_source_nodes,verified_foreground_text
    decl=profile.get('narrativeSlot') or {}
    def require(cond,why):
        if not cond:raise ValueError(f'{sid}：{why}。')
    require(need and need.get('valid') is True and decl.get('kind')==need['kind'],'原页未核准这种叙事结构或原阶段区间不明确')
    blocks=decl.get('groups') or [];phase=need['kind']=='phases-then-decision'
    require(len(blocks)==need['primaryCount']+int(phase) and need['primaryCount']>=2,'原生主组数量不符；不能删除事实或虚构额外阶段')
    require([b.get('role') for b in blocks]==(['phase']*need['primaryCount']+['terminal'] if phase else ['decision']*need['primaryCount']),'最后决策必须区别于阶段，决策与限定不能同权凑数')
    known={r['shapeId']:r for r in verified_foreground_text(pack,profile,data,sid)}
    deck=Presentation(BytesIO(data));slide=deck.slides[profile['sourceSlide']-1];layout=slide.slide_layout;master=layout.slide_master
    for base,label in ((layout,'layout'),(master,'master')):
        expected=(decl.get('baseArtwork') or {}).get(label,{})
        require(sha256(base.part.blob).hexdigest()==expected.get('sha256') and
                sorted(sh.shape_id for sh in base.shapes if not sh.is_placeholder)==sorted(expected.get('paintIds',[])),
                '原母版或布局不再是已核验的底图；不能推定其上有可用空带')
    canvas=pack['adaptation'].get('canvas',[1280,720]);box=local_content_box(profile,canvas)
    require(box and list(box)==decl.get('qualificationBox') and box[2]>=canvas[0]*.55 and box[3]>=canvas[1]*.065,
            '缺少可承载限定的已核验局部宽带')
    x,y,w,h=box;sx=deck.slide_width.pt/canvas[0];sy=deck.slide_height.pt/canvas[1]
    region=(x*sx,y*sy,(x+w)*sx,(y+h)*sy);nodes={};tops={};bounds={};visible_text=set()
    index={sh._element:sh for sh in slide.shapes}
    for el in slide.shapes._spTree:
        if E.QName(el).localname in ('nvGrpSpPr','grpSpPr'):continue
        require(el in index,'存在无法识别的原页绘图对象')
    for parent in slide.shapes:
        tops[parent.shape_id]=parent
        for sh,bb,_,_ in _source_nodes(parent):
            require(bb is not None and sh.shape_id not in nodes,'原页存在几何未知或标识重复的前景')
            nodes[sh.shape_id]=sh
            if sh.shape_type==6:continue
            bounds[sh.shape_id]=bb
            require(not(max(region[0],bb[0])<min(region[2],bb[2]) and max(region[1],bb[1])<min(region[3],bb[3])),
                    '声明空带被原页前景占用')
            require(sh.shape_type not in (13,3,7,11,16,19,24),'叙事纯文字页含未处置的图片、媒体或其他数据框')
            if sh.has_text_frame and sh.text.strip():visible_text.add(sh.shape_id)
    require(set(known)==visible_text,'原页仍含未授权处理的样例文字')
    timing=slide._element.find('p:timing',NS)
    if timing is not None:
        for node in timing.iter():
            for key,val in node.attrib.items():
                if E.QName(key).localname.lower()!='spid':continue
                require(val.isdigit() and int(val) in tops and node.tag=='{'+NS['p']+'}spTgt' and len(node)==0,
                        '叙事文字存在子对象、段落或未经验证的动画依赖')
    if profile.get('applyDeclaredTextWidths'):
        for edit in profile.get('textBoxOverrides',[]):
            if 'widthPt' not in edit:continue
            ident=edit.get('shapeId');require(ident in known and known[ident]['role']=='title' and nodes[ident].width.pt>0,'标题扩宽不是已核验的原框')
            l,t,rr,bb=bounds[ident];w2=(rr-l)*float(edit['widthPt'])/nodes[ident].width.pt
            require(0<w2 and l>=0 and l+w2<=deck.slide_width.pt and not any(k!=ident and max(l,a)<min(l+w2,c) and max(t,b)<min(bb,d) for k,(a,b,c,d) in bounds.items()),'标题扩宽会覆盖原前景或超出画布')
    ids=set()
    for block in blocks:
        ident=block.get('groupId');members=block.get('textIds') or []
        require(ident not in ids and ident in tops and tops[ident].shape_type==6 and members,'主组必须唯一且为同一原页的真实原生组')
        ids.add(ident)
        require(set(members)=={k for k,v in known.items() if v['groupPath'][:1]==[ident]} and
                all(known[k]['action']=='rewrite' for k in members),'组内必需原生文字或动作与声明不符')
    require(any(r['role']=='title' and r['action']=='rewrite' for r in known.values()),'缺少已核准页标题')
    darken=decl.get('bodyInkIds',[])
    require(len(darken)==len(set(darken)) and all(k in known and known[k]['role'] in ('decision-detail','phase-label') for k in darken),'正文墨色目标不属于允许的文字角色')
    for ident in darken: _solid_runs(nodes[ident]._element)
    ink=(pack.get('theme',{}).get('colors',{}).get('ink') or '').lstrip('#')
    require(not darken or re.fullmatch('[A-Fa-f0-9]{6}',ink),'未取得原套系已登记的文本墨色')
    return dict(kind=need['kind'],groups=deepcopy(blocks),qualificationBox=list(box),supplement='editable-text',
                bodyInkIds=list(darken),bodyInk=ink.upper() if darken else None,sourceSlide=profile['sourceSlide'],
                sourceSha256=pack['adaptation']['sourceSha256'])

def check_flow(plan,binding):
    if not any(zone.newIds and zone.box for zone in plan.flow):
        raise ValueError('阶段或待决主体之外，必须规划已核验空带中的可编辑条件、边界或状态。')
    if plan.dropIds:raise ValueError('该叙事能力只重写原组并补充空带，不能删除有原动画的组。')

def check_art(page,binding):
    if not page.svg or page.nativeObjects or page.replaceShapeIds or page.allowFullCanvas:
        raise ValueError('叙事补充区只接收可编辑原生文字：不得丢弃原组、另加数据图或整页重绘。')
    root=E.fromstring(page.svg.encode(),E.XMLParser(resolve_entities=False,no_network=True))
    if any(E.QName(e).localname not in ('svg','g','text','tspan','line','title','desc') for e in root.iter() if isinstance(e.tag,str)) or not any(E.QName(e).localname=='text' and ''.join(e.itertext()).strip() for e in root.iter() if isinstance(e.tag,str)):
        raise ValueError('已核验叙事空带必须有可编辑文字；不能用图片、遮罩或大色块代替。')

def _solid_runs(shape):
    from .agent.template_adaptation import NS
    explicit=[]
    for run in shape.findall('p:txBody/a:p/a:r',NS):
        pr=run.find('a:rPr',NS)
        fills=[] if pr is None else [e for e in pr if E.QName(e).localname in ('solidFill','gradFill','noFill','pattFill','blipFill','grpFill')]
        if not fills:continue  # inherited, unmodified (e.g. dark sublabel below a coloured phase number)
        if len(fills)!=1 or E.QName(fills[0]).localname!='solidFill' or len(fills[0])!=1:raise ValueError('来源文字不是可核验的单一实色，不能改动。')
        explicit.append(fills[0])
    if not explicit:raise ValueError('原件没有可核准的显式正文墨色。')
    return explicit

def apply_ink(root,binding):
    """Only ink on explicitly registered text runs; no shape, fill, shape ID or motion changes."""
    from .agent.template_adaptation import NS
    for ident in binding['bodyInkIds']:
        matches=[sh for sh in root.findall('.//p:sp',NS) if sh.find('p:nvSpPr/p:cNvPr',NS).get('id')==str(ident)]
        if len(matches)!=1:raise ValueError('正文墨色目标已变化。')
        for fill in _solid_runs(matches[0]):
            fill.remove(fill[0]);E.SubElement(fill,'{'+NS['a']+'}srgbClr',val=binding['bodyInk'])
