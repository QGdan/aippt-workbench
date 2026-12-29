"""PowerPoint candidate gallery, visual comparison and replay of the chosen editable source."""
from copy import copy
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory

from pydantic import Field
from .routes import PRESENTATION_REVISION
from ..audit import text_overflows
from ..contracts import Model
from ..runtime import read_json, write_json, sha256
from .design_decision import Choice, ContentPlan
from .proof_review import PanelPlan
from .upstream_studio import AuthoredPage, export_native
from .cover_preview import render
from .svg_layout_bounds import group_requests


class Alternative(AuthoredPage):
    assetPlan: PanelPlan | None = None
    assetNeeds: list[str] | None = Field(default=None,max_length=8)
    layoutPlan: ContentPlan
    designChoice: Choice
    visualBlueprint: str = Field(min_length=1)


class Verdict(Model):
    proofId: str = Field(pattern='^[a-f0-9]{16}$')
    firstRead: str = Field(min_length=1, max_length=300)
    hierarchy: str = Field(min_length=1, max_length=300)
    materialFit: str = Field(min_length=1, max_length=300)
    tradeoff: str = Field(min_length=1, max_length=500)
    residualRisk: str = Field(min_length=1, max_length=300)


def signature(rows):
    """Use measured relative positions, independent of scale, colour and SVG IDs."""
    cells = []
    for row in rows:
        if row.get('coordinateSpace') != 'slide' or not row.get('text', '').strip():
            continue
        x,y,w,h = row['bound']
        cells.append((''.join(row['text'].split()), x+w/2, y+h/2))
    cells.sort()
    axes = []
    for i, (_,x,y) in enumerate(cells):
        for _,u,v in cells[:i]:
            axes.append(('right' if x>u else 'left') if abs(x-u)>abs(y-v)
                        else ('below' if y>v else 'above'))
    return [t for t,_,_ in cells], axes


def reading_focus(rows):
    """Measured slide text only. Cell-local boxes cannot be compared with slide coordinates."""
    from math import hypot
    from statistics import median

    lines = [r for r in rows if r.get('coordinateSpace')=='slide' and
             r.get('bound') and r.get('text','').strip() and (r.get('fontSize') or 0)>0]
    if not lines:
        return {}
    typical = median(r['fontSize'] for r in lines)
    measures, limits, groups = {}, [], {}
    for r in lines:
        text = ''.join(r['text'].split())
        if re.search('仅供|非报价|不是|不含|未经|暂估|模拟|示意|演示|尚未|不代表|不构成|不等于|不适用',text):
            limits.append(r)
        for value in set(re.findall(r'(?<![\d.])[-+]?\d+(?:,\d{3})*(?:\.\d+)?(?:亿元|万元|元|%|％|人次|人|天|小时|项|家|次)',text)):
            measures.setdefault(value.replace('％','%'),[]).append(r)
        if r.get('groupPath'):
            group = tuple(r['groupPath'])
            groups[group] = groups.get(group,0) + (r.get('lineCount') or 1)

    def gap(a,b):
        x,y,w,h = a['bound']
        u,v,s,t = b['bound']
        return hypot(max(0,u-x-w,x-u-s),max(0,v-y-h,y-v-t))

    signals = []
    for value, hits in measures.items():
        anchor = max(hits,key=lambda r:r['fontSize'])
        if len(hits)==1 and anchor['fontSize'] < typical*1.25:
            continue
        signal = dict(value=value, mentions=len(hits), largestId=anchor.get('shapeId'),
                      emphasizedIds=[r.get('shapeId') for r in hits if r['fontSize']>=typical*1.25])
        if limits:
            near = min(limits,key=lambda r:gap(anchor,r))
            signal.update(nearestCaveatId=near.get('shapeId'), gapPt=round(gap(anchor,near),1))
        signals.append(signal)
    signals.sort(key=lambda s:(len(s['emphasizedIds']),s['mentions']),reverse=True)
    return dict(values=signals[:6], busiestGroups=[dict(path=k,lines=v) for k,v in
                sorted(groups.items(),key=lambda pair:-pair[1])[:3]],
                check='只计页级字框。复核同值是否重复强调、最近限制语是否适用、密集组能否拆成角色与动作。')


