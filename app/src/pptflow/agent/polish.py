"""Render → targeted visual edits → render again, with durable per-page receipts."""
import base64,re,json
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from pydantic import Field
from ..contracts import Model,RevisionOperation,load_project,contained
from ..providers.text import generate,ProviderFailure,ProviderConfig
from ..runtime import read_json,write_json,sha256,APP,run
from ..revision import prepare_revision,revise_project
from ..planning.pages import compact_catalog
from .office import render_office
from .mutation import EnvironmentBusy
from ..planning.footnotes import compact_footer


def rendered_pages(ctx):
    def render():
        try:
            result=render_office(ctx,None);folder=ctx.root/'builds'/result['buildId'];report=contained(folder,result['officeReport'])
            return {**result,'renderer':'Microsoft PowerPoint','images':str(report.parent)}
        except (EnvironmentBusy,ValueError) as exc:
            if not isinstance(exc,EnvironmentBusy) and not str(exc).startswith('Office rendering failed'):raise
            from ..compiler import find_build
            folder=find_build(ctx.root);destination=folder/'browser-review';config=ctx.metadata['config']
            task=destination/'render.json';write_json(task,dict(input=str(folder/'preview/index.html'),output=str(destination),edge=config.get('edge'),nodeModules=config.get('nodeModules')))
            run([config['node'],APP/'node/preview/render.cjs',task])
            return dict(buildId=folder.name,projectToken=sha256(ctx.root/'project.json'),renderer='Browser preview',images=str(destination),quality=dict(issues=[]),renderLimitation=str(exc))
    return ctx.step('page-images','保存用于精修的实际页图',render,lambda r:list(Path(r['images']).glob('slide-*.png')))


def visual_round(exported,pages,number):
    value=dict(round=number,buildId=exported['buildId'],renderer=exported['renderer'],images=[])
    if exported['renderer']!='Microsoft PowerPoint' or not exported.get('officeReport'):return value
    render_id=Path(exported['officeReport']).parent.name
    for index,page in enumerate(pages,1):
        name=f'slide-{index:03d}.png';file=Path(exported['images'])/name
        if file.is_file():value['images'].append(dict(slideId=page['slideId'],title=page.get('title') or page.get('headline',''),sha256=sha256(file),url=f"/artifacts/{exported['buildId']}/{name}?render={render_id}"))
    return value


class VisualFinding(Model):
    elementId:str|None=None
    severity:str=Field(pattern='^(error|warning|suggestion)$')
    problem:str=Field(min_length=1,max_length=650)
    fix:str=Field(min_length=1,max_length=650)


class PagePolish(Model):
    summary:str=Field(min_length=1,max_length=900)
    issues:list[VisualFinding]=Field(default_factory=list,max_length=12)
    operations:list[RevisionOperation]=Field(default_factory=list,max_length=24)


def visual_generate(ctx,system,context,directory,image):
    from .production import DESIGN_POLICY
    system+='\n'+DESIGN_POLICY
    schema=PagePolish.model_json_schema();request_file=directory/'request.json'
    if request_file.is_file():
        saved=read_json(request_file)['payload']
        if 'messages' in saved:
            system=saved['messages'][0]['content'];prompt=saved['messages'][1]['content'][0]['text']
        else:system=saved['instructions'];prompt=saved['input'][0]['content'][0]['text']
        frozen=json.loads(prompt);context=frozen['context'];schema=frozen['outputSchema']
    config=ProviderConfig.model_validate(ctx.metadata['model']).model_copy(update={'maxOutputTokens':5000})
    return generate(config,system,context,schema,directory,api_key=ctx.key_for(directory),resume=True,images=['data:image/png;base64,'+base64.b64encode(image.read_bytes()).decode()])


