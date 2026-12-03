"""Small, independently cached page plans from the saved content outline."""
from copy import deepcopy
from pathlib import Path
import re,json
from ..contracts import Brief
from ..providers.text import generate,ProviderFailure,ProviderConfig
from ..providers.tasks import task_schema,validate_output
from ..runtime import read_json,write_json
from ..workbench_ai import PLAN_PROMPT,normalize_plan_slots
from .service import prepare_plan
from ..agent.production import studio_enabled


def native_page(value,catalog,theme):
    """Materialize authored native geometry into an ordinary saved layout."""
    page=value['slides'][0]
    if page['layoutId']!='freeform':return None
    if 'freeform' not in catalog['layouts']:raise ValueError('当前布局目录不提供freeform重排，请使用已有版式或修改当前对象的位置和样式')
    from ..layouts import ELEMENT
    group=page['slots'].get('body',{})
    if group.get('type')!='native' or not group.get('elements'):raise ValueError('freeform需要slots.body.type=native及elements原生对象列表')
    layout=deepcopy(catalog['layouts']['freeform']);background=group.get('background','paper')
    if background not in ('paper','white','soft','dark'):raise ValueError('自由编排背景使用paper/white/soft/dark角色色')
    layout['background']=background;layout['elements']=[];ids=set()
    for raw in group['elements']:
        element=ELEMENT.validate_python(raw).model_dump(mode='json');id=element['id']
        if id in ids or id in ('headline','label','footer','page'):raise ValueError('自由编排对象ID须唯一，且不能使用标题/页脚ID')
        ids.add(id)
        if element['type']=='svg':raise ValueError('自由编排使用原生对象或已登记图片，不生成未转换SVG')
        b=element.get('boxPt')
        # Canvas bounds are validated by the shared object contract; layout is content-led.
        layout['elements'].append(element)
    if background=='dark':
        for name,style in [('headline','whiteTitle'),('label','whiteLabel'),('footer','whiteSmall'),('page','whiteSmall')]:layout['slots'][name]['defaults']['style']=style
    name='authored_'+page['slideId'];catalog['layouts'][name]=layout;page['layoutId']=name;page['slots']={}
    return dict(layoutId=name,layout=layout)


def terms(value):
    words=re.findall(r'[a-z0-9]{2,}|[\u4e00-\u9fff]+',value.lower());result=set()
    for word in words:
        if re.search('[\u4e00-\u9fff]',word):result.update(word[i:i+2] for i in range(len(word)-1))
        else:result.add(word)
    return result


def page_materials(spec,page,limit=14000):
    query=terms(page['title']+' '+page['objective']+' '+' '.join(page['bullets']));preferred=set(page.get('sourceIds',[]));ranked=[]
    for document in spec['documents']:
        if preferred and document['sourceId'] not in preferred:continue
        for index,block in enumerate(document['blocks']):
            text=block.get('text','')
            # Overlap keeps facts spanning a window boundary available together.
            for offset in range(0,len(text),1800):
                excerpt=text[offset:offset+2400]
                ranked.append((len(query&terms(excerpt)),-index,document['sourceId'],block,offset,excerpt))
    ranked.sort(key=lambda item:(item[0],item[1]),reverse=True);groups={};remaining=limit
    for rank,(_,_,source,block,offset,excerpt) in enumerate(ranked):
        if remaining<200 or rank>=40:break
        text=excerpt[:remaining]
        if not text:continue
        value=dict(blockId=block['blockId'],kind=block['kind'],text=text,characterOffset=offset,locator={k:v for k,v in block['locator'].items() if v is not None})
        size=len(json.dumps(value,ensure_ascii=False))
        if size>remaining:
            value['text']=text[:max(0,len(text)-(size-remaining))]
            if not value['text']:break
        groups.setdefault(source,[]).append(value);remaining-=len(json.dumps(value,ensure_ascii=False))
    names={s['sourceId']:Path(s['path']).name for s in spec.get('sources',[])}
    return [dict(sourceId=source,sourceName=names.get(source,source),blocks=blocks) for source,blocks in groups.items()]


