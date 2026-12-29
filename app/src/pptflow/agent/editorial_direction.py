"""Freeze a deck-level art direction and critique actual compositions, independently of readability."""
from collections import Counter
from math import isfinite
import re

from .reader_tasks import intent


# Each choice is a structural alternative. A surface treatment is not a second layout.
STUDIES = {
    'opening': ('立意', '用主体轮廓或关键命题建立整稿母题，题名占一条清楚的轴。',
                '主视觉跨边，标题落在图中净区', '无合适图时用一条大字命题与小尺度副题，靠负空间构成张力'),
    'scene': ('观察', '主体必须比解释更先被看见；从一个可指认的细节组织注释。',
              '主图跨大部分画布，沿主体边缘设窄注释栏', '以局部细节承担主画面，小幅全景作位置索引；仅使用可核对的图像'),
    'decision': ('决策', '待决动作、状态和限定组成第一层，依据供第二眼核查。',
                 '决策短句占窄栏，右侧留给同一张可核算的证据表', '把决定和前提并为横向主轴，沿下方一条基线排行动与责任'),
    'analysis': ('数据论证', '让读者直接看到结构、量差或拐点；用图形编码事实，不以大数字替代论证。',
                 '共享刻度的主图占宽区，在异常处直接标明条件', '用对齐的数字列和局部强调供精确核算；将条件贴近受限数据'),
    'compare': ('对照', '同一比较维度共用基线或画面尺度；只让有意义的差异跳出来。',
                '同轴并置，标记唯一关键差异', '按共同维度纵向排列，跨列读差异；不同比例或单位分开说明'),
    'mechanism': ('机制', '把方向、依赖、反馈和例外画成一条可追踪的路径。',
                  '用连续路径串联真实节点，分支紧邻发生处', '先展示关键状态，再用局部剖面说明因果；并列事实不连箭头'),
    'editorial': ('论述', '从原文选择一个足以主导整页的判断，解释、反例与限定不能同权。',
                  '以一个短主张和一片连续证据建立不对称构图', '从证据先行，在留白处落结论，反例与被限定对象同组'),
    'reference': ('查阅', '按读者会横向核对的字段组织信息，允许真正同级的对象等权。',
                  '分类名沿左轴，正文与数据各有垂直基线', '按层级建立紧凑索引，靠字重和间距分组，避免每项都画底板'),
    'demonstrate': ('示范', '同一视角下逐步增加变化，能辨别哪一步改变了结果。',
                    '保持同尺度的主场景，用相邻状态解释动作', '以终态为主，沿实际变化放置局部步骤与动作词'),
    'exercise': ('练习', '留出真正的观察和作答空间，不把答案与问题做成同一视觉层。',
                 '一个问题对应一个可操作的观察对象', '保留参照图，给出判断维度和空白，不提前揭晓答案'),
    'close': ('收束', '回到开场母题，让下一步或最重要的判断收尾。',
              '一个行动句和紧邻它的负责人、时点', '以开场视觉的局部回应主题，保留结论，不再罗列目录'),
}


def art_policy(outline, needs, preference, marks, *, locked=False):
    """Only decide between routes when the user really left both family and layout open."""
    if locked or marks or preference=='template' or not needs:
        return None
    if any(role in ('trend','table','comparison') for role,_,_ in needs):
        return None  # Keep native data and workbook bindings.
    pages=outline['pages']
    # A dedicated source image or narrative structure should not lose its hierarchy
    # just because a pre-adapted pack happens to have the same number of text slots.
    intents=[p.get('artIntent') for p in pages]
    if any(intents):
        roles={item['role'] for item in intents if item}
        if roles & {'scene','mechanism','compare','demonstrate','exercise','editorial','decision'}:
            return '按策划确定的主证据、动作与过渡安排可编辑构图，不以栏目数量决定版式。'
        if roles=={'reference'} and all(intents):return None
    if any(role=='photo' for role,_,_ in needs):
        return '图片是主证据，按原图比例与叙事安排画面，不自动套用等分图文框。'
    if preference in ('editorial','swiss'):
        return '沿用选定的视觉语言，用内容关系安排可编辑构图。'
    if any(role in ('steps','process') for role,_,_ in needs) or len(pages)==1 and needs[0][0]=='cover':
        return '按开场、机制和解释的不同任务组织整稿，不把流程简化成并列栏目。'
    if any(len(p.get('bullets',[]))>=2 and re.search('论证|机制|因果|比较|对照|转变|影响|判断|差异|价值|原理|观点|如何|为什么|为何',p['title']+' '+p.get('objective','')) for p in pages):
        return '先确定主张和证据的层级，避免按要点数匹配同权卡片。'
    return None


