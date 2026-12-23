"""Match saved outline pages to local native layouts, then freeze the chosen family."""
from collections import Counter
import re

from PIL import Image
from pydantic import Field

from .contracts import Model, contained, load_project
from .planning.draft_models import DraftContent
from .runtime import read_json
from .template_library import manifests, public_folder, snapshot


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
                elif manual:
                    candidate.update(score=1,reason='按现有原生文字框提炼短文。')
                else:
                    continue
            elif manual:
                candidate['reason'] = '手选原页，制作前核对文字容量和原有图片。'
            else:
                continue
        entries.append(candidate)
    return sorted(entries, key=lambda v: (-v['score'], v['sourceSlide']))


def match_outline(root, outline, template_id='auto', route='auto', *, forced_family=None):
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
    packs = manifests()
    # Select ONE catalog reference from the AI outline. Previewing or editing never downloads it.
    # Keep specialist local bindings for data charts, process diagrams and user photos.
    if selected_family == 'auto' and all(role in ('cover', 'parallel', None) for role,_,_ in needs):
        from .quark_runtime import QUEUE, choose_candidate
        candidate = choose_candidate(outline) if QUEUE.is_file() else None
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
        scores = [rows[0]['score'] if rows else 0 for rows in options]
        coverage = sum(score>0 for score in scores)
        if coverage or manual:
            families.append((coverage, sum(scores), pack, options))
    if not families:
        return fallback
    _, _, pack, choices = max(families, key=lambda x:(x[0],x[1],bool(x[2].get('provenance',{}).get('runtime'))))
    results = []
    used = Counter()
    for page, options in zip(pages,choices):
        candidates = [row for row in options if row['score']]
        best = max(candidates,key=lambda row:row['score']-min(used[row['sourceSlide']],2)*8,default=None)
        if not best and manual and options and not options[0].get('pictureShapeId'):
            # Keep legacy manual packs available without pretending to know the right layout.
            best = options[0] if len(options)==1 else None
        selected = best['sourceSlide'] if best else None
        if best:
            used[selected]+=1
        for row in options:
            row.pop('score')
        results.append(dict(slideId=page['slideId'],selected=selected, options=options,
                            reason=best['reason'] if best else '该页缺少匹配版式，使用同主题自由构图。'))
    return dict(familyId=pack['id'],familyTitle=pack['title'],pages=results,
                summary=f'{sum(used.values())} / {len(pages)} 页匹配原版，可逐页更换。')


def freeze_layouts(root, outline, request):
    template_id = request.templateId
    plan = match_outline(root,outline,template_id,request.route,forced_family=request.layoutFamily)
    # Recommendation is read-only. Only a creation request may fetch one selected deck.
    if plan.get('pendingQuarkCode'):
        from .quark_runtime import create_runtime_pack
        runtime = create_runtime_pack(plan['pendingQuarkCode'])
        plan = match_outline(root,outline,runtime['templateId'],request.route)
        if not plan['familyId']:
            raise ValueError('所选夸克模板没有可用原页，请改选模板')
    family = plan['familyId']
    overrides = request.layoutOverrides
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
            selection.update({k:v for k,v in option.items() if k not in ('preview','title')})
        elif sid in overrides:
            selection['reason']='用户选择独立 SVG。'
        selections[sid]=selection
    if not family or all(s['sourceSlide'] is None for s in selections.values()):
        return [], selections
    selected_numbers = {s['sourceSlide'] for s in selections.values() if s['sourceSlide'] is not None}
    pack = snapshot(family, selected_numbers=selected_numbers)[0]
    profiles = {p['sourceSlide']:p for p in pack['adaptation']['pages']}
    for item in selections.values():
        if item['sourceSlide'] is None:
            continue
        profile=profiles[item['sourceSlide']]
        item.update(textRoles=profile.get('textRoles',{}),titleGuide=profile.get('titleGuide',''))
    return [pack], selections



