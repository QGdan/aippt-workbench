"""Full upstream authoring resources and native export, with workbench checkpoints."""
from pathlib import Path
from typing import Literal
from dataclasses import replace
import base64,json,re,shutil,tempfile
from hashlib import sha256 as digest
import subprocess
from lxml import etree as E
from PIL import Image,ImageDraw
from pydantic import Field
from ..contracts import Model,load_project,contained
from ..runtime import APP,read_json,write_json,write_bytes,sha256,run
from ..providers.text import generate,ProviderConfig
from ..planning.pages import page_materials,page_source_context
from .polish import rendered_pages,visual_round
from .native_workspace import NativeObject,object_catalog,template_contract,apply_template,materialize_objects,export_bindings
from ..template_library import prototype,summary as pack_summary,install_theme

VENDOR=APP/'vendor/ppt-master'


def resource_catalog():
    systems=read_json(VENDOR/'templates/layouts/layouts_index.json')
    return dict(engine='PPT-master',commit=read_json(VENDOR/'vendor-lock.json')['commit'],
        visualStyles=[p.stem for p in (VENDOR/'references/visual-styles').glob('*.md') if not p.name.startswith('_')],
        layoutSystems=[dict(name=name,**value) for name,value in systems.items()],
        shapePresets=187,templateDownload='/design-library/presentation-core.pptx')


class PageBlueprint(Model):
    readerQuestion:str=Field(min_length=1,max_length=400)
    takeaway:str=Field(min_length=1,max_length=600)
    dominantVisual:str=Field(min_length=1,max_length=800)
    mustKeepFacts:list[str]=Field(default_factory=list,max_length=12)
    evidencePlacement:str=Field(min_length=1,max_length=500,description="Internal speaker-note/audit location; no mandatory visible source labels.")
    assetNeeds:list[str]=Field(default_factory=list,max_length=8)
    adjacentContrast:str=Field(min_length=1,max_length=400)
    pageMode:Literal['template','svg-native']|None=None
    layoutRef:int|None=Field(default=None,ge=1)
    backgroundRef:int|None=Field(default=None,ge=1,exclude_if=lambda value:value is None)
    bindings:dict=Field(default_factory=dict)
    editableRoles:list[str]=Field(default_factory=list)


class DirectionPage(Model):
    slideId:str
    visualBlueprint:str=Field(min_length=1,max_length=2400)
    relationship:str
    template:str=''
    imagePrompt:str=''
    blueprint:PageBlueprint|None=None


class StudioDirection(Model):
    rationale:str
    visualStyle:str
    palette:dict[str,str]
    typography:dict[str,str]
    motif:str
    pages:list[DirectionPage]
    templatePack:str=''


class AuthoredPage(Model):
    designExplanation:str
    svg:str=Field(min_length=100,max_length=160000)
    nativeObjects:list[NativeObject]=Field(default_factory=list,max_length=20)


class Issue(Model):
    elementId:str|None=None
    severity:str=Field(pattern='^(error|warning|suggestion)$')
    problem:str
    fix:str
    category:Literal['page','fact','delivery']='page'


class SourceQuery(Model):
    sourceId:str=Field(min_length=1,max_length=80)
    blockId:str|None=None
    query:str=Field(min_length=1,max_length=400)


class PageVerdict(Model):
    slideId:str
    summary:str
    redesign:bool
    instruction:str
    issues:list[Issue]=Field(default_factory=list)
    sourceQueries:list[SourceQuery]=Field(default_factory=list,max_length=4)


class DeckVerdict(Model):
    overall:str
    pages:list[PageVerdict]


def repair_targets(verdict,round_number,*,delivery_evidence=False,verified_facts=()):
    if round_number>=3:return []
    targets=[]
    for page in verdict['pages']:
        issues=[i for i in page['issues'] if not delivery_evidence or
            (i.get('category','page')!='delivery' and (i.get('category')!='fact' or page['slideId'] in verified_facts))]
        if delivery_evidence and page['issues'] and not issues:continue
        fixes=[issue['fix'] for issue in issues if issue['severity'] in ('error','warning') and issue['fix']]
        instruction=(page['instruction'] or '\n'.join(fixes)) if not delivery_evidence or page['redesign'] else '\n'.join(fixes)
        if instruction and (page['redesign'] or fixes):targets.append({**page,'instruction':instruction,'issues':issues})
    return targets


def reference(name):
    return (VENDOR/'references'/name).read_text(encoding='utf-8')


def invoke(ctx,system,context,schema,folder,images=None):
    from .production import DESIGN_POLICY
    system+='\n'+DESIGN_POLICY
    # Frozen prompts and saved provider responses remain authoritative on resume.
    file=folder/'request.json'
    if file.is_file():
        from ..providers.prompts import request_parts
        saved=read_json(file)
        system,context,schema=request_parts(saved['payload'],saved.get('protocol','chat-completions' if 'messages' in saved['payload'] else 'responses'))
    config=ProviderConfig.model_validate(ctx.metadata['model']).model_copy(update={'maxOutputTokens':14000})
    if ctx.metadata.get('studioContextVersion',1)>=2:
        write_json(folder/'context-metrics.json',dict(version=2,
            characters={key:len(json.dumps(value,ensure_ascii=False)) for key,value in context.items()},
            attachedImages=len(images or [])))
    return generate(config,system,context,schema,folder,api_key=ctx.key_for(folder),resume=True,images=images,
        prompt_layout='segmented' if ctx.metadata.get('promptLayoutVersion')==1 else 'legacy')


def validate_svg(text):
    root=E.fromstring(text.encode('utf-8'),E.XMLParser(resolve_entities=False,no_network=True))
    if E.QName(root).localname!='svg' or root.get('viewBox')!='0 0 1280 720':raise ValueError('页面应为1280×720 SVG画布')
    if root.xpath('//*[local-name()="script" or local-name()="foreignObject"]'):raise ValueError('页面使用原生SVG，不含脚本或HTML')
    for element in root.iter():
        for key,value in element.attrib.items():
            if E.QName(key).localname=='href' and not value.startswith(('data:image/','#')):raise ValueError('图片应使用宿主提供的data URI，图标使用data-icon')
    return root


def preserve_page_number_format(pptx,project):
    """The upstream auto-field conversion drops explicitly authored leading zeros."""
    from io import BytesIO
    from copy import deepcopy
    from zipfile import ZipFile,ZIP_DEFLATED
    wanted={}
    for file in (Path(project)/'svg_output').glob('*.svg'):
        if not file.stem.isdigit() or not 0<int(file.stem)<10:continue
        root=E.fromstring(file.read_bytes());number=int(file.stem)
        for node in root.iter('{http://www.w3.org/2000/svg}text'):
            ids=[re.sub('[^a-z]','',(n.get('id') or '').lower()) for n in [node,*node.iterancestors()]]
            if any(id.startswith(('pagenumber','pagenum','slidenumber','slidenum')) or id=='page' for id in ids) and ''.join(node.itertext()).strip()==f'{number:02d}':wanted[f'ppt/slides/slide{number}.xml']=f'{number:02d}'
    if not wanted:return
    output=BytesIO();ns='http://schemas.openxmlformats.org/drawingml/2006/main'
    with ZipFile(pptx) as source,ZipFile(output,'w',ZIP_DEFLATED) as target:
        for item in source.infolist():
            data=source.read(item.filename)
            if item.filename in wanted:
                root=E.fromstring(data);changed=False
                for field in list(root.iter('{'+ns+'}fld')):
                    if field.get('type')!='slidenum':continue
                    run=E.Element('{'+ns+'}r')
                    for child in field:run.append(deepcopy(child))
                    text=run.find('{'+ns+'}t')
                    if text is not None:text.text=wanted[item.filename]
                    field.getparent().replace(field,run);changed=True
                if changed:data=E.tostring(root,encoding='utf-8',xml_declaration=True)
            target.writestr(item,data)
    write_bytes(pptx,output.getvalue())


