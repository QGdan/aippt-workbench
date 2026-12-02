"""Persist stage receipts and resume successful local work without repeating model calls."""
from copy import deepcopy
from datetime import datetime,timezone
from hashlib import sha256 as digest
import json
from pathlib import Path
import subprocess
import time
import uuid
from ..runtime import APP,read_json,write_json,sha256
from ..contracts import load_project,contained
from ..providers import generate,ProviderConfig
from ..providers.tasks import SYSTEM,REVISION_SYSTEM,task_schema,validate_output
from ..planning import plan_project
from ..planning.service import prepare_plan
from ..compiler import build_project,render_project
from ..preview import preview_project
from ..audit import audit_project
from ..ingest import ingest_project
from .models import PipelineInput
from ..agent.mutation import project_lock


def fingerprint(value):
    return digest(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def now():return datetime.now(timezone.utc).isoformat()


def resource_hashes(root,spec):
    result={}
    for item in [*spec['sources'],*spec['assetManifest']['assets']]:
        value=sha256(contained(root,item['path']))
        if item.get('sha256') and value!=item['sha256'].lower():raise ValueError('Resource hash mismatch: '+item['path'])
        result[item['path']]=value
    for page in spec['deck']['slides']:
        for element in page['elements']:
            ref=element.get('conversionRef')
            if ref:
                file=contained(root,ref['path'])
                if sha256(file)!=ref['sha256']:raise ValueError('SVG conversion changed: '+ref['path'])
                result[ref['path']]=sha256(file)
    return result


def context_for(spec,seed,instruction,theme,catalog):
    # Keep original files local: only structured text, locator metadata and IDs enter the prompt.
    return dict(instruction=instruction,brief=seed.get('brief') or spec['brief'],documents=spec['documents'],datasets=spec['datasets'],
        assets=spec['assetManifest']['assets'],reviewedSeed=seed,theme=theme,layouts=catalog,
        deck=dict(revision=spec['deck']['revision'],slides=spec['deck']['slides']))


def model_task(project,provider_path,task,instruction,seed_path=None,theme_path=None,catalog_path=None):
    root=Path(project).resolve();spec=load_project(root).model_dump(mode='json');resource_hashes(root,spec)
    seed=read_json(seed_path) if seed_path else None
    if task=='plan' and not seed:raise ValueError('Model planning requires a reviewed --seed-plan')
    theme=read_json(theme_path or APP/'themes/research-editorial.json');catalog=read_json(catalog_path or APP/'layouts/research-editorial.json')
    if seed:prepare_plan(spec,seed,theme,catalog)
    dest=root/'model-runs'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uuid.uuid4().hex[:8]);dest.mkdir(parents=True)
    context=context_for(spec,seed or {},instruction,theme,catalog);context['task']=task
    write_json(dest/'context.json',context);schema=task_schema(task);write_json(dest/'schema.json',schema)
    try:
        output=generate(read_json(provider_path),REVISION_SYSTEM if task=='revise' else SYSTEM,context,schema,dest/'provider')
        result=validate_output(task,output,spec,seed,catalog)
        if task=='plan':
            prepared=prepare_plan(spec,result,theme,catalog)
            if prepared['gaps']:
                write_json(dest/'validation.json',dict(status='needs_materials',gaps=prepared['gaps']))
                return dict(status='needs_materials',output=str(dest/'provider/output.json'),report=str(dest/'validation.json'))
        write_json(dest/'validated.json',result);write_json(dest/'validation.json',dict(status='validated',task=task,projectSha256=sha256(root/'project.json')))
        return dict(status='validated',task=task,output=str(dest/'validated.json'),report=str(dest/'validation.json'))
    except (ValueError,OSError) as exc:
        write_json(dest/'validation.json',dict(status='failed',task=task,error=str(exc)));raise