POLISH_SYSTEM='''Return a PagePolish JSON object matching outputSchema. Inspect the ATTACHED REAL rendered slide, the page objects and cross-page rhythm. You are the presentation editor, not its fact author.
First diagnose information hierarchy, contrast, font scale, meaningful visual structure, whitespace, alignment, image relevance, clipping and overlap. A beautiful sparse page may need no edits. A block of prose with weak hierarchy, identical repeated compositions or decorative circles without a purpose is not automatically good because it compiles.
Return specific issues tied to visible evidence and exact object IDs, then the SMALLEST meaningful set of operations that fixes them. An issue describes what the viewer sees and its reader impact; fix names the intended outcome. No invented numerical beauty scores.
Allowed operations: setBox, setStyle, setOrder, addElement, removeElement, replaceSlide. setText may clear label/footer audit annotations, or use their compact wording. Keep substantive qualifications in body and evidence in speaker notes. Existing title, exact facts, units, limitations, sources, datasets, speaker notes and non-target pages stay unchanged. Do not use updateData or invent illustrations, numbers, percentages, sources or logos.
setStyle may set fontSize/fontFamily/color/bold/align for existing text; use registered theme color roles and readable sizes. setBox uses x/y/w/h POINTS within the canvas. addElement uses an unused ID and a native text/shape or supplied image, not a new dataset. Keep text editable. removeElement is only for unnecessary unlabelled decoration; keep source notes and meaningful body text; visible audit label/footer elements may be cleared.
For a serious composition defect, replaceSlide uses elementId=headline and value={layoutId,slots}, choosing a supplied layout with EVERY contentSlot and no headline/label/footer/page slots. For freeform, slots={body:{type:"native",background:"paper" or "dark",elements:[native elements]}}; editable text/shape/image/table/chart use boxPt={x,y,w,h} within the actual canvas, text uses text/style, shape uses shape/fill/optional line/text/style. Match the supplied page's native field forms. Use theme role styles. Connectors use sourceElementId/targetElementId/color/widthPt without anchors. Do not combine replacement with edits to IDs it removes. Fill it from existing content without losing numerical facts or limitations. Other operations must use existing exact element IDs. No screenshot flattening. Shapes, text and data remain native.
Respect context.userInstruction: a specifically requested stronger emphasis, cleaner footer or different reading hierarchy is a design goal, even when no object is clipped. Use originalOutlinePage when supplied to check that visual arrows, formula symbols and emphasis preserve the authored relationship; do not depict joint considerations as a new mathematical formula or parallel conditions as serial causation. Key numbers need a clear visual role, not the same weight as source annotations. If the goal is already satisfied, return operations=[] and issues=[] with a concrete reason. On a verification-only pass return no operations and list only remaining actual issues. Follow context.methods, preserve the chosen palette and type roles. A suggestion is not a failure; avoid reworking pages for personal taste alone.'''


def checked_patch(spec,page,review,catalog):
    from ..planning.pages import native_page
    catalog=deepcopy(catalog);operations=deepcopy(review['operations']);known={e['id']:e for e in page['elements']}
    for op in operations:
        if op['slideId']!=page['slideId'] or op['op'] not in ('setBox','setStyle','setOrder','addElement','removeElement','replaceSlide','setText'):raise ValueError('精修只允许当前页的呈现修改')
        if op['op']=='setText' and (op['elementId'] not in ('footer','label') or op['value'] not in ('',compact_footer(known.get(op['elementId'],{}).get('text') or ''))):raise ValueError('精修文字仅用于清理审核标签；正文事实改稿使用定向修改')
        if op['op']=='removeElement':
            item=known.get(op['elementId'],{})
            if op['elementId'] not in ('footer','label') and (item.get('type')!='shape' or item.get('text')):raise ValueError('精修不能删除正文事实；审核标签可以清理')
        if op['op']=='addElement' and (not isinstance(op['value'],dict) or op['value'].get('type') not in ('text','shape','image')):raise ValueError('仅新增原生文字、图形或已登记图片')
        if op['op']=='replaceSlide' and isinstance(op['value'],dict) and op['value'].get('layoutId')=='freeform':
            value=dict(slides=[dict(slideId=page['slideId'],**op['value'])]);native_page(value,catalog,spec['theme']);op['value']={k:value['slides'][0][k] for k in ('layoutId','slots')}
    patch=dict(baseRevision=spec['deck']['revision'],operations=operations)
    candidate,_=prepare_revision(spec,patch,catalog)
    edited=next(p for p in candidate['deck']['slides'] if p['slideId']==page['slideId'])
    if edited['headline']!=page['headline'] or edited['notes']!=page['notes'] or candidate['datasets']!=spec['datasets']:raise ValueError('精修不能改变标题、讲稿或数据')
    if any(op['op']=='replaceSlide' for op in operations):
        def numbers(value):return set(re.findall(r'(?<![A-Za-z])\d+(?:\.\d+)?%?',value))
        def content(p):return '\n'.join(str(e.get('text') or '') for e in p['elements'] if e['id'] not in ('page','label','footer') and not e['id'].startswith('index'))
        if not numbers(content(page))<=numbers(content(edited)):raise ValueError('重排遗漏了现有页面的数字，请保留数字和原口径')
    return patch,catalog


