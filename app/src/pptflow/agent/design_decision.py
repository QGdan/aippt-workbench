"""Select page-specific design references and record the author's layout judgment."""
import re
from pydantic import Field
from ..contracts import Model
from .proof_review import PanelBlueprint,PanelPage,PanelDirection
from .type_scale import fit,advance


class Choice(Model):
    relation:str=Field(max_length=40)
    layout:str=Field(max_length=40,description='designGuide layout key or custom for an alternative')
    reason:str=Field(min_length=1,max_length=500)


class Blueprint(PanelBlueprint):
    designChoice:Choice|None=Field(default=None,exclude_if=lambda v:v is None)


class Page(PanelPage):
    blueprint:Blueprint


class Direction(PanelDirection):
    pages:list[Page]


from typing import Literal
from .foreground import RegionalFocus, RegionalPlan
from .reader_tasks import intent
from .design_space import content, comparable, trial, review


class ContentFocus(RegionalFocus):
    contentIds: list[str] = Field(default_factory=list, exclude_if=lambda v: not v,
                                  description='Original title or b1, b2 ... in reading order')
    typeRole: Literal['heading','body','number','qualification'] | None = Field(
        default=None, exclude_if=lambda v: v is None)


class ContentPlan(RegionalPlan):
    flow: list[ContentFocus] = Field(min_length=1, max_length=10)


class ReaderBlueprint(Blueprint):
    layoutPlan: ContentPlan | None = Field(default=None, exclude_if=lambda v: v is None)


class ReaderPage(Page):
    blueprint: ReaderBlueprint


class ReaderDirection(Direction):
    pages: list[ReaderPage]


def _reader_layouts(book,key,match):
    return [(name,why) for name,why in book['rules'][key][3] if name!='matrix' or match]


def native_choices(book,page,selection):
    """Use the same frozen relation/layout rules as feedback, without free-canvas trial data."""
    reader=intent(book,page,selection,None)
    match=comparable(content(page))
    layouts={key:[name for name,_ in _reader_layouts(book,key,match)]
             for key in book['rules'] if key in book['methods']}
    return dict(suggested=reader['primary'],layouts=layouts,
                guide='按内容选 relation 和该项 layout；另行构图用 custom。仅建议读序，不扩大原框权限。')


def reader_guide(book, page, selection, requested, detail):
    reader = intent(book, page, selection, requested)
    key = reader['primary']
    label, cases, sources, _ = book['rules'][key]
    rows = content(page)
    locked = bool(selection.get('sourceSlide'))
    context = ' '.join([book['audience'], book['purpose'], page['title'], page.get('objective','')])
    case = next((n for n in cases.split() if re.search(book['caseCues'][n], context)), None)
    match = comparable(rows)
    routes = []
    options = _reader_layouts(book,key,match)
    for name, why in options:
        route = dict(layout=name, reading=why)
        if not locked:
            route['fit'] = trial(book, page, key, name, rows, detail)
        routes.append(route)
    routes.sort(key=lambda r: (len(r.get('fit', {}).get('risks', [])),
                               r['layout'] != ('matrix' if key=='comparison' and match else options[0][0])))
    method = book['methods'][key]
    result = dict(relation=key, task=label, reader=reader, options=routes, typePt=book['typePt'],
                  spacing=book['spacing'], family=book['family'], principle=method[3], avoid=method[4],
                  reference=book['cases'][case] if case else '无直接匹配案例，按关系选结构',
                  scope='原生框优先，仅借读序，按授权对象复测' if locked else '1280×720 逻辑像素，试排非实图',
                  contentIds=[r['id'] for r in rows], preserve=[r['id'] for r in rows if r['keep']])
    adapters = []
    if (selection.get('hybridBackground') or {}).get('layeredCover'):
        adapters.append('cover')
    if selection.get('componentCandidates') or selection.get('budgetPanel'):
        adapters.append('components')
    if selection.get('budgetPanel'):
        adapters.append('budget')
    if book.get('plainData'):
        result['editorial']='数据用正文或原生图表陈述，避免大字复述。按读者问题组织主张、条件、证据与行动。两稿应有不同分组，复查共同问题。'
    result['adapterKeys'] = adapters
    if detail:
        result['adapters'] = {k:book['adapters'][k] for k in adapters}
    if key in ('comparison', 'parallel'):
        result['matrixNote'] = ('字段同名，仍须确认单位、期间和样本一致' if match else
                                '未识别共同字段，保留原文分述。可识别格式为 对象：字段=值；字段=值')
    if detail:
        refs = sources.split()+['grouping','grid','contrast','CLREQ']
        if key in ('comparison','trend','allocation'):
            refs.append('position')
        result.update(content=rows, cases={n:book['cases'][n] for n in cases.split()},
                      sources={k:book['sources'][k] for k in refs}, basis=book['basis'],
                      relations={k:r[0] for k,r in book['rules'].items()})
    if book.get('patterns') and not locked:
        from .reference_composition import references
        result['examples'] = references(book,page,result)
        if 'styles' in book:
            result['styles'] = {k:v['use'] for k,v in book['styles'].items()}
            if 'motifs' in book:
                from .art_direction import reasoning, matches
                result['organization'] = reasoning(book,page,result['relation'])
                result['componentFit'] = matches(book,page)
            if 'languages' in book:
                result['languages'] = {k:v['name'] for k,v in book['languages'].items()}
                result['clusters'] = {k:dict(slide=v['slide'],group=v['group'],motif=v['motif'],paths=v['paths'],
                    layers=len(v['layers']),colors=v['stops']) for k,v in book['clusters'].items()}
            result['surfaces'] = {k:[v['kind'],v['stops']] for k,v in book['surfaces'].items()}
            result['structures'] = ['case','stack','grid','asymmetric']
            if result['relation'] in ('timeline','process'):
                result['structures'].insert(0,'timeline')
            if len(page.get('bullets',[]))>=3:
                result['structures'].append('orbit')
    if book.get('separateDuties'):
        duties = role_bindings(page, {}, reader)
        if duties:
            result['roleBindings'] = duties
            result['grouping'] = '审批权限与执行任务各用独立 flow 和对象，条件随审批。金额只在原生表内陈述。'
    return result