def classify_svg_gate(report):
    """A module's bounding box is not a visible object-collision detector."""
    from copy import deepcopy
    result=deepcopy(report)
    def advisory(message):return 'ordinary direct-root module zones disjoint' in message
    blocking=result.get('categories',{}).get('blocking',{})
    moved=[i for i in blocking.get('issues',[]) if advisory(i['message'])]
    if not moved:return result
    blocking['issues']=[i for i in blocking['issues'] if not advisory(i['message'])];blocking['count']=len(blocking['issues'])
    suggestions=result['categories'].setdefault('introduced',dict(count=0,issues=[]))
    suggestions['issues'].extend(moved);suggestions['count']=len(suggestions['issues'])
    for page in result.get('files',[]):
        messages=[m for m in page.get('errors',[]) if advisory(m)]
        page['errors']=[m for m in page.get('errors',[]) if not advisory(m)]
        page.setdefault('warnings',[]).extend(messages)
    result['summary']['errors']=sum(bool(p.get('errors')) for p in result.get('files',[]))
    result['summary']['warnings']=sum(bool(p.get('warnings')) for p in result.get('files',[]))
    result['summary']['passed']=sum(not p.get('errors') and not p.get('warnings') for p in result.get('files',[]))
    result['hostPolicy']=dict(moduleBoundsOverlap='advisory; judge actual rendered content',upstreamReport='svg_quality_upstream_report.json')
    return result


def export_native(project,config,*,native=False,theme=None,local_font_metrics=False,layout_regions=None,anchor_text=False,precise_frames=False,clusters=None,languages=None,scene_effects=False):
    # The exporter extracts OOXML beside its output; nested edit runs exceed Windows path limits.
    from ..production_scope import scratch
    temporary=scratch(APP.parent/'tmp')
    with tempfile.TemporaryDirectory(prefix='pptx-',dir=temporary) as short:
        output=Path(short)/'deck.pptx'
        commands=([['stamp_native_fallbacks.py',project/'svg_output','--write']] if native else [])+[['svg_quality_checker.py',project,'--quick-generate','--canonical-authoring','--stage','final','--json'],['svg_to_pptx.py',project,'--quick-generate','--with-notes','--no-animations','--primary-language','zh-CN','-o',output]+(['--native-charts-and-tables'] if native else [])]
        if anchor_text and local_font_metrics:commands[-1].append('--anchor-text-frames')
        if precise_frames and anchor_text and local_font_metrics:commands[-1].append('--precise-text-frames')
        if layout_regions:
            trace=Path(short)/'layout-trace.json';commands[-1].extend(['--conversion-trace',trace])
        for args in commands:
            script=(APP/'src/pptflow/agent/svg_export.py') if local_font_metrics and args[0]=='svg_to_pptx.py' else VENDOR/'scripts'/args[0]
            try:completed=run([config['python'],'-X','utf8',script,*args[1:]],cwd=VENDOR,timeout=180)
            except subprocess.CalledProcessError as exc:
                message=(exc.stdout or '')+(exc.stderr or '')
                (project/(args[0]+'.log')).write_text(message,encoding='utf-8')
                report_file=project/'validation/svg_quality_report.json'
                if args[0]=='svg_quality_checker.py' and report_file.is_file():
                    original=read_json(report_file);adjusted=classify_svg_gate(original)
                    if adjusted!=original:
                        write_json(report_file.with_name('svg_quality_upstream_report.json'),original);write_json(report_file,adjusted)
                        if not adjusted['categories']['blocking']['issues']:continue
                raise ValueError('PPT-master原生导出未完成：'+message[-7000:]) from exc
            (project/(args[0]+'.log')).write_text(completed.stdout+completed.stderr,encoding='utf-8')
        if layout_regions:
            from .svg_layout_bounds import verify_converted_groups
            if clusters:
                from .native_clusters import materialize
                materialize(output,trace,clusters,languages,project/'svg_output/001.svg')
            if scene_effects:
                from .scene_finish import finish
                finish(output,trace,project/'svg_output/001.svg')
            verify_converted_groups(output,trace,layout_regions,project/'validation/layout-flow-bounds.json')
        shutil.copyfile(output,project/'deck.pptx')
    if theme:install_theme(project/'deck.pptx',theme)
    if native:
        from .native_line_style import style_exported_lines
        style_exported_lines(project/'deck.pptx',project)
    preserve_page_number_format(project/'deck.pptx',project)
    return project/'deck.pptx'


def assets_context(ctx):
    assets=[]
    for asset in load_project(ctx.root).assetManifest.assets:
        if (scope:=ctx.metadata.get('workerScope')) and asset.assetId not in scope['assets']:continue
        if asset.kind!='image':continue
        path=contained(ctx.root,asset.path)
        if not path.is_file():continue
        suffix=path.suffix.lower().lstrip('.');suffix='jpeg' if suffix=='jpg' else suffix
        # Originals stay on disk; reasonable-size image bytes travel only in the SVG response.
        with Image.open(path) as image:width,height=image.size
        assets.append(dict(assetId=asset.assetId,path=str(path),mime='image/'+suffix,width=width,height=height))
    return assets


def materialize_images(svg,assets):
    root=E.fromstring(svg.encode('utf-8'),E.XMLParser(resolve_entities=False,no_network=True))
    known={a['assetId']:a for a in assets}
    xlink_href = '{http://www.w3.org/1999/xlink}href'
    for element in root.iter():
        # Some SVG authors supply both SVG 2 and legacy image references.
        if (element.tag in ('image', '{http://www.w3.org/2000/svg}image')
                and 'href' in element.attrib and xlink_href in element.attrib):
            if element.get('href') != element.get(xlink_href):
                raise ValueError(f"图片 {element.get('id', 'image')} 来源冲突，请仅保留一个素材引用")
            del element.attrib[xlink_href]
        for key,value in list(element.attrib.items()):
            if E.QName(key).localname=='href' and value.startswith('asset:'):
                asset=known[value[6:]];element.set(key,'data:'+asset['mime']+';base64,'+base64.b64encode(Path(asset['path']).read_bytes()).decode())
    return E.tostring(root,encoding='unicode')


def design_svg(svg,assets):
    """Design continuity needs geometry and asset IDs, never image bytes as text."""
    root=E.fromstring(svg.encode('utf-8'),E.XMLParser(resolve_entities=False,no_network=True))
    known={sha256(a['path']):a['assetId'] for a in assets}
    for node in root.iter():
        for key,value in list(node.attrib.items()):
            if E.QName(key).localname=='href' and value.startswith('data:image/'):
                image_id=known.get(digest(base64.b64decode(value.split(',',1)[1])).hexdigest())
                node.set(key,'asset:'+image_id if image_id else '#embedded-image')
    return E.tostring(root,encoding='unicode')