def polish_deck(ctx):
    token=sha256(ctx.root/'project.json')
    scope=sorted(ctx.request.reviewSlides) if ctx.request.reviewSlides else None
    for file in (ctx.root/'ai-runs'/ctx.job['id']).rglob('quality/result.json'):
        saved=read_json(file)
        if saved['projectToken']==token and saved.get('reviewSlides')==scope:return saved
    folder=ctx.folder/'quality';folder.mkdir(parents=True,exist_ok=True)
    methods=[dict(ref=f"{s['skillId']}@{s['revision']}",**s) for s in (ctx.metadata.get('skillBundle') or {}).get('skills',[]) if s['skillId'] in ('ppt-polish','ppt-visual-review','ppt-quality-draft','ppt-deck-editor')]
    refs=[dict(ref=m['ref'],title=m['title']) for m in methods];reviews={};changes=[];pending=None
    def progress(stage,message,**values):ctx.bench.store.update(ctx.root,ctx.job['id'],'stage.'+stage,stage=message,progress=dict(stageId=stage,skills=refs,**values))
    # Two repair opportunities, then report the final image without further edits.
    visual_rounds=[]
    for round_number in range(1,4):
        round_folder=folder/f'round-{round_number:02d}';spec=load_project(ctx.root).model_dump(mode='json')
        catalog_path,_=ctx.bench.catalog(load_project(ctx.root));catalog=read_json(catalog_path) if catalog_path else ctx.metadata['layouts']
        run_ctx=replace(ctx,name=ctx.name+f':polish-{round_number:02d}',folder=round_folder,spec=spec,catalog=catalog_path,metadata={**ctx.metadata,'layouts':catalog,'_polishing':True})
        progress('polish' if round_number==1 else 'review','渲染初稿，准备逐页精修' if round_number==1 else '重新渲染并核对返修页面',status='running',round=round_number)
        exported=rendered_pages(run_ctx);build_folder=ctx.root/'builds'/exported['buildId']
        baseline=read_json(build_folder/'project.json');pages=baseline['deck']['slides'];target_ids=pending if pending is not None else set(scope or [p['slideId'] for p in pages]);changed=set();scope_index=0
        visual_rounds.append(visual_round(exported,pages,round_number))
        for index,page in enumerate(pages,1):
            if page['slideId'] not in target_ids:continue
            scope_index+=1
            image=Path(exported['images'])/f'slide-{index:03d}.png';page_folder=round_folder/page['slideId']
            progress('polish' if round_number==1 else 'review',f"{'精修诊断' if round_number==1 else '复查'}第 {index} 页（本次 {scope_index}/{len(target_ids)}）",status='running',pageIndex=index,pageCount=len(pages),scopeIndex=scope_index,scopeCount=len(target_ids),round=round_number,reviewedPages=len(reviews),repairedPages=len({c['slideId'] for c in changes}))
            def analyze():
                context=dict(page=page,theme=baseline['theme'],canvas=baseline['deck']['canvas'],layouts=compact_catalog(catalog),methods=methods,
                    userInstruction=ctx.request.goal,originalOutlinePage=(ctx.metadata.get('reviewOutline') or {}).get(page['slideId']) or (next((p for p in ctx.metadata.get('outlineSnapshot',{}).get('outline',{}).get('pages',[]) if p['slideId']==page['slideId']),None)),compactFooter=compact_footer(next((e.get('text','') for e in page['elements'] if e['id']=='footer'),'') or ''),
                    deckRhythm=[dict(slideId=p['slideId'],title=p['headline'],layoutId=p.get('layoutId'),background=p['background']) for p in pages],
                    renderer=exported['renderer'],imageSha256=sha256(image),round=round_number,verificationOnly=round_number==3,
                    previousReview=reviews.get(page['slideId']),officeIssues=[v for v in exported['quality']['issues'] if v.get('slideId')==page['slideId']])
                value=PagePolish.model_validate(visual_generate(ctx,POLISH_SYSTEM,context,page_folder/'model',image)).model_dump(mode='json')
                write_json(page_folder/'review.json',value)
                return dict(status='page_reviewed',slideId=page['slideId'],round=round_number,imageSha256=sha256(image),review=value,path=str(page_folder/'review.json'))
            record=run_ctx.step('review-'+page['slideId'],f'看图检查第 {index} 页',analyze,lambda r:[Path(r['path']),image]);review=record['review'];reviews[page['slideId']]={**review,'imageSha256':record['imageSha256'],'round':round_number}
            if round_number==3 or not review['operations']:continue
            def apply():
                current=load_project(ctx.root).model_dump(mode='json');current_page=next(p for p in current['deck']['slides'] if p['slideId']==page['slideId'])
                try:patch,patch_catalog=checked_patch(current,current_page,review,catalog)
                except ValueError as exc:
                    write_json(page_folder/'patch-rejected.json',dict(reason=str(exc),operations=review['operations']))
                    correction=page_folder/'correction'
                    context=dict(page=current_page,theme=current['theme'],canvas=current['deck']['canvas'],layouts=compact_catalog(catalog),methods=methods,rejectedReview=review,validationError=str(exc))
                    fixed=PagePolish.model_validate(visual_generate(ctx,POLISH_SYSTEM+'\nRepair the rejected operations using validationError. Do not repeat the invalid operation. Preserve the original visible facts. Return no operations if no valid beneficial change is possible.',context,correction,image)).model_dump(mode='json')
                    write_json(page_folder/'corrected-review.json',fixed)
                    if not fixed['operations']:return dict(status='repair_not_needed',slideId=page['slideId'],correctedReview=fixed)
                    try:patch,patch_catalog=checked_patch(current,current_page,fixed,catalog)
                    except ValueError as error:return dict(status='repair_skipped',slideId=page['slideId'],reason=str(error))
                patch_file=page_folder/'patch.json';write_json(patch_file,patch)
                patch_catalog_file=page_folder/'repair-layouts.json';write_json(patch_catalog_file,patch_catalog)
                result=revise_project(ctx.root,patch_file,patch_catalog_file)
                return {**result,'slideId':page['slideId'],'round':round_number,'operations':len(patch['operations'])}
            progress('repair',f'针对性修改第 {index}/{len(pages)} 页',status='running',pageIndex=index,pageCount=len(pages),round=round_number,reviewedPages=len(reviews),repairedPages=len({c['slideId'] for c in changes}))
            applied=run_ctx.step('repair-'+page['slideId'],f'保存第 {index} 页精修',apply,mutates=True)
            if applied.get('correctedReview'):reviews[page['slideId']]={**applied['correctedReview'],'round':round_number,'imageSha256':record['imageSha256']}
            if applied['status']=='revised':changes.append(applied);changed.add(page['slideId'])
            elif applied['status']=='repair_skipped':reviews[page['slideId']]['issues'].append(dict(elementId=None,severity='warning',problem=applied['reason'],fix='保留当前页；需要重新制定局部修改'))
        if round_number==1:progress('polish','初稿逐页诊断已完成',status='completed',reviewedPages=len(reviews),repairedPages=len({c['slideId'] for c in changes}))
        if changed:progress('repair',f'第 {round_number} 轮修改已保存，准备重新看图',status='completed',reviewedPages=len(reviews),repairedPages=len({c['slideId'] for c in changes}),round=round_number)
        if not changed:break
        pending=changed
    final_token=sha256(ctx.root/'project.json');remaining=[dict(slideId=id,**issue) for id,r in reviews.items() for issue in r['issues'] if issue['severity']!='suggestion']
    report=dict(status='needs_attention' if remaining else 'polished',projectToken=final_token,buildId=exported['buildId'],renderer=exported['renderer'],renderLimitation=exported.get('renderLimitation'),methods=refs,reviewSlides=scope,deckPages=len(pages),
        reviewedPages=len(reviews),repairedPages=len({c['slideId'] for c in changes}),repairPasses=max((c['round'] for c in changes),default=0),changes=changes,reviews=reviews,remainingIssues=remaining,modelOpinions=True)
    report['visualRounds']=visual_rounds
    write_json(folder/'polish-report.json',report)
    result=dict(status='generated',buildId=exported['buildId'],projectToken=final_token,reviewSlides=scope,**(dict(officeReport=exported['officeReport']) if exported.get('officeReport') else {}),polishReport=str((folder/'polish-report.json').relative_to(ctx.root)),polishStatus=report['status'],remainingIssues=len(remaining),reviewedPages=len(reviews),repairedPages=report['repairedPages'])
    write_json(folder/'result.json',result)
    progress('review',f"精修结束：检查 {len(reviews)} 页，调整 {report['repairedPages']} 页"+(f'，仍有 {len(remaining)} 项待改善' if remaining else ''),status='completed',reviewedPages=len(reviews),repairedPages=report['repairedPages'],remainingIssues=len(remaining))
    return result
