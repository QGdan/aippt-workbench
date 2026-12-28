"""Match saved outline pages to local native layouts, then freeze the chosen family."""
from collections import Counter
import re

from PIL import Image
from pydantic import Field

from .contracts import Model, contained, load_project
from .planning.draft_models import DraftContent
from .runtime import read_json
from .template_library import local_content_box, manifests, public_folder, snapshot


class MatchRequest(Model):
    outline: DraftContent
    templateId: str = Field(default='auto', pattern=r'^[a-z][a-z0-9_-]{0,63}$')
    route: str = 'auto'


def _source_images(root, spec, pages):
    wanted = {sid for page in pages for sid in page.get('sourceIds', [])}
    known = {s['sourceId'] for s in spec['sources']}
    images = {}
    for item in spec['assetManifest']['assets']:
        sid = item.get('sourceId')
        if item.get('kind') != 'image' or sid not in wanted or sid not in known:
            continue
        try:
            with Image.open(contained(root, item['path'])) as image:
                if image.format not in ('PNG', 'JPEG'):
                    continue
                w, h = image.size
        except (OSError, ValueError):
            continue
        images.setdefault(sid, []).append((item['assetId'], w/h))
    return images


def _need(page, images, tables):
    text = ' '.join(page.get(k, '') for k in ('title','objective','visualSuggestion'))
    sources = page.get('sourceIds', [])
    photos = [item for sid in sources for item in images.get(sid, [])]
    count = len(page.get('bullets', []))
    text = re.sub(r'(?:不设|无需|不要|不做|不含|不需要|不使用|不加|无)(?:单独|另设)?(?:封面|开场标题)', '', text)
    if re.search('封面|开场标题', text):
        role = 'cover'
    elif tables.intersection(sources) and re.search('表格|预算表|明细表|数据表', text):
        role = 'table'
    elif tables.intersection(sources) and re.search('趋势|折线|时间序列', text):
        role = 'trend'
    elif tables.intersection(sources) and re.search('柱图|柱状|条形|分类对比', text):
        role = 'comparison'
    elif re.search('时间轴|阶段|实施步骤|里程碑|进度计划', text):
        role = 'steps'
    elif re.search('闭环|流程|回路|关系图|架构图', text):
        role = 'process'
    elif photos:
        role = 'photo'
    elif count == 3:
        role = 'parallel'
    else:
        role = None
    return role, count, photos


def _options(pack, preview, need, manual):
    role, count, photos = need
    entries = []
    for layout in pack['adaptation']['pages']:
        n = layout['sourceSlide']
        if n < 1 or n > len(preview):
            continue
        title = layout.get('layout') or layout.get('role') or f'原版第 {n} 页'
        candidate = dict(sourceSlide=n, title=title, preview=preview[n-1]['image'],
                         notes=layout.get('titleGuide',''), score=0)
        slots = layout.get('pictureSlots') or []
        if slots:
            if role != 'photo' or not photos:
                if not manual:
                    continue
                candidate['reason'] = '此原版有照片框，但没有匹配的已登记图片；保留原图，仅适配文字。'
                entries.append(candidate)
                continue
            slot = slots[0]
            w, h = slot['framePt']
            ratio = w/h
            retained, asset = max((min(ar/ratio,ratio/ar), aid) for aid,ar in photos)
            if retained < .70:
                if not manual:
                    continue
                candidate.update(reason='原页含照片框，但本页没有适配的已登记照片；将保留原图，不自动替换。')
                entries.append(candidate)
                continue
            groups = len(layout['pairs'])
            if count > groups + 1 or count < groups - 1:
                continue
            context = groups == count + 1
            suggestion = '可将背景单列一组' if context else '每组提炼一个要点' if groups==count else '合并相近要点，详情入讲稿'
            candidate.update(score=100 + round(100*retained) + (8 if context else 4 if groups==count else 0),
                             imageAssetId=asset, pictureShapeId=slot['shapeId'],
                             reason=f'居中裁切保留约 {retained:.0%} 画面，{groups} 组短文。{suggestion}。')
        else:
            # Only declared capacities are eligible. A locked decorative image is not a photo slot.
            kind = layout.get('matchRole')
            if kind is None and pack['id']=='blue-gold-sail':
                kind = {1:'cover',6:'parallel',9:'trend',12:'comparison',18:'process',23:'steps',24:'table'}.get(n)
            if role and role == kind and (kind!='steps' or count == 5):
                candidate.update(score=140,reason=f'内容结构匹配「{title}」，沿用原版排版。')
            elif pack.get('provenance',{}).get('runtime') and kind != 'cover' and (manual or role not in ('photo','table','trend','comparison','cover')):
                capacity = layout.get('bodyCount',0)
                if capacity and count:
                    candidate.update(score=max(1, 100-20*abs(capacity-count)-len(layout['textRoles'])),
                                     reason=f'原版含 {capacity} 处长文本，按 {count} 个要点填充。')
                elif manual and layout.get('shortTextCount') and count and role not in ('cover','photo','table','trend','comparison'):
                    short=layout['shortTextCount']
                    candidate.update(score=max(2,50-8*abs(short-count)),
                                     reason=f'原版有 {short} 个短文字框，按实际容量提炼。')
                elif manual:
                    candidate.update(score=0 if role=='cover' and pack.get('revision',0)>=4 else 1,
                                     reason='按现有原生文字框提炼短文。')
                else:
                    continue
            elif not manual and role in ('table','trend','comparison') and layout.get('contentBox'):
                candidate['reason']='待从实际原件核实数据框。'
            elif manual:
                candidate['reason'] = '手选原页，制作前核对文字容量和原有图片。'
            else:
                continue
        entries.append(candidate)
    return sorted(entries, key=lambda v: (-v['score'], v['sourceSlide']))