def editorial_review(rows, body_pt):
    """Compare reading groups in slide coordinates; never mix cell-local offsets into distances."""
    from .type_scale import QUANTITY
    focus=reading_focus(rows)
    groups={}
    risks={}
    for r in rows:
        if r.get('coordinateSpace')!='slide' or not r.get('bound') or not r.get('text','').strip():
            continue
        key=tuple(r.get('groupPath') or [r.get('shapeId')])
        groups.setdefault(key,[]).append(r)
        if QUANTITY.fullmatch(''.join(r['text'].split())):
            risks['detached']='独立数值请并回语句或表内，收回留白'
    values=focus.get('values',[])
    if any(v['mentions']>1 for v in values):
        risks['repeat']='同值重复出现，核对口径与锁定标题，避免复述合计'
    if any(v.get('gapPt',0)>3*body_pt for v in values):
        risks['scope']='复核条件是否远离所限定的主张，按适用范围靠近'
    for lines in groups.values():
        ordered=sorted(lines,key=lambda r:r['bound'][1])
        if len(ordered)>=5:
            risks['density']='长组按任务拆分角色、时间和动作，核对断句与其他区域疏密'
        for a,b in zip(ordered,ordered[1:]):
            x,y,w,h=a['bound']
            u,v,s,t=b['bound']
            if min(x+w,u+s)>max(x,u) and v-y-h>1.6*body_pt:
                risks['gap']='同组上下空档较大，检查标题与正文间距，重排缩小后的空区'
    focus.update(issues=risks,check='复核主张与证据、条件归属、分组和对齐。单元格只供查数，不按页坐标评估。')
    return focus


def decision_review(rows, focus):
    """Identify mixed decision/action groups and conditions detached from the request."""
    lines=[r for r in rows if r.get('coordinateSpace')=='slide' and r.get('bound') and r.get('text')]
    def matches(pattern):
        return [r for r in lines if re.search(pattern,r['text'])]
    requests=matches('提请|待批|待审|请求批准|申请批准')
    if not requests:
        return
    issues=focus['issues']
    def group(r):
        return tuple(r.get('groupPath') or [r.get('shapeId')])
    actions=matches('落实|组织|培训|执行安排|实施|适配|交付')
    for key in set(map(group,requests)) & set(map(group,actions)):
        same=[r for r in lines if group(r)==key]
        if len(same)>=4:
            issues['roles']='审批请求与执行同组，复核能否按动作区分角色。用组名、间距或分隔线区分，别给金额加大字。'
    conditions=matches('内部演示|非报价|不是报价|不代表|不构成|仅供')
    if conditions:
        def gap(a,b):
            x,y,w,h=a['bound']
            u,v,s,t=b['bound']
            return round((max(0,u-x-w,x-u-s)**2+max(0,v-y-h,y-v-t)**2)**.5,1)
        focus['requestScopeGapPt']=min(gap(a,b) for a in requests for b in conditions)
        if focus['requestScopeGapPt']>3*max(r['bound'][3] for r in conditions):
            issues['scope']='范围说明离请求较远。将适用状态与请求合读，口径就近放在表头，勿重复合计。'


def shared_issues(views):
    if len(views)<2:
        return []
    issues=[v.get('readingFocus',{}).get('issues',{}) for v in views]
    return [msg for key,msg in issues[0].items() if all(key in other for other in issues[1:])]


def inspect(path):
    report = read_json(path/'render/office-result.json')
    rows = report['textBounds']
    text, axes = signature(rows)
    return dict(text=text, axes=axes, overflow=[r['name'] for r in rows if text_overflows(r)],
                minPt=min((round(r['fontSize'],1) for r in rows if r.get('fontSize',0)>0),default=None))


def content_groups(blueprint):
    """Compare fact membership independently of generated IDs, positions and colours."""
    flow = (blueprint.get('layoutPlan') or {}).get('flow', [])
    return sorted(sorted(set(row['contentIds'])) for row in flow if row.get('contentIds'))


def relationship(first, other):
    if first['sha256']==other['sha256']:
        return '同图'
    if first['text'] != other['text']:
        return '文字或分组变化，另核内容等价'
    if not first['axes']:
        return '缺少可比文字位置'
    return '文字空间关系变化' if first['axes'] != other['axes'] else '同一文字结构'