def freeze_direction(outline, book, metadata, assets, preference):
    """Bind reader task, evidence medium, hierarchy and transition to each real page."""
    pages=outline.get('pages',[])
    photos={a.get('sourceId') for a in assets if a.get('kind')=='image' and a.get('sourceId')}
    mode=book['mode']
    if preference=='swiss' or mode in ('meeting','reading') and preference!='editorial':
        family='证据出版物：数字列、正文和图题各有固定轴；线只分隔不同语义层，强调色只标主差异。'
    elif preference=='editorial' or any(photos.intersection(p.get('sourceIds',[])) for p in pages):
        family='图像编辑：保持画面尺度与标题轴的家族关系，用全景、局部和停顿推进，不反复使用图左卡右。'
    else:
        family='演讲叙事：一条可辨认的视觉母题贯穿全稿，以尺度、疏密和视线方向区分提出问题、证明和收束。'
    planned=metadata.get('skillBundle',{}).get('workflow',{}).get('revision',77)>=77
    teaching=bool(re.search('学生|授课|教学|课堂|学员|实操|培训',book.get('audience','')+' '+book.get('purpose','')))
    plan={}
    prev=None
    for index,p in enumerate(pages):
        sid=p['slideId'];sel=(metadata.get('layoutSelections') or {}).get(sid) or {}
        task=intent(book,p,sel,None)['primary']
        topic=p['title']+' '+p.get('objective','')
        has_photo=bool(photos.intersection(p.get('sourceIds',[])) or sel.get('imageAssetId'))
        if task=='cover' or (not index and len(pages)>1 and
                (not p.get('bullets') or re.search('介绍主题|讨论的是|开场|建立.*印象|引入主题',topic))):kind='opening'
        elif task=='decision' or re.search('待决事项|需要作出.*决策|请.*批准',p.get('objective','')):kind='decision'
        elif task in ('trend','allocation') or sel.get('dataRole') or sel.get('nativeTableDemand'):kind='analysis'
        elif task in ('process','timeline','concept'):kind='mechanism'
        elif task=='comparison':kind='compare'
        elif index==len(pages)-1 and re.search('总结|收束|下一步|行动倡议|结尾',topic):kind='close'
        elif has_photo or re.search('特写|图片观察|实景|配图观察|辨认|局部放大',topic+' '+p.get('visualSuggestion','')):kind='scene'
        elif task=='parallel' or re.search('目录|议程|查阅|对照表',topic):kind='reference'
        else:kind='editorial'
        explicit=p.get('artIntent') if planned else None
        if explicit:
            kind=explicit['role']
        elif planned and teaching and kind in ('editorial','scene','reference'):
            visual=p.get('visualSuggestion','')
            if re.search('导读|导览|议程|目录',visual):kind='reference'
            elif re.search('示范|分步|先后次序|逐步演示|操作顺序',visual):kind='demonstrate'
            elif re.search('作答|练习|互评|同桌|试一试|自己动手',topic):kind='exercise'
            elif re.search('对读|并排比较|两者差别',visual):kind='compare'
            elif visual and re.search('看|指出|辨|观察|寻找|线索|边缘|注意力|循着',topic+' '+visual):kind='scene'
        name,focus,primary,contrast=STUDIES[kind]
        count=len(p.get('bullets',[]))
        if prev and prev['kind']==kind:
            change=('沿用上一页的可比基准、图例和轴线，突出本页独有的变化。' if kind in ('analysis','compare','reference') else
                    '保持同一套字形与色义；从上页主画面转向细部、原因或结果，不能只换字。')
        elif prev:change=f"从{prev['role']}转入{name}，改变主次和空间分配，保留一条共同对齐轴。"
        else:change='确定贯穿全稿的视觉锚点，不强行为单页另做封面。'
        # Geometry is for free composition only. Explicit template permissions remain dominant.
        ordered=kind in ('compare','reference','mechanism')
        split=(6,6) if kind=='compare' else (9,3) if kind in ('scene','opening') else (8,4) if kind in ('analysis','reference') else (5,7)
        item=dict(kind=kind,role=name,focus=focus,alternatives=[primary,contrast],transition=change,
                  columns=list(split),density='密读' if count>=5 or mode=='reading' else '聚焦',
                  inspect='同级项的共同基线是否可靠？' if ordered else '去掉卡片底板、图标和题栏，还能从尺度和位置认出主张吗？')
        if not sel.get('sourceSlide') and not (metadata.get('resourcePlan') or {}).get('pending') and not sel.get('hybridBackground'):
            # Coordinates are a scale study, not template permissions or a mandatory panel recipe.
            margin=64; gutter=24; unit=(1280-2*margin+gutter)/12
            cut=round(unit*split[0]);body_top=152 if kind not in ('opening','close') else 72
            item['study1280']=dict(lead=[margin,body_top,cut-gutter,656-body_top],
                context=[margin+cut,body_top,1152-cut,656-body_top],
                note='独立页空间试排起点，不画两个容器。可跨栏、互换视线入口；观察图优先服从原比例。')
        if sel.get('photoCrop'):
            pairs=(sel.get('photoText') or {}).get('pairs',[])
            if (sel.get('photoText') or {}).get('fixedPanels'):
                item['constraint']='固定底板有 '+str(len(pairs))+' 组。按原文信息关系分配主次，每组给出真实内容，不用空色块或套话补位。'
            elif len(pairs)>count and kind!='reference':
                item['constraint']='原版分组多于要点，不要为填满版面增设泛化栏目。明确主图与每组说明的对应位置；锁定模板的同权限制应单列。'
        if has_photo and (sel.get('photoCrop') or {}).get('status')=='detail':
            item['transition']='局部承接全景。保留可辨认的同一位置或参照物，让视线有依据地进入细节。'
        item['basis']='策划指定' if explicit else '规则建议，按内容复核'
        if explicit:
            item['primaryEvidence']=explicit['evidence']
            item['transition']=explicit['transition']
        if prev:item['previous']=pages[index-1]['slideId']
        plan[sid]=item;prev=item
    return dict(revision=2 if planned else 1,language=family,grid='自由页以 12 栏为起点；沿用标题轴、正文基线、图注距离与强调色语义。原版只用授权区。',
                sequence=[dict(slideId=k,role=v['role']) for k,v in plan.items()],pages=plan)