def business_data_capability(pack,profile,data,role,sid,table=None):
    """Preflight source-only promises. Rendering still validates the actual authored content."""
    from .agent.template_adaptation import verified_foreground_text
    if profile.get('narrativeSlot'):raise ValueError('叙事限定空带不承载数据图表。')
    if local_content_box(profile,pack['adaptation'].get('canvas',[1280,720])) is None:
        raise ValueError('缺少已登记的局部内容区')
    if not profile.get('foregroundText'):
        raise ValueError('未核验业务标题与样例文字的处理权限')
    actions=verified_foreground_text(pack,profile,data,sid)
    if not any(row['role'] in ('title','headline','short-title') and row['action']!='clear' for row in actions):
        raise ValueError('没有可填写的业务标题')
    from .agent.content_frame import source_plan
    return source_plan(pack,profile,data,role,sid,table)

def match_outline(root, outline, template_id='auto', route='auto', *, forced_family=None, strict_slides=(), structured_narratives=True, resource_plan=None, config=None):
    pages = outline.get('pages', [])
    fallback = dict(familyId=None, familyTitle='', summary='没有匹配的原版，按内容自由构图。',
                    pages=[dict(slideId=p['slideId'], selected=None, options=[], reason='使用自由构图。') for p in pages])
    if route == 'svg-native' or not pages:
        return fallback
    if forced_family and template_id not in ('auto', forced_family):
        raise ValueError('逐页选择与所选套系不一致，请刷新推荐')
    manual = template_id != 'auto'
    selected_family = forced_family or template_id
    if selected_family.startswith('quark-'):
        manual = True
    spec = load_project(root).model_dump(mode='json')
    images = _source_images(root,spec,pages)
    tables = {s['sourceId'] for s in spec['sources'] if s['path'].lower().endswith(('.csv','.xlsx'))}
    needs = [_need(p,images,tables) for p in pages]
    from .narrative_layout import demand as narrative_demand, source_plan as narrative_plan
    narratives=[narrative_demand(p) if structured_narratives and p['slideId'] not in strict_slides and req[0] not in ('table','trend','comparison','photo','cover') else None for p,req in zip(pages,needs)]
    packs = manifests()
    # Select ONE catalog reference from the AI outline. Previewing or editing never downloads it.
    # Keep specialist local bindings for data charts, process diagrams and user photos.
    if selected_family == 'auto' and not any(narratives) and all(role in ('cover', 'parallel', None) for role,_,_ in needs):
        from .quark_runtime import QUEUE, choose_candidate, resource_plan as shortlist
        from .resource_library import location
        if resource_plan is not None and QUEUE.is_file() and location(config).is_file():
            suggestions = shortlist(outline,config)
            if suggestions:
                resource_plan.update(suggestions)
                first = suggestions['choices'][0]
                return dict(fallback,pendingQuarkCode=first['reference'],resourcePlan=suggestions,
                            summary='AI 将按大纲查找同套原页，选定后再读取一份夸克原件。')
        candidate = choose_candidate(outline) if resource_plan is None and QUEUE.is_file() else None
        if candidate:
            selected_family = 'quark-' + candidate['resourceId'][:16]
            if not any(p['id']==selected_family and p.get('provenance',{}).get('sourceResourceId')==candidate['resourceId'] for p in packs):
                return dict(fallback, pendingQuarkCode=candidate['code'],
                            summary=f"已选夸克原版 {candidate['title']}，开始制作时按需读取并匹配原页。")
            manual = True
    families = []
    for pack in packs:
        if pack.get('mode') != 'native-pptx' or not pack.get('adaptation'):
            continue
        if selected_family != 'auto' and pack['id'] != selected_family:
            continue
        if not (public_folder(pack['id'])/'preview.json').is_file():
            continue
        preview = read_json(public_folder(pack['id'])/'preview.json')['slides']
        options = [_options(pack,preview,need,manual) for need in needs]
        # Check promising data layouts before ranking families; manual entries may expose an
        # unsupported choice with an explanation, never as an automatically usable page.
        raw=None; checked_pack=None; checks={}; had_blocked=False
        # Recognize purpose and source-verified native group + conditions capacity;
        # a matching bullet count alone is never evidence for these compound layouts.
        if any(narratives):
            from . import template_library as library
            raw=contained(library.pack_folder(pack['id']),pack['nativePptx']).read_bytes()
            checked_pack=library.bind_local_foreground(pack,raw)
            for j,(logical,requirement) in enumerate(zip(pages,narratives)):
                if not requirement:continue
                rows=[]
                for pf in checked_pack['adaptation']['pages']:
                    n=pf['sourceSlide']
                    if not 0<n<=len(preview) or (not manual and not pf.get('narrativeSlot')):continue
                    row=dict(sourceSlide=n,title=pf.get('layout') or pf.get('role') or f'原版第 {n} 页',preview=preview[n-1]['image'],notes=pf.get('titleGuide',''),score=0)
                    try:binding=narrative_plan(checked_pack,pf,raw,requirement,logical['slideId'])
                    except ValueError as exc:
                        row.update(narrativeCapabilityIssue=str(exc),reason=str(exc),blockedMatch=bool(pf.get('narrativeSlot')))
                        had_blocked|=bool(pf.get('narrativeSlot'))
                    else:
                        row.update(score=180,narrativeBinding=binding,narrativeDemand=requirement,localOverlayBox=binding['qualificationBox'],
                            reason='沿用已核验的原生主体组；上下文、终点及条件另列。原始要点和讲稿均保留。')
                    rows.append(row)
                options[j]=sorted(rows,key=lambda z:(-z['score'],z['sourceSlide']))
        for logical,rows,(role,_,_) in zip(pages,options,needs):
            if role not in ('trend','comparison','table') or logical['slideId'] in strict_slides:continue
            from .agent.content_frame import table_demand
            table=None;table_problem=None
            if role=='table':
                try:table=table_demand(spec,logical)
                except ValueError as exc:table_problem=str(exc)
            for row in rows:
                number=row['sourceSlide'];key=(number,role,logical['slideId'])
                if raw is None:
                    from . import template_library as library
                    raw=contained(library.pack_folder(pack['id']),pack['nativePptx']).read_bytes()
                if key not in checks:
                    try:
                        checked_pack=library.bind_local_foreground(pack,raw,{number})
                        pf=next(p for p in checked_pack['adaptation']['pages'] if p['sourceSlide']==number)
                        if table_problem:raise ValueError(table_problem)
                        capability=business_data_capability(checked_pack,pf,raw,role,logical['slideId'],table)
                        checks[key]=(capability,None)
                    except ValueError as exc:checks[key]=(None,str(exc))
                capability,problem=checks[key]
                if problem:
                    if row['score']:
                        had_blocked=True;row['blockedMatch']=True
                    row['score']=0;row['dataCapabilityIssue']=problem
                else:
                    row.update(capability)
                    if capability.get('nativeContentBinding') or capability.get('nativeChartBinding'):row['score']=max(row['score'],140)
        scores = [max((r['score'] for r in rows),default=0) for rows in options]
        coverage = sum(score>0 for score in scores)
        if coverage or manual or had_blocked:
            families.append((coverage, sum(scores), pack, options))
    if not families:
        return fallback
    _, _, pack, choices = max(families, key=lambda x:(x[0],x[1],bool(x[2].get('provenance',{}).get('runtime'))))
    results = []
    used = Counter()
    # A chosen native source is the artwork, not merely a colour reference.
    canvas = pack['adaptation'].get('canvas', [1280,720])
    data_slots = {p['sourceSlide']: box for p in pack['adaptation']['pages']
                  if (box := local_content_box(p, canvas)) is not None}
    for page, options, (role, _, _), narrative in zip(pages, choices, needs, narratives):
        needs_data_slot = role in ('trend','comparison','table')
        if needs_data_slot:
            for option in options:
                box = data_slots.get(option['sourceSlide'])
                if option.get('dataCapabilityIssue'):
                    option['reason']='当前原页不可执行业务数据适配：'+option['dataCapabilityIssue']
                elif box:
                    option['localOverlayBox'] = box
                    option['localOverlayKind'] = 'table' if role == 'table' else 'chart'
                    option['reason'] = '保留原页底图和版式，在已有原生框内处理核准文字；新增图表或表格只放在声明的局部内容区。'
                else:
                    option['reason'] = '该原页未声明可安全使用的局部内容区，不能承载本页图表或表格。'
        candidates = [row for row in options if row['score'] and
                      (not needs_data_slot or row.get('localOverlayBox'))]
        best = max(candidates,key=lambda row:row['score']-min(used[row['sourceSlide']],2)*8,default=None)
        if not best and manual and not needs_data_slot and not narrative and options and not options[0].get('pictureShapeId'):
            # Keep legacy manual packs available without pretending to know the right layout.
            best = options[0] if len(options)==1 else None
        selected = best['sourceSlide'] if best else None
        if best:
            used[selected]+=1
        blocked_reasons=[f"第 {r['sourceSlide']} 页：{r.get('dataCapabilityIssue') or r.get('narrativeCapabilityIssue')}" for r in options if r.pop('blockedMatch',False)]
        for row in options:
            row.pop('score')
        results.append(dict(slideId=page['slideId'],selected=selected, options=options,
                            needsLocalDataSlot=needs_data_slot,
                            reason=best['reason'] if best else '当前匹配原页不能完成该业务适配：'+'；'.join(blocked_reasons) if blocked_reasons else
                            ('未找到可用于该图表或表格的原页局部内容区，请选择带已声明内容区的原页或先适配此页。'
                             if needs_data_slot else '未找到合适的原页，请选择合适的已适配原页。')))
    result=dict(familyId=pack['id'],familyTitle=pack['title'],pages=results,
                summary=f'{sum(used.values())} / {len(pages)} 页匹配原版，可逐页更换。')
    if (resource_plan is not None and not forced_family and not strict_slides and template_id.startswith('quark-')
            and route in ('auto','template-fill') and not any(narratives)
            and all(role not in ('table','trend','comparison','photo') for role,_,_ in needs)):
        from .quark_runtime import selected_plan
        fixed=selected_plan(pack,config)
        if fixed:
            resource_plan.update(fixed)
            result.update(resourcePlan=fixed,summary='AI 会在本套原稿内按内容选页。手动换版后，其余页沿用当前推荐。')
    return result