def classify(page,selection):
    title=page['title']
    task=title+' '+(page.get('objective') or '')
    hint=page.get('visualSuggestion') or ''
    if (selection.get('hybridBackground') or {}).get('layeredCover') or re.search('封面|扉页|^题名|以主题及|标题与署名',title+' '+hint[:24]):
        return 'cover'
    if selection.get('budgetPanel'):return 'allocation'
    for key,words in (
        ('decision','待决事项|提请|是否批准|请确认|待确认|确认.*安排'),
        ('allocation','预算分配|预算表|资金构成|费用明细|支出计划'),
        ('timeline','阶段计划|里程碑|时间轴|分阶段|路线图'),
        ('process','回路|流程|闭环|泳道|步骤'),
        ('trend','趋势|月度变化|走势|折线图|历年'),
        ('geography','地图|地域分布|区域分布'),
        ('comparison','对比|比较|排名|差距|问题分布|柱形图'),
        ('concept','中心关系|架构|知识结构|思维导图'),
        ('parallel','并列|要点|分类|职责|目录|优势')):
        if re.search(words,task+' '+hint[:56]):return key
    if len(page.get('bullets',[]))>=3 and all('：' in t for t in page['bullets']):return 'parallel'
    return 'evidence'


def guide(book,page,selection,requested=None,detail=False):
    if book['revision'] == 2:
        return reader_guide(book, page, selection, requested, detail)
    key=requested or classify(page,selection)
    if key not in book['rules']:raise ValueError('关系可选 '+', '.join(book['rules']))
    label,cases,sources,options=book['rules'][key]
    locked=bool(selection.get('sourceSlide'))
    routes=[]
    for name,why in options:
        grid=book['grids'][name]
        route=dict(layout=name,reading=why)
        if not locked:
            route['fit']=fit(page,book['typePt'],grid,key=='cover')
            if detail:route['zonesPercent']=grid
        routes.append(route)
    routes.sort(key=lambda r:len(r.get('fit',{}).get('risks',[])))
    # Retrieve the closest example within the same semantic task.
    cues={'1':'竞赛|创赛|路演','2':'政务|政策|党建','3':'学术|答辩|论文','4':'教学|课程|知识',
          '5':'文化|课堂','6':'非遗|传承','7':'案例|器物','8':'工作汇报|架构','9':'业绩|复盘',
          '10':'季度|商业|方案|会议','11':'财务|资金'}
    text=page['title']+' '+(page.get('objective') or '')
    nearest=next((n for n in cases.split() if re.search(cues[n],text)),cases.split()[0])
    summary=dict(relation=key,task=label,options=routes,typePt=book['typePt'],
                 scope='原生框优先，只借鉴读序，沿用模板试排' if locked else
                       '自由画布试排参考，微软雅黑，单位逻辑px，比例框按整页百分比。最终按实际字体复核。')
    if detail:
        summary.update(cases={k:book['cases'][k] for k in cases.split()},
                       sources={k:book['sources'][k] for k in sources.split()},basis=book['basis'],
                       relations={k:r[0] for k,r in book['rules'].items()})
    else:
        summary.update(reference=book['cases'][nearest],principle=book['sources'][sources.split()[0]][1])
    return summary