def page_source_context(spec,page):
    """Same source names/locators as authoring, without repeating long excerpts."""
    return [dict(sourceId=d['sourceId'],sourceName=d['sourceName'],
        blocks=[{k:b[k] for k in ('blockId','locator','characterOffset')} for b in d['blocks']])
        for d in page_materials(spec,page,limit=4500)]


def compact_catalog(catalog):
    reserved={'headline','label','footer','page'}
    return {name:dict(role=layout['role'],background=layout['background'],**(dict(description=layout['description']) if layout.get('description') else {}),contentSlots=['body'] if name=='freeform' else [key for key in layout['slots'] if key not in reserved],
        slots={key:dict(types=slot['types'],capacity=slot.get('capacity',{})) for key,slot in layout['slots'].items()}) for name,layout in catalog['layouts'].items() if not name.startswith('authored_')}


def namespace_page(plan,slide_id,existing):
    mapping={c['claimId']:slide_id+'_'+c['claimId'] for c in plan['ledger']['claims'] if c['claimId'] not in existing}
    mapping.update({t['taskId']:slide_id+'_'+t['taskId'] for t in plan.get('assetTasks',[])})
    def walk(value,key=None):
        if isinstance(value,dict):return {k:walk(v,k) for k,v in value.items()}
        if isinstance(value,list):return [walk(v,key) for v in value]
        if isinstance(value,str):
            if key=='formula':
                for old,new in mapping.items():value=re.sub(r'(?<![A-Za-z0-9_.-])'+re.escape(old)+r'(?![A-Za-z0-9_.-])',new,value)
            return mapping.get(value,value)
        return value
    return walk(plan)