def freeze_layouts(root, outline, request, *, resource_plan=None, config=None):
    template_id = request.templateId
    if request.route=='hybrid':
        if request.workflowRef not in ('presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72') or template_id not in ('auto','blue-gold-sail'):
            raise ValueError('当前混合路线只支持已核验的蓝金扬帆版式')
        from .agent.template_adaptation import hybrid_background
        cover=request.workflowRef in ('presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72') and len(outline['pages'])==1 and '封面' in request.goal
        pack=snapshot('blue-gold-sail',selected_numbers={1 if cover else 9})[0]
        background=hybrid_background(pack,cover=cover)
        return [pack],{p['slideId']:dict(sourceSlide=None,locked=True,layoutPlanVersion=1,
            hierarchyVersion=1,hybridBackground=background,reason='原生版式底图，透明可编辑前景',
            notes='pageMode=svg-native，省略 layoutRef 和 backgroundRef，标题与正文按 hybridBackground 排布。')
            for p in outline['pages']}
    strict=set(getattr(request,'strictRegionSlides',()))
    plan = match_outline(root,outline,template_id,request.route,forced_family=request.layoutFamily,strict_slides=strict,config=config,resource_plan=resource_plan if not strict else None,structured_narratives=getattr(request,'workflowRef',None) in ('presentation@26','presentation@27','presentation@28','presentation@29','presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'))
    # Recommendation is read-only. Only a creation request may fetch one selected deck.
    if plan.get('resourcePlan'):
        return [], {}
    if plan.get('pendingQuarkCode'):
        from .quark_runtime import create_runtime_pack
        runtime = create_runtime_pack(plan['pendingQuarkCode'])
        plan = match_outline(root,outline,runtime['templateId'],request.route,strict_slides=strict)
        if not plan['familyId']:
            raise ValueError('所选夸克模板没有可用原页，请改选模板')
    family = plan['familyId']
    overrides = request.layoutOverrides
    if strict-{p['slideId'] for p in plan['pages']}:
        raise ValueError('严格局部比较页面不在当前大纲中')
    if (request.layoutFamily and request.layoutFamily != family) or (overrides and (
            not family or set(overrides)-{p['slideId'] for p in plan['pages']})):
        raise ValueError('逐页选择已与大纲或模板不匹配，请刷新推荐')
    if not family and request.route != 'svg-native' and request.templateId != 'auto':
        raise ValueError('所选模板不可用，请重新选择')
    selections = {}
    for page in plan['pages']:
        sid=page['slideId']
        chosen=overrides.get(sid,page['selected'])
        selection=dict(sourceSlide=chosen, locked=sid in overrides, reason=page['reason'], notes='')
        if chosen is not None:
            option=next((v for v in page['options'] if v['sourceSlide']==chosen),None)
            if not option:
                raise ValueError(f'{sid} 所选原页无法匹配当前素材，请刷新推荐')
            if option.get('narrativeCapabilityIssue'):
                raise ValueError(f"{sid}：{option['narrativeCapabilityIssue']} 不会退回整页 SVG。")
            if option.get('dataCapabilityIssue'):
                raise ValueError(f"{sid}：原页 {chosen} 暂不能用于此业务内容：{option['dataCapabilityIssue']}。可改选已适配的原页；不会退回整页 SVG。")
            if page.get('needsLocalDataSlot') and not option.get('localOverlayBox'):
                raise ValueError(f'{sid}：原页 {chosen} 没有已声明的局部内容区。请选有内容区的原页或先适配该页；原页未更改。')
            selection.update({k:v for k,v in option.items() if k not in ('preview','title')})
            selection['preserveSourcePage'] = True
        elif sid in overrides:
            selection['reason']='用户明确选择独立 SVG，不套用本页原版。'
        elif family:
            raise ValueError(f"{sid}：{page['reason']} 不会自动用整页 SVG 替换原版。")
        if sid in strict and chosen is None:
            raise ValueError(f'{sid}：严格局部模式须选择实际原页。')
        if getattr(request,'workflowRef',None) in ('presentation@26','presentation@27','presentation@28','presentation@29','presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72') and sid not in strict:
            selection['layoutPlanVersion']=1
            if request.workflowRef in ('presentation@27','presentation@28','presentation@29','presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'):selection['hierarchyVersion']=1
        selections[sid]=selection
    selected_numbers = {s['sourceSlide'] for s in selections.values() if s['sourceSlide'] is not None}
    if not selected_numbers:
        # No suite chosen or all pages explicitly opted out. Do not invent a source page.
        return [], selections
    pack = snapshot(family, selected_numbers=selected_numbers)[0]
    profiles = {p['sourceSlide']:p for p in pack['adaptation']['pages']}
    # The source page and the permission to insert new shapes are independent of
    # permission to edit literal text in an existing, identified source object.
    from .agent.template_adaptation import verified_foreground_text
    from base64 import b64decode
    checked={};raw=None
    for sid,item in selections.items():
        if item['sourceSlide'] is None:
            continue
        profile=profiles[item['sourceSlide']]
        item.update(textRoles=profile.get('textRoles',{}),titleGuide=profile.get('titleGuide',''))
        if (getattr(request,'workflowRef',None) in ('presentation@70','presentation@71','presentation@72') and sid not in strict
                and pack.get('provenance',{}).get('runtime') and not profile.get('foregroundText')):
            # Native fill already authorizes these exact IDs. Allow the same text to be settled in design.
            item['runtimeTextIds']=sorted(map(int,item['textRoles']))
        if item.get('narrativeBinding'):
            from .narrative_layout import source_plan,demand
            if raw is None:raw=b64decode(pack['nativePptxData'])
            logical=next(page for page in outline['pages'] if page['slideId']==sid)
            needed=demand(logical)
            if needed!=item.get('narrativeDemand') or source_plan(pack,profile,raw,needed,sid)!=item['narrativeBinding']:
                raise ValueError(f'{sid}：原页的叙事结构或空带从推荐到冻结已变化。')
        if item.get('dataRole'):
            if raw is None:raw=b64decode(pack['nativePptxData'])
            actual=business_data_capability(pack,profile,raw,item['dataRole'],sid,item.get('nativeTableDemand'))
            if any(item.get(k)!=v for k,v in actual.items()) or any(item.get(k)!=actual.get(k) for k in ('nativeChartBinding','nativeContentBinding','nativeTableDemand')):
                raise ValueError(f'{sid}：原页能力从推荐到冻结发生变化，请刷新选版。')
        has_box=local_content_box(profile,pack['adaptation'].get('canvas',[1280,720])) is not None
        if sid in strict and item.get('pictureShapeId'):
            raise ValueError(f'{sid}：严格局部比较不能另换照片，请选无需换图的原页。')
        if sid in strict and (not has_box or profile.get('narrativeSlot')):
            raise ValueError(f'{sid}：严格局部模式需要原页已登记的有效内容区。')
        if sid in strict or (item.get('localOverlayKind') and not profile.get('foregroundText')):
            item.update(sourceTextPolicy='strict-region',foregroundText=[])
            item['titleGuide']=item['notes']='严格局部制作：区外原生文字和图片不改，不扩框；需要区外改写时应先补充适配。'
        elif has_box and not item.get('pictureShapeId') and profile.get('foregroundText') and (not profile.get('narrativeSlot') or item.get('narrativeBinding')):
            number=profile['sourceSlide']
            if number not in checked:
                if raw is None:raw=b64decode(pack['nativePptxData'])
                checked[number]=verified_foreground_text(pack,profile,raw,sid)
            item.update(sourceTextPolicy='declared-foreground',foregroundText=checked[number],
                        textRoles={**item['textRoles'],**{str(r['shapeId']):r['role'] for r in checked[number]}})
            item['titleGuide']=item['notes']='按 foregroundText 原位处理，使用原框 boxPt，不扩框。按原字号提炼业务标题，完整表述可进讲稿；仍放不下请报告容量不足。'
            if item.get('narrativeBinding'):
                item['titleGuide']=item['notes']='原生主组按 narrativeBinding.groups 表达，不把补充条件当并列主体，末决策不造新时段。上下文原框可承载共同职责，不能把多人多事项塞入小框。已声明标题宽度可用；在 qualificationBox 内按蓝图制作可编辑条件、边界或状态文字。'
            if item.get('nativeContentBinding'):
                item['titleGuide']=item['notes']='原位复用冻结内容框，按精确 frameBox 生成唯一有数据来源、可编辑的原生表。按 frozen gridRows/gridColumns 和合计要求制作，保留原框身份和动画。按角色处理其余文字，不删原框、不加图表或额外装饰。'
            if item.get('nativeChartBinding'):
                item['titleGuide']=item['notes']='按 foregroundText 填写业务标题、清空模板样例，已声明的标题和指标宽度可用。用一个来源数据绑定的原生图表占位，保留原框、原图层和整对象动画；其余元素不遮盖。'
        if item.get('layoutPlanVersion') and item.get('sourceTextPolicy')=='declared-foreground' and profile.get('reflowTextGroups'):
            from .agent.layout_plan import verified_zones
            item['reflowZones']=verified_zones(pack,profile)
        if getattr(request,'workflowRef',None) in ('presentation@29','presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72') and item.get('sourceTextPolicy')=='declared-foreground':
            from .agent.foreground import title_frame,text_pairs
            if rule:=title_frame(pack,profile):item['titleFrame']=rule
            pairs=text_pairs(item)
            if len(pairs)>1:
                item['regionPairs']=pairs
                if request.workflowRef in ('presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72') and item.get('titleFrame'):
                    from .agent.foreground import row_policy
                    item['alignedRow']=row_policy(pairs,decision=request.workflowRef in ('presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'))
        if request.workflowRef in ('presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72') and item.get('narrativeBinding'):
            from .agent.native_art import inventory
            if art:=inventory(pack,item):
                item['nativeArtwork']=art
                if request.workflowRef in ('presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72') and art['sourceSlide']==6:
                    item['decisionTextFit']=1
    return [pack], selections