def visual_options(page, selection, assets):
    """Consider only real assets and authorized native donors; never invent a component."""
    refs = set(page.get('sourceIds', []))
    pictures = []
    for asset in assets:
        if asset.get('kind') != 'image' or not asset.get('sourceId'):
            continue
        tied = asset['sourceId'] in refs
        w,h = asset.get('width'), asset.get('height')
        ratio = round(w/h, 2) if w and h else None
        pictures.append(dict(assetId=asset['assetId'], sourceId=asset['sourceId'],
                             pageSource=tied, aspect=ratio, use='核对原图再举证' if tied else '相关性待核'))
    pictures.sort(key=lambda p:not p['pageSource'])
    donors = []
    for c in selection.get('componentCandidates', []):
        fit = c.get('preflight') or {}
        donors.append(dict(componentId=c['componentId'], sourceSlide=c['sourceSlide'],
                           groups=c['groupIds'], layout=c['layout'], sparePt=fit.get('sparePt')))
    donors.sort(key=lambda d:(d['sparePt'] is None, -(d['sparePt'] or 0)))
    return dict(images=pictures[:4], moreImages=len(pictures)>4, components=donors,
                original=bool(selection.get('sourceSlide')), background=bool(selection.get('hybridBackground')),
                fallback='无可核验证据时用可编辑文字或真实数据。生成素材只作获授权的示意。')


def image_fit(svg, assets):
    """Measure the actual source before embedding it, without guessing crop quality."""
    from PIL import Image
    from lxml import etree as E
    known = {a['assetId']:a for a in assets}
    root = E.fromstring(svg.encode(), E.XMLParser(resolve_entities=False,no_network=True))
    results = []
    for node in root.xpath('//*[local-name()="image"]'):
        href = node.get('href') or node.get('{http://www.w3.org/1999/xlink}href','')
        if not href.startswith('asset:'):
            continue
        key = href[6:]
        if key not in known:
            raise ValueError('未知素材 '+key)
        with Image.open(known[key]['path']) as image:
            width,height = image.size
        item = dict(assetId=key,sourcePixels=[width,height])
        try:
            w,h = (float(node.get(k,'').removesuffix('px')) for k in ('width','height'))
            if w <= 0 or h <= 0:
                raise ValueError
            ratio = (width/height)/(w/h)
            item.update(frame=[w,h],occupiedFraction=round(min(ratio,1/ratio),3),
                        contain=[round(min(w,h*width/height),1),round(min(h,w*height/width),1)],
                        mode=node.get('preserveAspectRatio','xMidYMid meet'))
        except ValueError:
            item['status']='需核对实际图框'
        results.append(item)
    return results


def render_page(tools, path, contour=None):
    sid = tools.pages[0]['slideId']
    direction, revision = tools.blueprint(sid)
    bp = direction['blueprint']
    regions = group_requests({sid:direction}, tools.pages, tools.folder,
                             (tools.pack or {}).get('adaptation', {}).get('canvas',[1280,720]))
    (path/'svg_output').mkdir(parents=True, exist_ok=True)
    shutil.copyfile(tools.folder/'svg_output/001.svg',path/'svg_output/001.svg')
    deck = export_native(path,tools.ctx.metadata['config'],native=True,anchor_text=True,precise_frames=tools.revision() in range(65,PRESENTATION_REVISION+1),
                         theme=tools.theme,local_font_metrics=True,scene_effects=tools.revision() in range(58,PRESENTATION_REVISION+1),layout_regions=regions,
                         clusters=(tools.knowledge or {}).get('clusters'),languages=(tools.knowledge or {}).get('languages'))
    if tools.native_template:
        from .template_adaptation import compose
        hybrid = tools.ctx.metadata.get('layoutSelections',{}).get(sid,{}).get('hybridBackground')
        background = bp.get('backgroundRef')
        row = dict(slideId=sid,pageMode='svg-native',texts=[],replaceShapeIds=[],explanation='整页构图试排',
                   sourceSlide=background or tools.pack['adaptation']['pages'][0]['sourceSlide'],
                   preserveTemplateBackground=bool(background))
        if hybrid:
            row.update(hybridBackground=hybrid,sourceSlide=hybrid['sourceSlide'],preserveTemplateBackground=True)
        deck = compose(tools.pack,[row],path,deck,[1])
    if contour:
        from .contour_flow import check_render, slide_scale
        scale = slide_scale(deck)
    from .process_geometry import preview
    image,flow=preview(tools,sid,deck,path,render)
    if contour:
        check_render(*contour,scale,read_json(path/'render/office-result.json'))
    return image, revision, flow