def oversized_design_request(file):
    if not file.is_file() or file.stat().st_size<=400000:return False
    payload=read_json(file)['payload']
    if 'messages' in payload:
        content=payload['messages'][1]['content'];text=content if isinstance(content,str) else content[0]['text']
    else:
        content=payload['input'];text=content if isinstance(content,str) else content[0]['content'][0]['text']
    return len(text)>400000 and 'data:image/' in text


def source_snapshot(ctx):
    file=ctx.root/'upstream-authoring/current.json'
    current=sha256(ctx.root/'project.json')
    if file.is_file():
        source=read_json(file)
        if source['projectToken']==current:return source
    checkpoint=ctx.root/'ai-runs'/ctx.job.get('id','unknown')/'upstream-studio/run-source.json'
    if checkpoint.is_file():
        saved=read_json(checkpoint)
        if saved['projectToken']==current:return saved['source']
    return None


def studio(ctx,source=None,revisions=None):
    if source and source.get('nativeTemplate'):
        return read_json(contained(ctx.root,source['result']))
    root=ctx.root/'ai-runs'/ctx.job['id']/'upstream-studio';root.mkdir(parents=True,exist_ok=True)
    checkpoint=root/'run-source.json'
    if source:write_json(checkpoint,dict(projectToken=sha256(ctx.root/'project.json'),source=source))
    if revisions:
        root=root/('edit-'+digest(json.dumps([ctx.name,revisions],sort_keys=True).encode()).hexdigest()[:12]);root.mkdir(parents=True,exist_ok=True)
    result_file=root/'quality/result.json'
    if result_file.is_file():
        saved=read_json(result_file)
        if saved['projectToken']==sha256(ctx.root/'project.json') and saved.get('reviewSlides')==(sorted(ctx.request.reviewSlides) if ctx.request.reviewSlides else None):return saved
    outline=source['outline'] if source else ctx.metadata.get('outlineSnapshot',{}).get('outline')
    if not outline:
        from ..planning.draft import read_outline,create_outline
        from ..planning.draft_models import OutlineGenerateRequest
        from .stage_methods import method_context
        baseline=ctx.step('upstream-outline-base','读取内容策划上下文',lambda:dict(prior=read_outline(ctx.root)))['prior']
        child=replace(ctx,name=ctx.name+':auto-outline',folder=root/'outline',metadata={**ctx.metadata,'outlineBase':baseline,'stageMethods':method_context('planning')})
        saved=create_outline(child,OutlineGenerateRequest(brief=ctx.brief,instruction=ctx.request.goal,outlineRevision=baseline['revision'] if baseline else 0))
        outline=read_json(ctx.root/'outlines'/f'{saved["outlineRevision"]:04d}'/'outline.json')['outline']
    pages=outline['pages'];scope=set(ctx.request.reviewSlides or [p['slideId'] for p in pages]);config=ctx.metadata['config']
    focused=ctx.metadata.get('studioContextVersion',1)>=2
    delivery_evidence=ctx.metadata.get('studioDeliveryVersion')==1
    workspace=source.get('templateWorkspace',False) if source else ctx.metadata.get('skillBundle',{}).get('workflow',{}).get('templateWorkspace',False)
    packs=[source['templatePack']] if source and source.get('templatePack') else ctx.metadata.get('templatePackages',[])
    if any(p['id']=='green-gold-report' and p['revision']<=3 for p in packs):
        raise ValueError('旧绿金重构包已因遮盖原模板设计撤回；请重新选择原版模板制作。原任务与缓存保留。')
    native=next((p for p in packs if p.get('mode')=='native-pptx'),None)
    if native:
        from .native_template import create
        return create(ctx,native,outline,root/'native-template')
    if workspace and not source:
        from .data_mapping import register
        register(ctx,invoke,root/'data')
        ctx=replace(ctx,spec=load_project(ctx.root).model_dump(mode='json'))
    evidence=None
    if focused:
        def freeze_evidence():
            if source and source.get('evidenceFile'):
                file=contained(ctx.root,source['evidenceFile'])
                if sha256(file)!=source['evidenceSha256']:raise ValueError('制作证据快照已变化，不能覆盖原文证据')
                value=read_json(file)
            else:
                value=dict(sources=ctx.spec['sources'],documents=ctx.spec['documents'],
                    pages={p['slideId']:page_materials(ctx.spec,p) for p in pages})
            file=root/'evidence.json';write_json(file,value)
            return dict(path=str(file),sha256=sha256(file))
        frozen=ctx.step('upstream-evidence','冻结逐页制作证据与原文',freeze_evidence,lambda r:[Path(r['path'])])
        evidence=read_json(frozen['path'])
    def progress(stage,message,**values):ctx.bench.store.update(ctx.root,ctx.job['id'],'stage.'+stage,stage=message,progress=dict(stageId=stage,status='running',**values))
    template_paths=sorted(p.relative_to(VENDOR).as_posix() for p in (VENDOR/'templates/layouts').rglob('*.svg') if '/presentation_core/' in p.as_posix() or '/editorial_bleed/' in p.as_posix())
    if packs:template_paths=[layout['path'] for pack in packs for layout in pack['layouts']]
    style_names=[p.stem for p in (VENDOR/'references/visual-styles').glob('*.md') if not p.name.startswith('_')]
    def art_direct():
        progress('design','设计整稿视觉语言、构图节奏与素材方案')
        context=dict(goal=ctx.request.goal,brief=ctx.brief,outline=outline,userColorPreference=ctx.request.designStyle,
            visualStyles=style_names,templates=template_paths,availableImages=assets_context(ctx),imageModelReady=bool((ctx.metadata.get('imageModel') or {}).get('enabled')),
            methods=dict(strategist=reference('strategist-template.md'),shapeLanguage=reference('native-shape-authoring.md')))
        if workspace:context.update(templateWorkspace=True,selectedTemplate=ctx.request.templateId,datasets=ctx.spec['datasets'],nativeTools=object_catalog(),templateInstruction='Choose an actual compatible template for every page. selectedTemplate is the preferred family, not a mandate to fit data into a photo frame: use it where appropriate, and choose another registered layout or 07_blank when the content needs it. Preserve one coherent deck language. Use 07_blank only for a genuinely custom composition. Native chart/table template slots must use a real dataset. Photo templates need real supplied or generated imagery. Template geometry and fixed style become actual PowerPoint Masters/Layouts; visualBlueprint must work within their slot bounds.')
        system='Return StudioDirection JSON. Design a professional, coherent presentation from the full outline. Choose a real context.visualStyles value, a freely authored palette and installed Chinese/Latin typography (Microsoft YaHei, DengXian, SimHei, Bahnschrift, Arial, Georgia). Specify an actual visual construction per page, not vague adjectives or a repeated card grid. Compose at page scale: title can move, a diagram can dominate, imagery can bleed. Preserve factual relationships. Reuse context.templates only when useful; use the exact path or empty string. A template reference is not a forced layout. imagePrompt requests a useful original image or illustration WITHOUT text, logos or invented factual evidence; leave empty for pages better explained by native geometry. Use available image generation for real visual jobs, not a quota. Return EACH exact slideId in order. No user approval steps.'
        system+=' For each visualBlueprint state the reader question, single takeaway, dominant visual construction, evidence placement and how the composition differs from adjacent pages. Consolidate repeated statements rather than giving the same claim several display blocks. Use typography, whitespace and relevant imagery together; a blank layout is useful when its construction is specific to the content. Never invent data to create a chart.'
        system+=' The user permits visual reconstruction. If an existing layout forces generic colored panels or decoration unrelated to the message, choose that family\'s blank layout and design a stronger original composition. Keep palette/type coherence, but do not confuse preserving a weak sample layout with design quality. Use meaningful images, crop, type scale and open compositions where appropriate; never add rectangles just to fill space.'
        schema=StudioDirection.model_json_schema();images=None
        if focused:
            schema['$defs']['DirectionPage']['required'].append('blueprint')
            schema['$defs']['DirectionPage']['properties']['blueprint']={'$ref':'#/$defs/PageBlueprint'}
            schema['$defs']['PageBlueprint']['required']=list(schema['$defs']['PageBlueprint']['properties'])
            system+=' Each page MUST provide a structured blueprint: readerQuestion, takeaway, dominantVisual, mustKeepFacts (exact task facts and qualifications), evidencePlacement, assetNeeds, adjacentContrast. Use these fields as an executable communication brief. visualBlueprint is a short readable summary, not a substitute for these fields. Do not introduce facts in the design stage.'
            if workspace:
                context['nativeObjectSchema']=NativeObject.model_json_schema()
                system+=' Plan native objects using nativeObjectSchema. Do not promise chart styling controls absent from that schema; axis maximum, legend and point-marker appearance are currently renderer-managed.'
        context['sources']=[dict(sourceId=s['sourceId'],sourceName=Path(s['path']).name) for s in ctx.spec.get('sources',[])]
        if packs:
            context['templatePackages']=[pack_summary(p) for p in packs]
            context['templateInstruction']='Choose one templatePack from templatePackages, honoring selectedTemplate when it names a pack. All page template paths must belong to that pack. Its theme and original geometry are authoritative, not a moodboard. Use its blank layout for custom composition. Attached contact sheets are STYLE EXAMPLES ONLY: their titles, numbers and narratives are not this task facts. Plan a varied sequence of page roles from the current outline. The same frozen design pack will guide production and refinement.'
            schema['properties']['templatePack']={'type':'string','enum':[p['id'] for p in packs]};schema['required'].append('templatePack')
            images=[p['overviewData'] for p in packs]
            system+=' A project-owned template package is supplied: select its exact ID and keep its palette and typography. Choose page roles that express the outline, never copy example contents.'
        frozen_design=(root/'design/model/request.json').is_file()
        value=StudioDirection.model_validate(invoke(ctx,system,context,schema,root/'design/model',images))
        if focused and not frozen_design and any(p.blueprint is None for p in value.pages):raise ValueError('新设计缺少结构化页面蓝图')
        if [p.slideId for p in value.pages]!=[p['slideId'] for p in pages]:raise ValueError('设计方案页序与大纲不一致')
        if value.visualStyle not in style_names:raise ValueError('设计引用了不存在的上游视觉方法')
        if any(p.template and p.template not in template_paths for p in value.pages):raise ValueError('设计引用了不存在的上游模板')
        if workspace:
            selected=next((p for p in packs if p['id']==value.templatePack),None)
            if packs and selected is None:raise ValueError('设计未选择本次已冻结的模板包')
            if selected:
                if ctx.request.templateId not in ('auto',selected['id']):raise ValueError('设计与所选模板包不一致')
                allowed={p['path'] for p in selected['layouts']};blank=next(p['path'] for p in selected['layouts'] if p['role']=='blank')
                value.palette=selected['theme']['colors'];value.typography=selected['theme']['typography']
            for page in value.pages:
                if not page.template:page.template=blank if selected else 'templates/layouts/presentation_core/templates/07_blank.svg'
                if selected and page.template not in allowed:raise ValueError('页面引用了所选设计包以外的版式')
        write_json(root/'design.json',value.model_dump(mode='json'));return dict(path=str(root/'design.json'))
    if source:
        direction=source['direction'];write_json(root/'design.json',direction)
    else:
        art=ctx.step('upstream-design','保存整稿设计方案',art_direct,lambda r:[Path(r['path'])]);direction=read_json(art['path'])
    theme_pack=next((p for p in packs if p['id']==direction.get('templatePack')),None)
    theme=theme_pack['theme'] if theme_pack else None
    assets=assets_context(ctx);native_calls=[];dataset_bindings=source.get('datasetBindings',{}) if source else {}
    if not source:
        for page_plan in direction['pages']:
            if not page_plan['imagePrompt'] or not (ctx.metadata.get('imageModel') or {}).get('enabled'):continue
            def image():
                from ..providers.images import generate_image
                folder=root/'images'/page_plan['slideId']
                output=generate_image(ctx.metadata['imageModel'],page_plan['imagePrompt'],folder,lambda:ctx.bench.image_model.credentials(ctx.metadata['imageModel']))
                return dict(assetId='visual_'+page_plan['slideId'],path=output['file'],mime='image/png',width=output['width'],height=output['height'])
            progress('production','准备页面主视觉：'+page_plan['slideId'])
            saved=ctx.step('upstream-image-'+page_plan['slideId'],'生成设计需要的主视觉',image,lambda r:[Path(r['path'])]);assets.append(saved)
    else:assets=source.get('assets',assets)
    def author(page,index,folder,previous,revision=None,images=None):
        plan=next(p for p in direction['pages'] if p['slideId']==page['slideId'])
        template=prototype(plan['template'],packs) if plan['template'] else None
        context=dict(goal=ctx.request.goal,outline=outline,direction=direction,currentPage=page,pageIndex=index,materials=page_materials(ctx.spec,page),datasets=ctx.spec['datasets'],assets=[{k:v for k,v in a.items() if k!='path'} for a in assets],
            templateSvg=design_svg(template,assets) if template else None,previousPages=previous,revision=revision,
            methods=dict(executor=reference('executor-base.md'),shape=reference('native-shape-authoring.md'),visualStyle=reference('visual-styles/'+direction['visualStyle']+'.md')))
        if plan['imagePrompt'] or assets:context['methods']['image']=reference('executor-image.md')
        if ctx.spec['datasets']:context['methods']['data']=reference('native-data-interface.md')
        if workspace:
            context.update(templateContract=template_contract(plan['template'],template),nativeTools=object_catalog())
            context['methods']['structure']=reference('pptx-structure-interface.md')
        if theme_pack:context['templateDesign']=pack_summary(theme_pack)
        if focused:
            from .studio_context import authoring_methods,page_direction,deck_outline,previous_pages
            context.update(outline=deck_outline(outline),direction=page_direction(direction,page['slideId']),
                materials=evidence['pages'][page['slideId']],previousPages=previous_pages(previous),
                methods=authoring_methods(direction['visualStyle'],workspace=workspace,
                    images=bool(plan['imagePrompt'] or assets),data=bool(ctx.spec['datasets'])))
        system='''Return AuthoredPage JSON. Author the actual complete 1280x720 SVG slide using the full upstream methods in context. It will be converted by the official PPT-master exporter to editable native DrawingML. This is a designed slide, not a web page. Use the WHOLE canvas; choose your own title position, scale, information field and composition. Preserve all important facts, numbers, source limitations, and the exact currentPage.title (manual line breaks allowed). Put full explanations in existing speaker notes, not every sentence on screen. Distinguish display typography, statement, body and source. Use visual weight, meaningful geometry, actual images and carefully chosen local emphasis, not just rectangles around every bullet. Follow direction and previousPages for deck continuity but vary page construction with its job. Background, title and page field are not fixed slots. Use native SVG paths, gradients, text/tspan and shapes. Root viewBox="0 0 1280 720", lang="zh-CN", font-family with an installed CJK face, and data-pptx-page-role="content" (cover/section/closing when appropriate). Explicit text line breaks through positioned tspan; no CSS, script or foreignObject. All text remains native, never an entire-slide image. Image href="asset:ID" uses a supplied asset ID; never invent URLs or local paths. Icons may use upstream <use data-icon="..."> only if resolvable. SVG prototypes are references; remove prototype placeholders and master/layout/placeholder metadata unless implementing their complete contract. Group logical objects with stable IDs. When revision is supplied, solve its actual design problem; redesign composition when needed while preserving facts, title and limitations. Return only JSON, no markdown fences.'''
        system+=' Use the visualBlueprint as a communication plan: make its main relationship visible, remove redundant restatements while retaining distinct facts and qualifications, and vary the information field with the page task. Preserve exact materials.sourceName and locator values in speaker notes/audit records. Do not print source labels, internal IDs, retrieval positions or production notes on final slides. Never invent a page number for plain text. Keep substantive proposal/sample qualifications in main content. Page numbering is optional and follows the chosen original template throughout the deck.'
        system+='\nCanonical authoring: every root-level g module declares data-pptx-bounds="x y width height" in root coordinates enclosing its content. Every background/decoration element with data-pptx-role also has a stable id. Keep labels inside declared module bounds. Do not omit these exporter contracts.'
        if delivery_evidence:system+=' Group coherent diagram content into bounded modules; intentional overlap is a layout choice, not a visual failure. Keep an overlaid image caption inside its image module, or put it completely outside the image bounds.'
        if workspace:system+='\nACTUAL TEMPLATE WORKSPACE: override the reference-only instruction. Reproduce EVERY context.templateContract slot as a DIRECT root g with its exact id, data-pptx-placeholder and bounds, and exactly one DIRECT child with data-pptx-carrier="true" of the required tag. Fill it with actual content; no sample data or {{placeholders}}. The host preserves the real prototype Master/Layout layers, so do not redraw or cover them. Compose only in its intended content fields. For every chart/table use nativeObjects with a real dataRef; insert a g marker data-workbench-object="ID" at the correct paint position. The host builds actual native objects using the dataset, not numbers invented in SVG. A typed chart/table slot contains this marker as its sole direct carrier child with data-pptx-carrier="true". Presets/icons use the same mechanism with nativeObjects kind=preset/icon, id, box={x,y,w,h}, preset/icon exact catalog value, fill,stroke. Use those real tools for meaningful symbols, not guessed icon paths or shape metadata. Return nativeObjects=[] only when no such object is useful. Text and image carriers retain their correct direct SVG tags.'
        if theme_pack:system+='\nUse templateDesign.theme colors and typography across text, diagrams, icons and images. Native chart/table styles are supplied by the host from this same theme. The template is a design system, never source facts. In a text placeholder use ONE text carrier, with x/dy-stacked tspans for multiple lines, never independently y-positioned text fragments. Keep title complete and leave the source footer slot empty; keep provenance in notes and material qualifications in the main content. The exact frozen template and theme remain authoritative during revision.'
        if workspace:system+=' Tables support tableHeaders for display labels (one per actual column) and tableTotal=true for a computed additive total row. Use these native fields instead of drawing totals outside the table or adding a total as another dataset category. Do not sum non-additive measures.'
        if focused:system+='\nMethods contain selected, hash-recorded upstream sections relevant to this task; the actual converter contracts above remain mandatory. Make the structured blueprint readerQuestion, takeaway and dominantVisual visible in the composition. Preserve every mustKeepFacts qualification; evidencePlacement guides internal note/audit citations and full notes. Use adjacentContrast to avoid repeating the neighboring construction. Previous pages are geometry/text summaries for continuity, not templates to copy.'
        value=None
        attempts=(3 if workspace else 2) if ctx.metadata.get('automaticModelRepairs',True) else 1
        for attempt in range(attempts):
            target=folder/'model' if attempt==0 else folder/('corrected' if attempt==1 else 'corrected-2')
            # Keep the rejected oversized request; resume this unfinished page with bounded context.
            saved_request=target/'request.json'
            if oversized_design_request(saved_request):
                target=target/'bounded-context'
            schema=AuthoredPage.model_json_schema()
            if not workspace:schema['properties'].pop('nativeObjects',None)
            value=AuthoredPage.model_validate(invoke(ctx,system,context,schema,target,images))
            try:
                svg=materialize_images(value.svg,assets)
                if workspace:
                    svg=materialize_objects(svg,value.nativeObjects,ctx.spec['datasets'],target,config,theme=theme)
                    svg=apply_template(svg,plan['template'],template,theme)
                validate_svg(svg);write_bytes(folder/'page.svg',svg.encode('utf-8'))
                # Run the actual converter contract while the page can still be corrected independently.
                check=folder/'check';(check/'svg_output').mkdir(parents=True,exist_ok=True);write_bytes(check/'svg_output/001.svg',svg.encode('utf-8'))
                if workspace:
                    run([config['python'],'-X','utf8',VENDOR/'scripts/stamp_native_fallbacks.py',check/'svg_output','--write'],cwd=VENDOR,timeout=30)
                    shutil.copyfile(check/'svg_output/001.svg',folder/'page.svg')
                run([config['python'],'-X','utf8',VENDOR/'scripts/svg_quality_checker.py',check,'--quick-generate','--canonical-authoring','--stage','final','--json'],cwd=VENDOR,timeout=90)
                write_json(folder/'design.json',dict(explanation=value.designExplanation));return dict(status='page_ready',pageIndex=index,slideId=page['slideId'],title=page['title'],path=str(folder/'page.svg'),nativeTools=read_json(target/'native-tools.json')['objects'] if workspace else [])
            except (ValueError,E.XMLSyntaxError) as exc:error=str(exc)
            except subprocess.CalledProcessError as exc:error=(exc.stdout or '')+(exc.stderr or '')
            if attempt==attempts-1:raise ValueError('页面SVG尚需修正，已保留其他页：'+error[-3000:])
            context={**context,'previousCandidate':value.svg,'previousNativeObjects':[v.model_dump(mode='json') for v in value.nativeObjects],'validationError':error[-6000:]}
    initial=root/'initial';(initial/'svg_output').mkdir(parents=True,exist_ok=True);(initial/'notes').mkdir(exist_ok=True)
    authored=[];requested_changes=[]
    before=None
    if revisions or (delivery_evidence and source):
        before=rendered_pages(replace(ctx,name=ctx.name+':source-images',folder=root/'before',metadata={**ctx.metadata,'_polishing':True}))
    for index,page in enumerate(pages,1):
        destination=initial/'svg_output'/f'{index:03d}.svg'
        if source:
            original=contained(ctx.root,Path(source['project'])/'svg_output'/f'{index:03d}.svg')
            if revisions and page['slideId'] in revisions:
                revision=dict(instruction=revisions[page['slideId']],currentSvg=design_svg(original.read_text(encoding='utf-8'),assets))
                images=['data:image/png;base64,'+base64.b64encode((Path(before['images'])/f'slide-{index:03d}.png').read_bytes()).decode()]
                saved=ctx.step('upstream-edit-'+page['slideId'],f'修改第 {index} 页原生设计',lambda:author(page,index,root/'pages'/page['slideId'],[],revision,images),lambda r:[Path(r['path'])])
                native_calls.extend(saved.get('nativeTools',[]))
                for item in saved.get('nativeTools',[]):
                    if item['kind']=='chart':dataset_bindings.setdefault(page['slideId'],{})[item['id']]=item['dataRef']
                shutil.copyfile(saved['path'],destination);requested_changes.append(dict(slideId=page['slideId'],round=0,operations=1,kind='requested-native-page-edit'))
            else:shutil.copyfile(original,destination)
        else:
            progress('production',f'原生设计第 {index}/{len(pages)} 页',pageIndex=index,pageCount=len(pages))
            saved=ctx.step('upstream-page-'+page['slideId'],f'保存第 {index} 页原生设计',lambda:author(page,index,root/'pages'/page['slideId'],authored[-2:]),lambda r:[Path(r['path'])])
            native_calls.extend(saved.get('nativeTools',[]))
            for item in saved.get('nativeTools',[]):
                if item['kind']=='chart':dataset_bindings.setdefault(page['slideId'],{})[item['id']]=item['dataRef']
            shutil.copyfile(saved['path'],destination);authored.append(dict(slideId=page['slideId'],svg=design_svg(destination.read_text(encoding='utf-8'),assets)))
        (initial/'notes'/f'{index:03d}.md').write_text(page.get('notes',''),encoding='utf-8')
    current=initial;reviews={};changes=requested_changes;exported=None;last_images=None
    review_scope=set(scope);source_reads={}
    if delivery_evidence and source and source.get('evidenceSha256')==frozen['sha256']:
        source_reads=source.get('sourceLookups',{})
    visual_rounds=[visual_round(before,pages,0)] if before else []
    for round_number in range(1,4 if ctx.metadata.get('automaticModelRepairs',True) else 2):
        stage=root/f'round-{round_number:02d}';stage.mkdir(exist_ok=True)
        def convert():
            file=export_native(current,config,native=workspace,theme=theme);return dict(path=str(file))
        native=ctx.step('upstream-convert-'+str(round_number),'上游原生导出',convert,lambda r:[Path(r['path'])])
        def publish():
            from ..office_bridge import import_pptx
            bindings=export_bindings(current,pages,dataset_bindings) if workspace else dataset_bindings
            return import_pptx(ctx.root,native['path'],'PPT-master原生设计.pptx',page_identity=pages,dataset_bindings=bindings)
        ctx.step('upstream-publish-'+str(round_number),'保存原生设计与对象映射',publish,mutates=True)
        if source:write_json(checkpoint,dict(projectToken=sha256(ctx.root/'project.json'),source=source))
        local=replace(ctx,name=ctx.name+':upstream-render-'+str(round_number),folder=stage,spec=load_project(ctx.root).model_dump(mode='json'),metadata={**ctx.metadata,'_polishing':True})
        progress('refinement','查看全稿构图与实际PowerPoint页图',round=round_number)
        exported=rendered_pages(local);last_images=Path(exported['images'])
        if delivery_evidence:
            from .studio_delivery import delivery_receipt
            receipt_file=stage/'delivery-evidence.json'
            if receipt_file.is_file():delivery=read_json(receipt_file)
            else:
                delivery=delivery_receipt(ctx.root,current,pages,exported,source=source,before=before,scope=set(revisions or scope))
                write_json(receipt_file,delivery)
        visual_rounds.append(visual_round(exported,pages,round_number))
        sheet=stage/'contact-sheet.png';width=900;columns=2;rows=(len(pages)+1)//2
        canvas=Image.new('RGB',(width*columns,rows*535),'#E8EBEF');draw=ImageDraw.Draw(canvas)
        for index,page in enumerate(pages):
            image=Image.open(last_images/f'slide-{index+1:03d}.png').convert('RGB');image.thumbnail((880,495));x=(index%2)*width+10;y=(index//2)*535+28;canvas.paste(image,(x,y));draw.text((x,y-20),str(index+1)+' / '+page['slideId'],fill='#18212B')
        canvas.save(sheet)
        image_files=[sheet]+[last_images/f'slide-{index:03d}.png' for index,page in enumerate(pages,1) if page['slideId'] in (review_scope if focused else scope)]
        def critique():
            active_scope=review_scope if focused else scope
            context=dict(goal=ctx.request.goal,outline=outline,direction=direction,scope=sorted(active_scope),round=round_number,verificationOnly=round_number==3,previousReview=reviews,renderer=exported['renderer'],comparisonFocus='Compare the result with the prior review and the intended reader task. Identify repeated claims, weak visual relationships, ineffective changes, source clutter and inconsistent numbering. A useful sparse page can remain sparse; do not add decorative visuals or invent facts.',methods=dict(visualReview=reference('visual-review.md')))
            if theme_pack:context['templateDesign']=pack_summary(theme_pack)
            if delivery_evidence:context['deliveryEvidence']=delivery
            context['sourceContext']=[dict(slideId=p['slideId'],documents=page_source_context(ctx.spec,p)) for p in pages if p['slideId'] in scope]
            if focused:
                from .studio_context import review_methods,source_lookup
                context['methods']=review_methods()
                context['direction']={**direction,'pages':[p for p in direction['pages'] if p['slideId'] in active_scope]}
                context['sourceContext']=[dict(slideId=ident,documents=[dict(sourceId=d['sourceId'],sourceName=d['sourceName'],
                    blocks=[{k:b[k] for k in ('blockId','locator','characterOffset')} for b in d['blocks']])
                    for d in evidence['pages'][ident]]) for ident in sorted(active_scope)]
                if delivery_evidence:
                    from .studio_context import shared_source_lookups
                    source_reads.update(shared_source_lookups(evidence,source_reads,active_scope))
                context['sourceLookups']={ident:source_reads.get(ident,[]) for ident in sorted(active_scope)}
                if workspace:context['nativeChartCapabilities']=dict(requestFields=['chartType','showValues','majorUnit','axisTitle','categoryLabel','includePeriod','fill','stroke'],rendererManaged=['axis maximum','legend','point markers'])
            images=['data:image/png;base64,'+base64.b64encode(file.read_bytes()).decode() for file in image_files]
            system='Return DeckVerdict JSON after inspecting the ACTUAL attached whole-deck contact sheet and target page images. Evaluate the communication job, factual relationships, professional visual construction, meaningful imagery, typographic hierarchy, whitespace, density and whole-deck rhythm. A clean but generic box-and-text page is not finished merely because it has no clipping. Prefer specific design improvements to a beauty score. Flag redesign when the actual construction needs it, with concrete, actionable instructions. Preserve title, numbers, sources, limitations and speaker notes. Return exactly the slideIds in context.scope; never request other-page modifications. Use supplied upstream review methods as design guidance, but our workbench handles execution and does not require human approvals or extra agents. On verificationOnly report remaining problems without requesting another redesign.'
            if focused:system+=' Compare the actual page with each structured blueprint field, especially the dominant visual and mustKeepFacts. Source names and locators alone do NOT verify facts. Before certifying numeric/date/causal claims or alleging a factual error, request the needed original passage through sourceQueries (sourceId, optional blockId, query), unless an existing sourceLookups passage already resolves it. Do not ask for unrelated sources or repeatedly reread resolved passages. Keep factual conclusions provisional until the host returns exact source text. After round one, unchanged pages retain their earlier review; inspect the whole contact sheet for continuity and only return scope pages.'
            if focused and workspace:system+=' Respect nativeChartCapabilities: optional renderer-managed styling preferences are suggestions when the data and reading remain clear. Continue to flag real misrepresentation, overlap, clipping or unreadability; do not repeatedly request unsupported styling changes.'
            if delivery_evidence:system+=' Host deliveryEvidence records actual SVG module differences, speaker-notes XML checks, native object counts and hash-verified Office export artifacts. Object counts prove native structure, not a saved/reopened editing exercise. Use these receipts for edit scope, notes and same-build delivery; unavailable/false values remain unverified. Classify EVERY issue.category: page for an actual visual/content construction defect, fact for a factual contradiction or unresolved source question, delivery for missing/mismatched scope, notes or export evidence. Delivery checks are not page defects and must never request page redesign. Set redesign=false when only delivery checks remain. Do not invent a defect merely because an image cannot itself prove a condition covered by the host receipt. Keep independent fact and visual findings distinct.'
            verdict_schema=DeckVerdict.model_json_schema()
            if delivery_evidence:verdict_schema['$defs']['Issue']['required'].append('category')
            verdict=DeckVerdict.model_validate(invoke(ctx,system,context,verdict_schema,stage/'review-model',images))
            if sorted(p.slideId for p in verdict.pages)!=sorted(active_scope):raise ValueError('复查页范围与本次目标不一致')
            if focused and any(p.sourceQueries for p in verdict.pages):
                lookup_scope={p.slideId for p in verdict.pages if p.sourceQueries}
                for page_verdict in verdict.pages:
                    queries=[q.model_dump(mode='json') for q in page_verdict.sourceQueries]
                    if not queries:continue
                    allowed={d['sourceId'] for d in evidence['pages'][page_verdict.slideId]}
                    source_reads.setdefault(page_verdict.slideId,[]).extend(source_lookup(evidence,queries,allowed))
                write_json(stage/'source-lookups.json',source_reads)
                context.update(scope=sorted(lookup_scope),sourceLookups={ident:source_reads.get(ident,[]) for ident in sorted(lookup_scope)},
                    provisionalReview=dict(overall=verdict.overall,pages=[p.model_dump(mode='json') for p in verdict.pages if p.slideId in lookup_scope]))
                lookup_images=['data:image/png;base64,'+base64.b64encode(file.read_bytes()).decode() for file in
                    [sheet]+[last_images/f'slide-{index:03d}.png' for index,page in enumerate(pages,1) if page['slideId'] in lookup_scope]]
                confirmed=DeckVerdict.model_validate(invoke(ctx,system+' Exact original passages are now supplied in sourceLookups with source hashes and offsets. Resolve the provisional factual doubts for ONLY context.scope using those passages; preserve prior visual findings unless resolved. Distinguish an actual contradiction from unavailable evidence. Do not rewrite correct facts. Return sourceQueries=[]; unavailable evidence remains an explicit warning, never a fabricated fact or citation.',context,verdict_schema,stage/'source-review-model',lookup_images))
                if sorted(p.slideId for p in confirmed.pages)!=sorted(lookup_scope):raise ValueError('原文复核页范围与本次目标不一致')
                for page_verdict in confirmed.pages:
                    unresolved=[v for v in source_reads.get(page_verdict.slideId,[]) if v['status']!='found']
                    if page_verdict.sourceQueries or unresolved:
                        page_verdict.issues.append(Issue(category='fact',severity='warning',problem='部分事实原文尚未取得或仍需回查；保留当前事实与限定，核对原始资料后再修改',fix=''))
                confirmations={p.slideId:p for p in confirmed.pages}
                verdict.pages=[confirmations.get(p.slideId,p) for p in verdict.pages]
            write_json(stage/'review.json',verdict.model_dump(mode='json'));return dict(path=str(stage/'review.json'))
        saved=ctx.step('upstream-review-'+str(round_number),'保存全稿视觉诊断',critique,
            lambda r:[Path(r['path']),sheet]+([stage/'source-lookups.json'] if (stage/'source-lookups.json').is_file() else [])+([stage/'delivery-evidence.json'] if delivery_evidence else []));verdict=read_json(saved['path'])
        if focused and (stage/'source-lookups.json').is_file():source_reads=read_json(stage/'source-lookups.json')
        if delivery_evidence:
            from .studio_context import shared_source_lookups
            pending={p['slideId'] for p in verdict['pages'] if not source_reads.get(p['slideId']) and
                any(i.get('category')=='fact' for i in p['issues'])}
            shared=shared_source_lookups(evidence,source_reads,pending) if pending else {}
            pending={ident for ident in pending if shared[ident]}
            if pending:
                def confirm_shared():
                    context=dict(goal=ctx.request.goal,scope=sorted(pending),sourceLookups={ident:shared[ident] for ident in sorted(pending)},
                        provisionalReview=dict(overall=verdict['overall'],pages=[p for p in verdict['pages'] if p['slideId'] in pending]))
                    images=['data:image/png;base64,'+base64.b64encode(file.read_bytes()).decode() for file in
                        [sheet]+[last_images/f'slide-{index:03d}.png' for index,page in enumerate(pages,1) if page['slideId'] in pending]]
                    value=DeckVerdict.model_validate(invoke(ctx,
                        'Return DeckVerdict JSON for exactly context.scope. Resolve ONLY the provisional factual doubts using the exact host-returned sourceLookups shared from another page of this same frozen task. Do not infer verification from a filename. Preserve the prior page-design and delivery findings; the host merges only your fact-category issues. Use category=fact for a proven contradiction or unavailable evidence. A proven contradiction gets a specific page correction; unavailable evidence gets fix="" and remains unverified. Return sourceQueries=[]; do not request page redesign merely to obtain evidence.',
                        context,DeckVerdict.model_json_schema(),stage/'shared-source-review-model',images))
                    if sorted(p.slideId for p in value.pages)!=sorted(pending):raise ValueError('共享原文复核范围与本次目标不一致')
                    for page_verdict in value.pages:
                        if page_verdict.sourceQueries:page_verdict.issues.append(Issue(category='fact',severity='warning',problem='共享原文仍不足以解决全部疑点，需继续核对原文',fix=''))
                    write_json(stage/'shared-source-review.json',value.model_dump(mode='json'))
                    write_json(stage/'shared-source-lookups.json',{ident:shared[ident] for ident in sorted(pending)})
                    return dict(path=str(stage/'shared-source-review.json'),lookups=str(stage/'shared-source-lookups.json'))
                checked=ctx.step('upstream-shared-source-review-'+str(round_number),'复用原文核对关联页事实',confirm_shared,
                    lambda r:[Path(r['path']),Path(r['lookups'])])
                confirmations={p['slideId']:p for p in read_json(checked['path'])['pages']}
                source_reads.update(read_json(checked['lookups']))
                for page in verdict['pages']:
                    if page['slideId'] in confirmations:
                        resolved=confirmations[page['slideId']]
                        page['issues']=[i for i in page['issues'] if i.get('category')!='fact']+[i for i in resolved['issues'] if i.get('category')=='fact']
                        page['summary']=resolved['summary']
        if focused:reviews.update({p['slideId']:p for p in verdict['pages']})
        else:reviews={p['slideId']:p for p in verdict['pages']}
        verified_facts={ident for ident,reads in source_reads.items() if reads and all(r['status']=='found' for r in reads)}
        targets=repair_targets(verdict,round_number,delivery_evidence=delivery_evidence,verified_facts=verified_facts)
        if not ctx.metadata.get('automaticModelRepairs',True):targets=[]
        if not targets:break
        next_project=stage/'revised';(next_project/'svg_output').mkdir(parents=True,exist_ok=True);shutil.copytree(current/'notes',next_project/'notes',dirs_exist_ok=True)
        for index,page in enumerate(pages,1):
            target=next((t for t in targets if t['slideId']==page['slideId']),None);destination=next_project/'svg_output'/f'{index:03d}.svg'
            if target:
                progress('refinement',f'针对性重设计第 {index} 页',pageIndex=index,pageCount=len(pages),round=round_number)
                previous=dict(currentSvg=design_svg((current/'svg_output'/f'{index:03d}.svg').read_text(encoding='utf-8'),assets),review=target)
                images=['data:image/png;base64,'+base64.b64encode(file.read_bytes()).decode() for file in (sheet,last_images/f'slide-{index:03d}.png')]
                repaired=ctx.step('upstream-redesign-'+str(round_number)+'-'+page['slideId'],'保存页面重设计',lambda:author(page,index,stage/'repairs'/page['slideId'],[],previous,images),lambda r:[Path(r['path'])])
                native_calls.extend(repaired.get('nativeTools',[]))
                for item in repaired.get('nativeTools',[]):
                    if item['kind']=='chart':dataset_bindings.setdefault(page['slideId'],{})[item['id']]=item['dataRef']
                shutil.copyfile(repaired['path'],destination);changes.append(dict(slideId=page['slideId'],round=round_number,operations=1,kind='native-page-redesign'))
            else:shutil.copyfile(current/'svg_output'/f'{index:03d}.svg',destination)
        current=next_project
        if focused:review_scope={p['slideId'] for p in targets}
    token=sha256(ctx.root/'project.json');remaining=[dict(slideId=id,**issue) for id,review in reviews.items() for issue in review['issues'] if issue['severity']!='suggestion']
    folder=root/'quality';folder.mkdir(exist_ok=True)
    report=dict(status='needs_attention' if remaining else 'polished',projectToken=token,buildId=exported['buildId'],renderer=exported['renderer'],methods=[dict(ref='ppt-deck-editor@1',title='精修返修')],reviewSlides=sorted(scope) if ctx.request.reviewSlides else None,deckPages=len(pages),reviewedPages=len(reviews),repairedPages=len({c['slideId'] for c in changes}),changes=changes,reviews=reviews,remainingIssues=remaining,modelOpinions=True,engine='PPT-master official native DrawingML',wholeDeckImages=True)
    report['suggestions']=[dict(slideId=id,**issue) for id,review in reviews.items() for issue in review['issues'] if issue['severity']=='suggestion']
    report.update(templateWorkspace=workspace,templates=[dict(slideId=p['slideId'],path=p['template']) for p in direction['pages']],nativeToolCalls=native_calls)
    if theme_pack:report['templatePackage']={k:theme_pack[k] for k in ('id','title','revision','resourceHash')}
    report['methods']=[dict(ref=f"{s['skillId']}@{s['revision']}",title=s['title']) for s in ctx.metadata.get('skillBundle',{}).get('skills',[]) if s['skillId']=='ppt-deck-editor'] or report['methods']
    report['visualRounds']=visual_rounds
    if delivery_evidence:report['deliveryEvidence']=delivery
    if focused:report.update(contextVersion=2,sourceLookups=source_reads,
        factualEvidenceStatus='needs_attention' if any(v['status']!='found' for reads in source_reads.values() for v in reads) else 'passages_returned' if source_reads else 'not_requested',
        evidenceFile=str(Path(frozen['path']).relative_to(ctx.root)))
    write_json(folder/'polish-report.json',report)
    snapshot=dict(projectToken=token,project=str(current.relative_to(ctx.root)),direction=direction,outline=outline,assets=assets,templateWorkspace=workspace,datasetBindings=dataset_bindings)
    if focused:snapshot.update(evidenceFile=str(Path(frozen['path']).relative_to(ctx.root)),evidenceSha256=frozen['sha256'])
    if delivery_evidence:snapshot['sourceLookups']=source_reads
    if theme_pack:snapshot['templatePack']=theme_pack
    write_json(ctx.root/'upstream-authoring/current.json',snapshot)
    progress('delivery',f'原生PPT已生成，检查 {len(reviews)} 页，返修 {report["repairedPages"]} 页，剩余 {len(remaining)} 项')
    result=dict(status='generated',buildId=exported['buildId'],projectToken=token,reviewSlides=sorted(scope) if ctx.request.reviewSlides else None,officeReport=exported.get('officeReport'),polishReport=str((folder/'polish-report.json').relative_to(ctx.root)),polishStatus=report['status'],remainingIssues=len(remaining),reviewedPages=len(reviews),repairedPages=report['repairedPages'])
    if theme_pack:
        result.update(templatePackage=report['templatePackage'],actualReviewedSlides=sorted(reviews),
            placedImagePages=[p['slideId'] for i,p in enumerate(pages,1) if '<image' in (current/'svg_output'/f'{i:03d}.svg').read_text(encoding='utf-8')],
            nextActionHint='原生制作、实际导图和针对性返修已执行。依据remainingIssues与具体目标决定是否继续；已有主视觉无需重复生成。')
    result['quality']=exported['quality']
    if delivery_evidence:
        result['deliveryEvidence']=delivery
        result['actualReviewedSlides']=sorted(reviews)
        result['nextActionHint']='实际目标页看图、修改范围/备注核对及导出收据已保存于deliveryEvidence。按实际未解决问题行动；交付核验问题不通过重绘页面解决，已有看图和同版导出无需因缺少文字摘要重复执行。模型意见不等于人工验收。'
    write_json(result_file,result)
    return result
