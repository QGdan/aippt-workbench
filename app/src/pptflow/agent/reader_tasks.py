"""Frozen editorial methods and reader intent for presentation@49."""
import re
from ..runtime import APP, read_json
from .design_knowledge import snapshot

# The cue is evidence for a possible reading, never a command to rewrite facts.
METHODS = {
    'cover': ('立题', '封面|扉页|题名与署名', '让观众复述主题', '短题可居中，长题靠连续负空间', '多项请求需另作决策页'),
    'decision': ('决策', '待决事项|提请|是否批准|请确认|待确认|请求批准|请批复|确认.{0,8}安排', '明确要决定什么', '请求与边界成对，状态紧邻动作', '历史批准记录不等于本次请求'),
    'allocation': ('核算', '预算分配|预算表|资金构成|费用明细|支出计划|资金分配', '核对总分与上限', '总额、明细和口径共用数值轴', '分母缺失或口径不同不用占比图'),
    'timeline': ('排期', '阶段计划|里程碑|时间轴|分阶段|路线图|排期', '找到节点和责任', '同序标时间和交付', '无时间依据不暗示等时跨度'),
    'process': ('操作', '回路|流程|闭环|泳道|步骤|先后顺序', '知道下一步动作', '按依赖连接动作，分支写明条件', '并列职责不用箭头'),
    'trend': ('读趋势', '趋势|月度变化|走势|折线图|历年|逐月', '看变化方向与例外', '时间连续才连线，预测区分实绩', '单时点不能推断走势'),
    'geography': ('定位', '地图|地域分布|区域分布|空间分布', '定位发生地点', '位置和数值分工，旁列精确读数', '仅比大小不用面积暗示数量'),
    'comparison': ('比较', '对比|比较|排名|差距|问题分布|柱形图|横比|优劣|逐项核对', '按同维度找差异', '同字段对齐，单位同行，优先共基线', '字段含义不同或单位不明先分述'),
    'concept': ('理解', '中心关系|架构|知识结构|思维导图|原理', '理解核心和组成', '核心与部件邻接，连接有明确语义', '没有共享中心不用环绕'),
    'parallel': ('浏览', '并列|要点|分类|职责|目录|优势|逐一介绍|分别介绍', '逐项识别对象', '同级等权，按对象分组', '若需跨对象查值改按字段组织'),
    'evidence': ('论证', '证据|证明|验证|论证|依据|支持结论', '判断主张是否成立', '证据紧邻主张，限制跟随对应读数', '场景示意不能证明结果'),
}