def snapshot(tools, root, contour=None):
    from .codex_tools import stable_hash
    sid = tools.pages[0]['slideId']
    authored = read_json(tools.folder/'pages'/sid/'authored.json')
    design = read_json(tools.folder/'design.json')
    digest = sha256(tools.folder/'svg_output/001.svg')
    with TemporaryDirectory(dir=root) as tmp:
        path = Path(tmp)
        image, revision, flow = render_page(tools,path,contour)
        item = dict(**inspect(path), sha256=sha256(image), blueprintRevision=revision,
                    svgHash=digest, assets=sorted(set(re.findall(r'asset:([\w.-]+)',authored['svg']))),
                    choice=design['pages'][0]['blueprint'].get('designChoice'))
        if flow is not None:item['processGeometry']=flow
        if tools.revision() in range(53,PRESENTATION_REVISION+1):
            from .visual_comparison import evidence
            item['visualEvidence'] = evidence(path,image,tools.revision() in range(54,PRESENTATION_REVISION+1))
        if tools.revision() in range(64,PRESENTATION_REVISION+1):
            rows=read_json(path/'render/office-result.json')['textBounds']
            item['readingFocus']=editorial_review(rows,tools.knowledge['typePt']['body'])
            if tools.revision() in range(65,PRESENTATION_REVISION+1):
                decision_review(rows,item['readingFocus'])
        elif tools.revision()==63:
            item['readingFocus'] = reading_focus(read_json(path/'render/office-result.json')['textBounds'])
        if tools.revision() in range(66,PRESENTATION_REVISION+1):
            item['contentGroups']=content_groups(design['pages'][0]['blueprint'])
        token = stable_hash([design,authored,item])[:16]
        target = root/token
        target.mkdir(exist_ok=True)
        shutil.copyfile(image,target/'page.png')
        write_json(target/'source.json',dict(design=design,authored=authored,item=item))
    return dict(**item,proofId=token,imageFile=str((target/'page.png').relative_to(tools.ctx.root)))


def alternate(tools, alt, tmp, palette=None):
    """Run the same design, permissions and materialization path without replacing the primary draft."""
    branch = copy(tools)
    branch.folder = Path(tmp)
    for asset in (tools.folder/'images').glob('*/asset.json'):
        write_json(branch.folder/'images'/asset.parent.name/'asset.json',read_json(asset))
    design = read_json(tools.folder/'design.json')
    if palette is not None:
        design['palette'] = palette
    page = design['pages'][0]
    page['visualBlueprint'] = alt.visualBlueprint
    page['blueprint'].update(layoutPlan=alt.layoutPlan.model_dump(mode='json'),
                             designChoice=alt.designChoice.model_dump(mode='json'))
    for field in ('assetPlan','assetNeeds'):
        if getattr(alt,field) is not None:
            page['blueprint'][field] = alt.model_dump(mode='json')[field]
    branch.design(tools.calls['ppt_save_design'][0].model_validate(design))
    sid = page['slideId']
    previous = tools.folder/'pages'/sid/'authored.json'
    draft = read_json(previous) if previous.is_file() else {}
    data = alt.model_dump(mode='json',exclude={'layoutPlan','designChoice','visualBlueprint','assetPlan','assetNeeds'})
    data.update(slideId=sid,blueprintRevision=branch.blueprint(sid)[1],
                speakerNotesAppend=draft.get('speakerNotesAppend',''))
    value = tools.calls['ppt_write_page'][0].model_validate(data)
    return branch, branch.write_page(value,preview=False)


def compare(tools, alt, materials):
    root = tools.folder/'gallery'
    root.mkdir(exist_ok=True)
    views = [dict(snapshot(tools,root),imageFit=materials)]
    result = {}
    if alt:
        try:
            with TemporaryDirectory(dir=root) as tmp:
                branch, feedback = alternate(tools,alt,tmp)
                second = snapshot(branch,root)
                result['comparison'] = relationship(views[0],second)
                if second['sha256'] != views[0]['sha256']:
                    second['imageFit']=feedback.get('imageFit',[])
                    views.append(second)
                    result['alternateTypeFeedback'] = feedback.get('typeFeedback',[])
        except ValueError as exc:
            result['alternateError'] = str(exc)
    if len(views)==1:
        result['comparison'] = '仅一张有效实图，不能声称异构比较'
    for view in views:
        view.pop('text')
        view.pop('axes')
    write_json(root/'latest.json',views)
    if tools.revision() in range(64,PRESENTATION_REVISION+1):result['sharedIssues']=shared_issues(views)
    if tools.revision() in range(66,PRESENTATION_REVISION+1) and len(views)>1 and views[0]['contentGroups']:
        first, second = (v['contentGroups'] for v in views)
        if first == second:
            result['groupComparison']='内容分组相同。位置变化不代表解决了共同问题。'
        elif sorted(sum(first, [])) != sorted(sum(second, [])):
            result['groupComparison']='内容绑定范围或重复次数变化，先核对遗漏与重复。'
        else:
            result['groupComparison']='相同内容采用不同分组，比较关联事实能否连读。'
    return dict(views=views,**result)