def role_bindings(outline, blueprint, reader):
    """Check explicit, distinct duties before their shared frame becomes SVG."""
    if 'decision' not in (reader.get('primary'), reader.get('secondary')):
        return {}
    roles = {}
    for item in content(outline):
        text = item['text']
        approval = re.search(r'由[^，。；]{1,18}(?:批准|审批|批复)|审批人[：:]|负责审批', text)
        execution = re.search(r'负责(?!人|审批|批准|批复)|组织|落实|实施|执行安排', text)
        if bool(approval) != bool(execution):
            roles[item['id']] = 'approval' if approval else 'execution'
    if len(set(roles.values())) < 2:
        return {}
    targets = {}
    for row in (blueprint.get('layoutPlan') or {}).get('flow', []):
        ids = row.get('newIds') or []
        if len(ids) != 1 or row.get('sourceIds'):
            continue
        for key in row.get('contentIds', []):
            if key in roles:
                targets.setdefault(ids[0], {})[key] = roles[key]
    for group, members in targets.items():
        if len(set(members.values())) > 1:
            approval = [k for k,v in members.items() if v == 'approval']
            execution = [k for k,v in members.items() if v == 'execution']
            raise ValueError(f'{outline["slideId"]} 的 {group} 把审批 {approval} 和执行 {execution} 绑定到了同一对象。'
                             '请在 layoutPlan.flow 分配独立对象，保留条件与审批的联系。可共享背景和对齐轴。')
    return roles


def feedback(book,outline,selection,blueprint):
    choice=blueprint.get('designChoice') or {}
    page=dict(outline,title=blueprint.get('headline') or outline['title'])
    advice=guide(book,page,selection,choice.get('relation'))
    chosen=choice.get('layout')
    if chosen and chosen!='custom' and chosen not in [v['layout'] for v in advice['options']]:
        raise ValueError('请使用该关系对应的 layout，另行设计请用 custom')
    plan=blueprint.get('layoutPlan') or {}
    issues=[]
    gap = book.get('spacing', {}).get('group', 12)
    boxes=[v['box'] for v in plan.get('flow',[]) if v.get('box')]
    for i,(x,y,w,h) in enumerate(boxes):
        for a,b,c,d in boxes[:i]:
            horizontal=min(x+w,a+c)-max(x,a)
            vertical=min(y+h,b+d)-max(y,b)
            if horizontal>0 and vertical>0:issues.append('检查跨组叠放是否遮挡')
            elif (horizontal>0 and vertical> -gap) or (vertical>0 and horizontal> -gap):
                issues.append(f'相邻组间隙小于{gap}逻辑像素，检查分组')
    actual=[]
    for row in plan.get('flow',[]):
        if not row.get('box'):continue
        w,h=row['box'][2:]
        if row.get('priority')=='primary' and ('标题' in row.get('role','') or '题名' in row.get('role','')):
            pt=book['typePt']['cover' if advice['relation']=='cover' else 'title']
            length=advance(page['title'],pt,bold=True)
            actual.append(dict(group=row.get('newIds'),width=w,height=h,pt=pt,titleWidth=length,
                               check='建议换行或扩区' if length and length>w else '复核实际字形'))
    extra = {}
    if book['revision'] == 2:
        extra['reader'] = advice['reader']
        extra['capacity'] = review(book, plan.get('flow', []), content(outline), page['title'], advice['relation'])
    return dict(**extra, relation=advice['relation'],layout=chosen or '未指定，仅作建议',plannedTitles=actual,
                reason=choice.get('reason') or plan.get('compositionReason',''),
                spacing=list(dict.fromkeys(issues)),
                fit=[r for r in advice['options'] if not chosen or chosen==r['layout']])