def rank_signal(direction, text):
    """A weak tie-breaker on page labels, not a claim about the underlying pixels."""
    kind=direction.get('kind')
    if kind not in STUDIES:return 0,[]
    desirable={
        'scene':'整幅|通栏|全景|大图|主体突出|特写|留白|跨栏', 'opening':'全幅|大图|大标题|留白|通栏',
        'decision':'主次|重点|总分|决策|明细|对照', 'analysis':'基线|对照表|图表|折线|柱形|明细',
        'mechanism':'流程|链路|轴线|时间轴|路径|递进|回路', 'compare':'对照|左右对比|并置|矩阵|双栏',
        'demonstrate':'步骤|分步|连续|递进|示范','exercise':'留白|问题|提问|观察|练习',
        'reference':'表格|索引|目录|矩阵|对齐', 'editorial':'主次|非对称|留白|重点|大字|主图', 'close':'结论|留白|行动'}
    score=0;signals=[]
    if re.search(desirable[kind],text):
        score+=1.8;signals.append('结构线索：'+direction['role'])
    if kind not in ('reference','compare') and re.search('等分|等大|同权|四宫格|网格卡片|[三四五六3-6](?:个|组|列|栏)?(?:并列|卡片|方块|色块)',text):
        score-=2.2;signals.append('复核同权分区')
    return score,signals


def critique_plan(pages,outline,selections,direction):
    """Compare the actual chosen geometry across the deck, including locked native pages."""
    index={p['slideId']:p['blueprint'] for p in pages};result={};prior=None
    for page in outline:
        sid=page['slideId'];sel=selections.get(sid) or {};bp=index[sid]
        flow=(bp.get('layoutPlan') or {}).get('flow',[])
        areas=[r['box'][2]*r['box'][3] for r in flow if r.get('box') and 'title' not in r.get('contentIds',[])]
        boxes=tuple(tuple(round(n/12) for n in r['box']) for r in flow if r.get('box'))
        origin=sel.get('sourceSlide'); sig=('original',origin) if origin else ('free',boxes) if boxes else None
        art=direction['pages'][sid];risks=[]
        if art.get('constraint'):risks.append(art['constraint'])
        if len(areas)>=3 and min(areas)>0 and max(areas)/min(areas)<1.22 and art['kind'] not in ('reference','compare','mechanism'):
            risks.append('至少三组内容区近似等大。先确定哪条证据支撑结论，合并次要说明，避免逐条铺卡。')
        if prior and sig and sig==prior[0] and art['kind']!=prior[1]:
            risks.append(f'与 {prior[2]} 共用同一版面，但读者任务已改变。复核视线入口和空间分配。')
        if origin and risks:risks.append('先确认原版约束，只在获准范围调整。不得用覆盖层伪造改版。')
        result[sid]=dict(role=art['role'],risks=risks)
        prior=(sig,art['kind'],sid)
    return result


def office_signals(rows,number):
    """Report patterns in rendered text, without pretending they measure taste."""
    groups={};sizes=Counter()
    for r in rows:
        if r.get('slide')!=number or r.get('coordinateSpace')=='cell-local-size-only' or not str(r.get('text') or '').strip():continue
        size=r.get('fontSize') or 0
        if size>0 and isfinite(size):sizes[round(size,1)]+=1
        if r.get('groupPath') and r.get('frame'):
            groups.setdefault(r['groupPath'][0],[]).append(r)
    similar=Counter()
    for cluster in groups.values():
        if len(cluster)<2:continue
        signature=tuple(sorted((round(r['frame'][2]/8),round(r.get('fontSize') or 0)) for r in cluster))
        similar[signature]+=1
    repeated=max(similar.values(),default=0)
    return dict(typeCounts={str(k):v for k,v in sorted(sizes.items())},repeatedGroups=repeated,
                inspect='多组文字框同宽同字级，实图核对是有用的比较还是同权堆叠。' if repeated>=3 else '按实图检查主体、字级、留白与前后页的联系。')
