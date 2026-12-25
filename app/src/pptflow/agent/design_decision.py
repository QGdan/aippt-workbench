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


def feedback(book,outline,selection,blueprint):
    choice=blueprint.get('designChoice') or {}
    page=dict(outline,title=blueprint.get('headline') or outline['title'])
    advice=guide(book,page,selection,choice.get('relation'))
    chosen=choice.get('layout')
    if chosen and chosen!='custom' and chosen not in [v['layout'] for v in advice['options']]:
        raise ValueError('请使用该关系对应的 layout，另行设计请用 custom')
    plan=blueprint.get('layoutPlan') or {}
    issues=[]
    boxes=[v['box'] for v in plan.get('flow',[]) if v.get('box')]
    for i,(x,y,w,h) in enumerate(boxes):
        for a,b,c,d in boxes[:i]:
            horizontal=min(x+w,a+c)-max(x,a)
            vertical=min(y+h,b+d)-max(y,b)
            if horizontal>0 and vertical>0:issues.append('检查跨组叠放是否遮挡')
            elif (horizontal>0 and vertical> -12) or (vertical>0 and horizontal> -12):
                issues.append('相邻组间隙小于12逻辑像素，检查分组')
    actual=[]
    for row in plan.get('flow',[]):
        if not row.get('box'):continue
        w,h=row['box'][2:]
        if row.get('priority')=='primary' and ('标题' in row.get('role','') or '题名' in row.get('role','')):
            pt=book['typePt']['cover' if advice['relation']=='cover' else 'title']
            length=advance(page['title'],pt,bold=True)
            actual.append(dict(group=row.get('newIds'),width=w,height=h,pt=pt,titleWidth=length,
                               check='建议换行或扩区' if length and length>w else '复核实际字形'))
    return dict(relation=advice['relation'],layout=chosen or '未指定，仅作建议',plannedTitles=actual,
                reason=choice.get('reason') or plan.get('compositionReason',''),
                spacing=list(dict.fromkeys(issues)),
                fit=[r for r in advice['options'] if not chosen or chosen==r['layout']])