def compose_outline(ctx,directory):
    from ..agent.stage_methods import method_context
    directory.mkdir(parents=True,exist_ok=True);outline=ctx.metadata['outlineSnapshot']['outline'];catalog=read_json(ctx.catalog);brief=Brief.model_validate(ctx.brief).model_dump(mode='json');count=len(outline['pages'])
    methods_file=directory/'methods.json'
    if not methods_file.is_file():
        bundle=ctx.metadata.get('skillBundle')
        if bundle and bundle['workflow']['revision']>=9:
            refs={ref for stage in bundle['workflow']['stages'] if stage['stageId'] in ('design','draft') for ref in stage['skills']}
            methods=[dict(ref=f"{s['skillId']}@{s['revision']}",**s) for s in bundle['skills'] if f"{s['skillId']}@{s['revision']}" in refs]
            workflow_ref=f"{bundle['workflow']['workflowId']}@{bundle['workflow']['revision']}"
        else:
            methods=method_context('design','presentation@9')['skills']+method_context('draft','presentation@9')['skills'];workflow_ref='presentation@9'
        write_json(methods_file,dict(workflowRef=workflow_ref,skills=methods))
    methods=read_json(methods_file)['skills'];plans=[];existing={c['claimId'] for c in ctx.spec['ledger']['claims']};theme=ctx.spec['theme'];direction=None;catalog_path=ctx.catalog
    if studio_enabled(ctx.metadata):
        from .design import design_outline
        design=design_outline(ctx,directory,methods);theme=read_json(design['theme']);catalog_path=Path(design['catalog']);catalog=read_json(catalog_path);direction=read_json(design['direction'])
        if 'freeform' not in catalog['layouts']:
            from ..design_library import resources
            catalog['layouts']['freeform']=resources(direction['style'],direction['typography'])[1]['layouts']['freeform']
    visual=[s for s in methods if s['skillId'] in ('ppt-visual-system','ppt-page-layout')]
    design_info=dict(stageId='design',skills=[dict(ref=s['ref'],title=s['title']) for s in visual],status='completed')
    design_file=directory/'design-context.json'
    def design_context():
        write_json(design_file,dict(theme=theme,layouts=compact_catalog(catalog),titles=[p['title'] for p in outline['pages']],skills=visual,direction=direction))
        return dict(status='design_ready',path=str(design_file))
    ctx.step('visual-context','整理视觉锚点与可用布局',design_context,lambda r:[design_file,methods_file])
    ctx.bench.store.update(ctx.root,ctx.job['id'],'stage.design',stage='视觉锚点与布局约束已保存',progress=design_info)
    base_spec=deepcopy(ctx.spec);base_spec['ledger']['claims']=[c for c in base_spec['ledger']['claims'] if c['status']=='verified']
    config=ProviderConfig.model_validate(ctx.metadata['model']).model_copy(update={'maxOutputTokens':min(ctx.metadata['model'].get('maxOutputTokens',16000),7000)})
    def assembled(values):
        claims={c['claimId']:c for c in ctx.spec['ledger']['claims']}
        for value in values:
            for claim in value['ledger']['claims']:claims.setdefault(claim['claimId'],claim)
        ledger={**ctx.spec['ledger'],'claims':list(claims.values())}
        return dict(schemaVersion=1,catalogRef=f"{catalog['catalogId']}@{catalog['revision']}",brief=brief,narrative=outline['narrative'],ledger=ledger,
            slides=[v['slides'][0] for v in values],assetTasks=[task for v in values for task in v.get('assetTasks',[])])
    for index,page in enumerate(outline['pages'],1):
        name=f'page-{index:03d}';folder=directory/name
        chosen=[s for s in methods if s['skillId']!='ppt-data-express' or ctx.spec['datasets'] or any(word in page['title']+' '.join(page['bullets']) for word in ('数据','图表','趋势','对比','统计','%'))]
        info=dict(stageId='draft',pageIndex=index,pageCount=count,slideId=page['slideId'],title=page['title'],skills=[dict(ref=s['ref'],title=s['title']) for s in chosen])
        cached=ctx.bench.store.step(ctx.root,ctx.job['id'],ctx.name+':'+name)
        ctx.bench.store.update(ctx.root,ctx.job['id'],'stage.page',stage=f"{'复用已保存' if cached else '制作'}第 {index}/{count} 页：{page['title']}",progress={**info,'status':'reused' if cached else 'running'})
        def make_page():
            context=dict(brief=brief,instruction=ctx.request.goal,pageIndex=index,pageCount=count,currentPage=page,
                deckTitles=[p['title'] for p in outline['pages']],documents=page_materials(ctx.spec,page),datasets=ctx.spec['datasets'],assets=[dict(assetId=a['assetId'],kind=a['kind'],sourceId=a.get('sourceId'),locator={k:v for k,v in (a.get('locator') or {}).items() if v is not None}) for a in ctx.spec['assetManifest']['assets']],ledger=base_spec['ledger'],
                catalogRef=f"{catalog['catalogId']}@{catalog['revision']}",layouts=compact_catalog(catalog),stageMethods=chosen)
            if direction:
                context['artDirection']=dict(style=direction['style'],typography=direction['typography'],rationale=direction['rationale'],page=direction['pages'][index-1],previousLayouts=[p['slides'][0]['layoutId'] for p in plans[-3:]])
                context['nativeBodyContract']=dict(canvas=dict(widthPt=960,heightPt=540,bodyY=[0,540]),theme=theme,text='id,type=text,text,style,boxPt={x,y,w,h}',shape='id,type=shape,shape=rect/roundRect/ellipse/chevron/rightArrow/downArrow/hexagon/parallelogram/triangle,fill,optional line/text/style,boxPt',connector='id,type=connector,sourceElementId,targetElementId,color,widthPt',image='id,type=image,assetRef=existing ID,fit=contain/cover,boxPt',chart='id,type=chart,dataRef=existing ID,chartType=bar/line,boxPt',table='id,type=table,rows,fontSize,boxPt')
            context_file=folder/'page-context.json'
            if context_file.is_file():context=read_json(context_file)
            elif (folder/'request.json').is_file():
                saved=read_json(folder/'request.json')['payload'];prompt=saved['messages'][1]['content'] if 'messages' in saved else saved['input']
                context=json.loads(prompt)['context'];write_json(context_file,context)
            else:write_json(context_file,context)
            system=PLAN_PROMPT+'\nReturn a PlanningInput JSON for ONLY context.currentPage, exactly one slide. Use its stable slideId and exact title. Preserve its bullets and notes, using compact wording only for layout. Use context.layouts contentSlots exactly. A native flow-content layout needs no external SVG. New source facts must be unverified with an explicit qualifier and exact supplied locators; never invent verified claims. Existing verified claims in context.ledger stay unchanged. Asset tasks supply their slots: never also fill those slots. Do not generate an entire deck or import other pages. Target duration is the overall brief duration divided by pageCount.'
            if context.get('nativeBodyContract'):system+='\nUse artDirection as a design reference, not a forced content container. If a preset cannot represent the real relationship (branches, asymmetric argument, layered system), choose layoutId=freeform and slots={body:{type:"native",background:"paper" or "dark",elements:[...]}}. Native object fields and actual typography/color roles are in nativeBodyContract. Compose meaningful editable objects within the actual canvas, respecting the chosen title and content regions. Leave label/footer empty; retain provenance in speaker notes. Do not invent relationships to fit a preset. All shapes stay native; no scripts or fabricated asset paths.'
            error=None;new_calls=0
            repair=0
            while True:
                target=folder if repair==0 else folder/f'repair-{repair:02d}'
                current_context=context if repair==0 else {**context,'validationError':error,'previousCandidate':raw}
                cached_output=(target/'output.json').is_file()
                raw=generate(config,system,current_context,task_schema('plan'),target,api_key=ctx.key_for(target),resume=True)
                if not cached_output:new_calls+=1
                try:
                    if len(raw.get('slides',[]))!=1:raise ValueError('当前请求只能制作一页')
                    value=deepcopy(raw);value['brief']=brief
                    total_ms=round(brief['durationMinutes']*60000);duration=(total_ms//count if index<count else total_ms-(total_ms//count)*(count-1))/1000
                    old_id=value['slides'][0]['slideId'];value['slides'][0].update(slideId=page['slideId'],headline=page['title'],objective=page['objective'],durationSeconds=duration)
                    if page.get('notes'):value['slides'][0]['speakerNotes']=page['notes']
                    for task in value.get('assetTasks',[]):
                        if task.get('slideId')==old_id:task['slideId']=page['slideId']
                    authored=native_page(value,catalog,theme)
                    value=normalize_plan_slots(validate_output('plan',value,base_spec,{'ledger':base_spec['ledger']}))
                    prepared=prepare_plan(base_spec,value,theme,catalog,allow_drafts=True)
                    if prepared['gaps']:raise ValueError(str(prepared['gaps'])[:1800])
                    value=namespace_page(value,page['slideId'],existing)
                    write_json(folder/'planning-page.json',value);return dict(status='page_ready',pageIndex=index,slideId=page['slideId'],title=page['title'],plan=value,path=str(folder/'planning-page.json'),**(dict(authoredLayout=authored) if authored else {}))
                except ValueError as exc:
                    error=str(exc);write_json(target/'validation.json',dict(error=error))
                    if new_calls>=2:raise ValueError(f'第{index}页尚需修正：{error}；其他已完成页已缓存，可继续本页') from exc
                    repair+=1
        result=ctx.step(name,f'制作第 {index}/{count} 页',make_page,lambda r:[Path(r['path']),methods_file])
        if result.get('authoredLayout'):catalog['layouts'][result['authoredLayout']['layoutId']]=result['authoredLayout']['layout']
        plans.append(result['plan']);write_json(directory/'partial-plan.json',assembled(plans))
        ctx.bench.store.update(ctx.root,ctx.job['id'],'stage.page.completed',stage=f'已保存 {index}/{count} 页',progress={**info,'status':'completed','cachedPages':index})
    combined=assembled(plans);write_json(directory/'planning-input.json',combined);write_json(directory/'theme.json',theme)
    write_json(directory/'output.json',dict(status='pages_completed',pages=count))
    if direction:catalog_path=directory/'production-layouts.json';write_json(catalog_path,catalog)
    return dict(plan=str(directory/'planning-input.json'),theme=str(directory/'theme.json'),**(dict(catalog=str(catalog_path)) if direction else {}))