def freeze(brief, goal='', *, gallery=False, references=False, studio=False, art=False, guided=False, bands=False, rhythm=False, fusion=False, freeform=False, contour=False, direction=False, joint=False, modular=False, focus_review=False, plain_data=False, editorial=False, separate_duties=False):
    book = snapshot()
    version = 51 if separate_duties else 50 if editorial else 49 if plain_data else 48 if focus_review else 47 if modular else 46 if joint else 45 if direction else 44 if contour else 43 if freeform else 42 if fusion else 41 if rhythm else 40 if bands else 39 if guided else 38 if art else 37 if studio else 36 if references else 35 if gallery else 34
    if references:
        book['patterns'] = read_json(APP/f'agent-skills/ppt-art-director-v{version}/patterns.json')
    book['adapters'] = read_json(APP/f'agent-skills/ppt-art-director-v{version}/references.json')
    context = ' '.join((brief.get('purpose', ''), goal))
    mode = ('reading' if re.search('自读|会前阅读|阅读版|书面材料', context)
            else 'meeting' if re.search('决策会|评审会|审议|审批会', context) else 'projection')
    book.update(revision=2, methods=METHODS.copy(), mode=mode,
                audience=brief.get('audience', ''), purpose=brief.get('purpose', ''),
                spacing=dict(margin=48, gutter=24, group=16, inset=8, leading=1.32),
                family='Microsoft YaHei')
    book['sources'].update({
        'grouping': ('https://www.frontiersin.org/journals/psychology/articles/10.3389/fpsyg.2012.00230/full',
                     '用距离与相似性表达归属，检查跨组误读。'),
        'position': ('https://doi.org/10.1080/01621459.1984.10478080', '精确比较优先共轴位置。'),
        'grid': ('https://designsystem.digital.gov/components/grid/', '区分外边距、列与栏间隙，数值由画布决定。'),
        'contrast': ('https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html', '用标签或形状同步传达颜色含义。')
    })
    book['caseCues'] = {'1':'竞赛|创赛|路演','2':'政务|政策|党建','3':'学术|答辩|论文','4':'教学|课程|知识',
                        '5':'文化|课堂','6':'非遗|传承','7':'案例|器物','8':'工作汇报|架构','9':'业绩|复盘',
                        '10':'季度|商业|方案|会议','11':'财务|资金'}
    book['grids']['matrix'] = dict(title=[5,5,90,14], items=[5,24,90,69])
    for key in ('comparison', 'parallel'):
        book['rules'][key][3].insert(1, ('matrix', '按维度逐行，先读字段再横查对象'))
    if mode == 'reading':
        book['typePt'].update(body=17, qualification=15, heading=21, title=29)
    if mode == 'meeting':
        book['typePt'].update(qualification=19, number=32)
    if plain_data:
        book["plainData"]=True
        label,cases,sources,_=book['rules']['allocation']
        book['rules']['allocation']=(label,cases,sources,[
            ('evidence','原生表内核对明细和合计，适用条件就近，职责另组'),
            ('stack','先交代范围与状态，再查分配，按任务组织行动')])
        name,cue,*rest=book['methods']['decision']
        book['methods']['decision']=(name,cue+'|待批[准复]|尚未获批|待审批',*rest)
        book['cases']['2']='政务｜标题与正文层次清楚，边缘装饰避开证据。'

        book["typePt"]["number"]=book["typePt"]["body"]
    if separate_duties:
        book['separateDuties']=True
    return book


def intent(book, page, selection, override):
    scores, evidence, excluded = {}, {}, []
    for field, weight in [('objective', 6), ('title', 4), ('bullets', 2), ('visualSuggestion', 1)]:
        text = page.get(field) or ''
        if isinstance(text, list):
            text = '；'.join(text)
        for key, (_, cue, *_) in book['methods'].items():
            for hit in re.finditer(cue, text):
                before = re.split('[，。；、但而]', text[:hit.start()])[-1]
                if re.search(r'(?:不属于|不作|无需|无须|并非|不是|不用|无需再|不再|不做|禁止|避免|不含|不需|不要求|不宜|不要|不以|未涉及|不涉及|排除|不)[^，。；]{0,5}$', before):
                    excluded.append(key)
                    continue
                if key == 'decision' and re.search('历史|上次|已批|回顾', before):
                    excluded.append(key)
                    continue
                scores[key] = scores.get(key, 0) + weight
                evidence.setdefault(key, []).append(field + '·' + hit.group())
                break
    if (selection.get('hybridBackground') or {}).get('layeredCover'):
        scores['cover'] = 20
        evidence['cover'] = ['原生封面']
    if selection.get('budgetPanel'):
        scores['allocation'] = scores.get('allocation', 0) + 3
        evidence.setdefault('allocation', []).append('预算组件')
    for key in excluded:
        if not any(x.startswith(('objective', '原生封面')) for x in evidence.get(key, [])):
            scores.pop(key, None)
    ranked = sorted(scores, key=scores.get, reverse=True)
    key = override or (ranked[0] if ranked else 'evidence')
    if key not in book['methods']:
        raise ValueError('可选关系 ' + ', '.join(book['methods']))
    second = next((x for x in ranked if x != key), None)
    doubt = ('由作者指定，复核原文' if override and (not ranked or ranked[0] != key)
             else '缺少直接依据，暂按主张与证据组织' if not ranked
             else '关系接近，请按读者动作取舍' if second and scores[key]-scores[second] <= 2
             else '仅有弱提示，需确认' if scores[key] < 4 else '')
    return dict(primary=key, secondary=second, basis=evidence.get(key, []),
                also=evidence.get(second, []), negated=sorted(set(excluded)), uncertainty=doubt,
                mode=book['mode'], audience=book['audience'], action=book['methods'][key][2],
                objective=page.get('objective') or book['purpose'])