def confirmed_proof(tools,reply):
    """Bind an actual successful MCP preview response, not just authored.json, to this chapter."""
    from ..contracts import contained
    content=reply.get('content',[])
    if reply.get('isError') or not content or not any(p.get('type')=='image' for p in content):
        raise ValueError('试排未返回实际页图，不能交付候选')
    status=json.loads(content[0]['text']);sid=tools.pages[0]['slideId']
    if status.get('status')!='page_ready' or status.get('slideId')!=sid:
        raise ValueError('未收到目标页的 page_ready 回执')
    path=tools.folder/('gallery' if tools.gallery else 'covers')/'latest.json'
    if not path.is_file():raise ValueError('缺少本次候选清单，不能合稿')
    saved=read_json(path);views=saved if tools.gallery else saved['views']
    svg_hash=sha256(tools.folder/'svg_output/001.svg');revision=tools.blueprint(sid)[1]
    if not views or (tools.gallery and (views[0]['svgHash']!=svg_hash or views[0]['blueprintRevision']!=revision)) or (
            not tools.gallery and saved['source']!=svg_hash):
        raise ValueError('候选与当前页面蓝图或 SVG 不符')
    if len(views)!=sum(part['type']=='image' for part in content) or any(
            sha256(contained(tools.ctx.root,v['imageFile']))!=v['sha256'] for v in views):
        raise ValueError('候选实图与清单不一致')
    return dict(slideId=sid,blueprintRevision=revision,svgHash=svg_hash,manifest=sha256(path),count=len(views))


def choose(tools, verdict):
    from .codex_tools import stable_hash, dependency_hash
    root = tools.folder/'gallery'
    if not (root/'latest.json').is_file():
        raise ValueError('请先写页生成实图')
    views = read_json(root/'latest.json')
    selected = next((v for v in views if v['proofId']==verdict.proofId),None)
    if not selected:
        raise ValueError('请从最近一次整页预览中选择 proofId')
    path = root/verdict.proofId
    source = read_json(path/'source.json')
    design,draft,item = (source[k] for k in ('design','authored','item'))
    if (stable_hash([design,draft,item])[:16] != verdict.proofId or
            sha256(path/'page.png') != item['sha256']):
        raise ValueError('样张或源文件已变化，需重新预览')
    sid = tools.pages[0]['slideId']
    primary = read_json(root/views[0]['proofId']/'source.json')
    active = read_json(tools.folder/'pages'/sid/'authored.json')
    current = read_json(tools.folder/'design.json')
    if not any(current==s['design'] and active==s['authored'] and
               sha256(tools.folder/'svg_output/001.svg')==s['item']['svgHash'] for s in [primary,source]):
        raise ValueError('当前蓝图或画面已更新，请先重新预览')
    if draft['dependencyHash'] != dependency_hash(draft,tools.effective_spec(),
                                                  tools.ctx.root,tools.folder):
        raise ValueError('素材或数据已变化，请先重新预览')
    if current != design or active != draft:
        tools.design(tools.calls['ppt_save_design'][0].model_validate(design))
        payload = {k:v for k,v in draft.items() if k not in ('assetRefs','dependencyHash')}
        tools.write_page(tools.calls['ppt_write_page'][0].model_validate(payload),preview=False)
    if sha256(tools.folder/'svg_output/001.svg') != item['svgHash'] or tools.blueprint(sid)[1]!=item['blueprintRevision']:
        raise ValueError('重放结果与已选样张源不一致，请重新预览')
    trace = {k:selected[k] for k in ('recipe','revision','visualEvidence','layoutDelta','artDirection','bandPlan','imagePairs','scenePlan','readingFocus','composition','jointPlan','contourPlan','balance','sceneReview') if k in selected}
    if tools.revision() in range(53,PRESENTATION_REVISION+1):
        trace['alternatives'] = [dict(proofId=v['proofId'],recipe=v.get('recipe'),evidence=v.get('visualEvidence'),
                                      **({k:v[k] for k in ('layoutDelta','artDirection','bandPlan','imagePairs','scenePlan','readingFocus','composition','jointPlan','contourPlan','balance','sceneReview') if k in v}))
                                 for v in views if v!=selected]
    write_json(root/'choice.json',dict(**verdict.model_dump(),**trace,imageSha256=item['sha256'],
                                     svgHash=item['svgHash'],blueprintRevision=item['blueprintRevision'],
                                     candidates=[v['proofId'] for v in views]))