def run_pipeline(project,config,input_path=None,resume=None):
    root=Path(project).resolve();load_project(root)
    if bool(input_path)==bool(resume):raise ValueError('Supply either --input or --resume')
    if resume:
        if Path(resume).name!=resume or resume in ('.','..'):raise ValueError('Invalid pipeline run ID')
        dest=root/'runs'/resume;state=read_json(dest/'run.json')
        if state['projectPath']!=str(root):raise ValueError('Run belongs to another project')
    else:
        file=Path(input_path).resolve();input=PipelineInput.model_validate(read_json(file));runid=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+uuid.uuid4().hex[:8]
        dest=root/'runs'/runid;dest.mkdir(parents=True)
        def freeze(path,name):
            source=(file.parent/path).resolve();out=dest/name;out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(source.read_bytes());return name
        raw=input.model_dump(mode='json');raw['seedPlan']=freeze(input.seedPlan,'seed-plan.json')
        raw['provider']=freeze(input.provider,'provider.json') if input.provider else None
        raw['theme']=freeze(input.theme,'theme.json') if input.theme else 'theme.json'
        raw['layouts']=freeze(input.layouts,'layouts.json') if input.layouts else 'layouts.json'
        if not input.theme:write_json(dest/'theme.json',read_json(APP/'themes/research-editorial.json'))
        if not input.layouts:write_json(dest/'layouts.json',read_json(APP/'layouts/research-editorial.json'))
        for number,item in enumerate(raw['imports']):
            for key in ('file','selection','xparseJson','providerPdf'):
                if item[key]:item[key]=freeze(item[key],f'imports/{number}/{key}{Path(item[key]).suffix}')
        write_json(dest/'pipeline-input.json',raw)
        write_json(dest/'project.initial.json',read_json(root/'project.json'))
        state=dict(schemaVersion=1,runId=runid,projectPath=str(root),status='running',startedAt=now(),stages={},
            expectedProjectSha256=sha256(root/'project.json'),inputs={p.relative_to(dest).as_posix():sha256(p) for p in dest.rglob('*') if p.is_file()})
        write_json(dest/'run.json',state)
    def save():write_json(dest/'run.json',state)
    def stage(name,inputs,action):
        signature=fingerprint(inputs);previous=state['stages'].get(name)
        if previous and previous['status']=='completed' and previous['inputSha256']==signature:
            if all(sha256(contained(root,path))==value for path,value in previous['files'].items()):
                previous['reuseCount']=previous.get('reuseCount',0)+1;save();return previous['result']
            # An output changed; do not silently repair evidence by making another paid call.
            raise ValueError('Stage artifact changed; start a new run or restore its saved bytes: '+name)
        record=dict(status='running',inputSha256=signature,startedAt=now(),attempts=(previous or {}).get('attempts',0)+1)
        state['stages'][name]=record;state['activeStage']=name;save();start=time.perf_counter()
        folder=dest/'stages'/name/f"attempt-{record['attempts']:02d}";folder.mkdir(parents=True)
        try:
            project_before=sha256(root/'project.json')
            result,files=action(folder)
            if name!='plan' and not name.startswith('ingest-') and sha256(root/'project.json')!=project_before:
                raise ValueError('Project changed while stage was running: '+name)
            record.update(status='completed',result=result,files={Path(p).resolve().relative_to(root).as_posix():sha256(p) for p in files})
            state['expectedProjectSha256']=sha256(root/'project.json')
            return result
        except (ValueError,OSError,subprocess.SubprocessError) as exc:
            record.update(status='failed',error=str(exc));raise
        finally:
            record.update(finishedAt=now(),elapsedSeconds=time.perf_counter()-start)
            write_json(folder/'stage.json',record);save()
    try:
        for name,value in state['inputs'].items():
            if sha256(dest/name)!=value:raise ValueError('Frozen run input changed: '+name)
        if sha256(root/'project.json')!=state['expectedProjectSha256']:raise ValueError('Project changed outside this run; create a new run from the current project')
        input=PipelineInput.model_validate(read_json(dest/'pipeline-input.json'));theme=read_json(dest/input.theme);catalog=read_json(dest/input.layouts)
        state.update(status='running',error=None);save()
        for item in input.imports:
            def ingest(folder,item=item):
                spec=read_json(root/'project.json');existing=next((s for s in spec['sources'] if s['sourceId']==item.sourceId),None)
                if existing:
                    if existing['sha256']!=sha256(dest/item.file) or existing['origin']!=item.origin:raise ValueError('Import source ID already used with different content/origin: '+item.sourceId)
                    raise ValueError('Import source already exists; omit it from a new run: '+item.sourceId)
                result=ingest_project(root,dest/item.file,item.sourceId,item.origin,*[dest/v if v else None for v in (item.selection,item.xparseJson,item.providerPdf)])
                if result['status']!='parsed':raise ValueError('Import needs attention: '+result['status'])
                output=folder/'result.json';write_json(output,result);return result,[output,Path(result['report'])]
            stage('ingest-'+item.sourceId,item.model_dump(mode='json'),ingest)
        spec=load_project(root).model_dump(mode='json');resources=resource_hashes(root,spec)
        # Freeze the model context before plan publishes a new revision.
        context_file=dest/'model-context-project.json'
        if not context_file.exists():write_json(context_file,spec);state['contextSha256']=sha256(context_file);save()
        if sha256(context_file)!=state['contextSha256']:raise ValueError('Model context changed')
        source_spec=read_json(context_file);seed=read_json(dest/input.seedPlan)
        model_resources=resource_hashes(root,source_spec)
        preflight=prepare_plan(source_spec,seed,theme,catalog)
        if preflight['gaps']:raise ValueError('Reviewed seed still has required gaps; resolve before model planning')
        def model(folder):
            context=context_for(source_spec,seed,input.instruction,theme,catalog)
            write_json(folder/'context.json',context);write_json(folder/'schema.json',task_schema('plan'))
            if not input.provider:raise ValueError('Model provider is not configured; add provider JSON and start a new run')
            output=generate(read_json(dest/input.provider),SYSTEM,context,task_schema('plan'),folder/'provider')
            output=validate_output('plan',output,source_spec,seed);prepared=prepare_plan(source_spec,output,theme,catalog)
            write_json(folder/'validation.json',dict(gaps=prepared['gaps']))
            if prepared['gaps']:raise ValueError('Model plan needs materials; see '+str(folder/'validation.json'))
            write_json(folder/'validated.json',output)
            return dict(output=str((folder/'validated.json').relative_to(dest))),[p for p in folder.rglob('*') if p.is_file()]
        model_result=stage('model',dict(context=state['contextSha256'],resources=model_resources,seed=sha256(dest/input.seedPlan),instruction=input.instruction,
            provider=read_json(dest/input.provider) if input.provider else None,theme=theme,catalog=catalog,
            system=SYSTEM,schema=task_schema('plan')),model)
        # Adapter implementation changes must not force another paid request.
        cached_output=read_json(dest/model_result['output'])
        validate_output('plan',cached_output,source_spec,seed)
        if prepare_plan(source_spec,cached_output,theme,catalog)['gaps']:raise ValueError('Saved model plan now needs materials')
        stop=input.stopAfter
        if stop=='model':state['status']='completed';return dict(status='completed',runId=dest.name,stage='model',run=str(dest/'run.json'))
        def plan(folder):
            result=plan_project(root,dest/model_result['output'],dest/input.theme,dest/input.layouts)
            if result['status']!='planned':raise ValueError('Plan needs attention: '+result['status'])
            receipt=Path(result['receipt']);return result,[receipt,*[receipt.parent/name for name in read_json(receipt)['files']]]
        plan_result=stage('plan',dict(output=sha256(dest/model_result['output']),theme=theme,catalog=catalog,
            code={p.name:sha256(p) for p in [*sorted((APP/'src/pptflow/planning').glob('*.py')),APP/'src/pptflow/layouts.py']}),plan)
        if stop=='plan':state['status']='completed';return dict(status='completed',runId=dest.name,stage='plan',run=str(dest/'run.json'))
        def build(folder):
            result=build_project(root,config);b=root/'builds'/result['buildId'];meta=read_json(b/'build.json')
            return result,[b/'deck.pptx',b/'project.json',b/'resources.json',b/'object-map.json',*[b/item['path'] for item in read_json(b/'resources.json')]]
        built=stage('build',dict(project=sha256(root/'project.json'),resources=resource_hashes(root,read_json(root/'project.json')),runtime=config,
            code={p.relative_to(APP).as_posix():sha256(p) for p in [APP/'src/pptflow/compiler.py',*sorted((APP/'node/compiler').glob('*.cjs'))]}),build)
        b=root/'builds'/built['buildId'];result=dict(runId=dest.name,buildId=b.name,run=str(dest/'run.json'),pptx=str(b/'deck.pptx'))
        if stop=='build':state['status']='completed';return dict(status='completed',**result)
        def preview(folder):
            value=preview_project(root,config,b.name);return value,[b/'preview/index.html',b/'preview/preview.json']
        stage('preview',dict(pptx=sha256(b/'deck.pptx'),code={p.name:sha256(p) for p in [APP/'src/pptflow/preview.py',*sorted((APP/'node/preview').glob('viewer.*')),APP/'node/preview/build.cjs']}),preview)
        if stop=='preview':state['status']='completed';return dict(status='completed',**result)
        def render(folder):
            value=render_project(root,config,b.name,input.editProbe);r=Path(value['render']);report=r/'office-result.json'
            return value,[report,*[r/x['file'] for x in read_json(report)['artifacts']]]
        rendered=stage('render',dict(pptx=sha256(b/'deck.pptx'),editProbe=input.editProbe,runtime=config,renderer=sha256(APP/'scripts/render-office.ps1')),render)
        if stop=='render':state['status']='completed';return dict(status='completed',**result)
        review_path=b/'visual-review.json';report=Path(rendered['render'])/'office-result.json'
        def audit(folder):
            value=audit_project(root,b.name)
            if value['errors']:raise ValueError('Audit failed: '+'; '.join(value['errors']))
            return dict(status=value['status'],buildId=b.name),[b/'review.json']
        audited=stage('audit',dict(pptx=sha256(b/'deck.pptx'),office=sha256(report),visual=sha256(review_path) if review_path.exists() else None,
            auditor=sha256(APP/'src/pptflow/audit/__init__.py')),audit)
        state['status']='completed' if audited['status']=='passed' else audited['status'];return dict(status=state['status'],**result)
    except (ValueError,OSError,subprocess.SubprocessError) as exc:
        state.update(status='failed',error=str(exc));return dict(status='failed',runId=dest.name,error=str(exc),run=str(dest/'run.json'))
    finally:
        state['updatedAt']=now();save()
        with project_lock(root):
            manifest=read_json(root/'manifest.json');manifest['lastRun']=dest.name;write_json(root/'manifest.json',manifest)
