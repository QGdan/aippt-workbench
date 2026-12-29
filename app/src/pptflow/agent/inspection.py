"""Read-only workflow discovery and task traces for the visual workbench."""
import json,re

from .routes import PRESENTATION_REVISION
from .skills import SkillBundle, WORKFLOWS, load_bundle
from .models import pending_question
from .store import project_key
from .conversation import ConversationContext
from ..runtime import read_json, sha256


def skill_detail(ref):
    from .skills import SKILLS,SkillSpec
    from pathlib import Path
    source=SKILLS.get(ref)
    if source is None:raise ValueError('未注册的Skill')
    skill=source if isinstance(source,SkillSpec) else SkillSpec.model_validate({**read_json(source/'skill.json'),'instructions':(source/'SKILL.md').read_text(encoding='utf-8-sig')})
    method=read_json(source/'method.json') if isinstance(source,Path) and (source/'method.json').is_file() else {}
    origin=read_json(source/'provenance.json') if isinstance(source,Path) and (source/'provenance.json').is_file() else {}
    return dict(ref=ref,title=skill.title,**({'boundary':skill.boundary.model_dump()} if skill.boundary else {}),instructions=skill.instructions,tools=skill.tools,mcpTools=skill.mcpTools,method=method,provenance=origin,
        entry=('app/agent-skills/'+source.name+'/SKILL.md') if isinstance(source,Path) else 'external-registry')

TOOL_TITLES = dict(review_slide='页面视觉意见',read_conversation='读取此前要求与问答',read_slide='读取页面', create_deck='制作整稿', revise_slide='修改页面',
                   build_preview='编译与预览', inspect_build='结构检查', render_office='PDF 与 Office 导出',generate_image='生成与放置插图', finish='确认交付', ask_user='补充信息')
TOOL_TITLES.update(read_materials='理解上传资料',generate_outline='生成大纲',revise_outline='聊天修改大纲',save_outline='保存大纲')


def workflow_summary(bundle):
    bundle = SkillBundle.model_validate(bundle)
    skills = {s.ref: s for s in bundle.skills}
    return dict(ref=bundle.workflow.ref, title=bundle.workflow.title, revision=bundle.workflow.revision,
        guidance=bundle.workflow.guidance, stages=[dict(stageId=stage.stageId, goal=stage.goal,
            skills=[dict(ref=ref, title=skills[ref].title, description=skills[ref].description,
                         **({'boundary':skills[ref].boundary.model_dump(),'mcpTools':skills[ref].mcpTools} if skills[ref].boundary else {}),
                         tools=[dict(name=name, title=TOOL_TITLES[name]) for name in skills[ref].tools])
                    for ref in stage.skills]) for stage in bundle.workflow.stages])


def saved_workflow_summary(bundle):
    """Keep malformed frozen records readable without inventing missing methods."""
    try:return workflow_summary(bundle),None
    except ValueError:
        workflow=bundle.get('workflow') or {};known={f"{s.get('skillId')}@{s.get('revision')}":s for s in bundle.get('skills',[])}
        stages=[]
        for stage in workflow.get('stages',[]):
            rows=[]
            for ref in stage.get('skills',[]):
                value=known.get(ref)
                rows.append(dict(ref=ref,title=value.get('title',ref) if value else '方法快照缺失',description=value.get('description','') if value else '',tools=[],missing=value is None))
            stages.append(dict(stageId=stage.get('stageId'),goal=stage.get('goal',''),skills=rows))
        return dict(ref=f"{workflow.get('workflowId')}@{workflow.get('revision')}",title=workflow.get('title','已保存工作流'),revision=workflow.get('revision'),guidance=workflow.get('guidance',''),stages=stages),'冻结工作流引用的方法快照不完整；缺失项未补造。'


def registered_workflows():
    bundles = [load_bundle(ref) for ref in WORKFLOWS]
    latest = {}
    for bundle in bundles:
        prior = latest.get(bundle.workflow.workflowId)
        if prior is None or bundle.workflow.revision > prior.workflow.revision:
            latest[bundle.workflow.workflowId] = bundle
    return [workflow_summary(latest[key]) for key in sorted(latest)]


def collect_build_receipts(actions,token,builds):
    """Keep the latest saved check per build and the exact producing receipt."""
    saved={}
    for action in actions:
        ident=action.get('buildId');quality=action.get('quality')
        if not ident or not isinstance(quality,dict):continue
        previous=saved.pop(ident,{})
        saved[ident]=dict(buildId=ident,stepId=action['step'],producingStepId=(action['step'] if action.get('tool') in ('ppt_publish','build_preview','render_office') else previous.get('producingStepId')),officeReport=action.get('officeReport') or previous.get('officeReport'),quality=quality,current=quality.get('projectToken')==token and ident==(builds[-1] if builds else None))
    return list(saved.values())


def reconcile_publication_receipts(receipts,publication):
    """A check receipt cannot make an unpublished or unverifiable build current."""
    for receipt in receipts:
        if publication.get('status')=='unpublished':receipt['current']=False
        elif receipt['buildId']==publication.get('buildId'):
            if publication.get('current') is False:receipt['current']=False
            elif publication.get('current') is None:receipt['current']=None


def failed_office_attempts(root,actions):
    """Read only Office reports explicitly named by failed publish receipts."""
    from pathlib import Path
    root=Path(root).resolve();attempts=[]
    for action in actions:
        message=action.get('message') or ''
        if action.get('tool')!='ppt_publish' or action.get('status')!='error' or 'see ' not in message:continue
        log=Path(message.rsplit('see ',1)[1]).resolve()
        if not log.is_relative_to(root/'builds') or log.name!='command.log':continue
        report=log.with_name('office-result.json')
        if not report.is_file():continue
        value=read_json(report)
        if value.get('status')!='failed':continue
        parts=report.relative_to(root).parts
        if len(parts)!=5 or parts[2]!='render':continue
        attempts.append(dict(buildId=parts[1],stepId=action['step'],status='failed',error=value.get('error'),report=str(report.relative_to(root)).replace('\\','/')))
    return attempts


def codex_tool_order(path):
    match=re.match(r'^(\d+)',path.parent.name)
    return (0,int(match.group(1)),path.parent.name) if match else (1,0,path.parent.name)


def task_trace(store, root, run_id):
    run = store.get(root, run_id)
    trace = dict(runId=run_id, revision=run['revision'], status=run['status'], goal=run.get('goal'),createdAt=run['createdAt'],updatedAt=run['updatedAt'],
                 action=run['action'],expectedToken=run['expectedToken'],
                 workflow=None, actions=[], controlRequested=run.get('controlRequested'), pausedFrom=run.get('pausedFrom'),
                 error=run.get('error'),pendingQuestion=pending_question(run), result=run.get('result'),
                 buildId=(run.get('result') or {}).get('buildId'))
    trace.update(officeReport=(run.get('result') or {}).get('officeReport'),parentRunId=run.get('parentRunId'),rootRunId=run.get('rootRunId') or (run_id if run['action']=='agent' else None),
                 roundNumber=run.get('roundNumber',1),canFollowup=run['action']=='agent' and run['status']=='completed',
                 conversation=None,followups=[])
    metadata,_=store.request(root,run_id)
    if run['status']!='running':
        with store.connection() as db:
            terminal=db.execute("SELECT created FROM events WHERE run_id=? AND json_extract(payload,'$.status')=? ORDER BY seq DESC LIMIT 1",(run_id,run['status'])).fetchone()
        trace['finishedAt']=terminal['created'] if terminal else run['updatedAt']
    outline=(metadata.get('outlineSnapshot') or {}).get('outline',{})
    trace['inputSummary']=dict(filename=metadata.get('filename'),model=(metadata.get('model') or {}).get('model'),outlineTitle=outline.get('title'),outlinePages=len(outline.get('pages',[])),templates=[dict(id=p['id'],title=p['title'],revision=p['revision']) for p in metadata.get('templatePackages',[])])
    trace['executionRoute']=metadata.get('executionRoute')
    from pathlib import Path
    design=Path(root)/'ai-runs'/run_id/'codex/authoring/design.json'
    if not design.is_file():design=Path(root)/'ai-runs'/run_id/'upstream-studio/design.json'
    if design.is_file():
        value=read_json(design)
        trace['design']={k:value.get(k) for k in ('rationale','visualStyle','palette','typography','pages','templatePack')}
        trace['designSource']=design.relative_to(root).as_posix()
    if run['action'] != 'agent':
        metadata,_=store.request(root,run_id)
        if metadata.get('outlineOrder'):trace['outlineOrder']=metadata['outlineOrder']
        trace['stageMethods']={key:metadata['stageMethods'][key] for key in ('stageId','goal','workflowRef')} if metadata.get('stageMethods') else None
        if metadata.get('stageMethods'):
            trace['stageMethods']['skills']=[dict(ref=s['ref'],title=s['title']) for s in metadata['stageMethods']['skills']]
        from .progress import execution_state
        trace['execution']=execution_state(store,root,run_id)
        from .trace_stages import stage_trace
        trace['stageTrace']=stage_trace(store,root,run,metadata)
        from .usage import usage_summary
        from .trace_flow import execution_flow
        trace['usage']=usage_summary(store,run_id)
        trace['executionFlow']=execution_flow(trace,metadata)
        from .trace_flow import method_trace
        trace['methodTrace']=method_trace(root,run_id,metadata,store=store)
        result=run.get('result') or {}
        if result.get('officeReport') or (result.get('status')=='rendered' and result.get('render')):
            from .trace_flow import office_evidence,receipt_office_report
            try:trace['officeReport']=receipt_office_report(root,result)
            except (ValueError,OSError,KeyError):trace['officeReport']=None
            trace['visualEvidence']=office_evidence(root,run,{})
        if trace.get('buildId') and (run.get('result') or {}).get('quality'):
            from ..compiler import find_build
            trace['exportQuality']=run['result']['quality']
            trace['exportQualityCurrent']=read_json(find_build(root,trace['buildId'])/'project.json')==read_json(Path(root)/'project.json')
        return trace
    metadata, data = store.request(root, run_id)
    polish_path=(run.get('result') or {}).get('polishReport')
    if not polish_path and run.get('result',{}).get('buildId'):
        from pathlib import Path
        for file in sorted((Path(root)/'ai-runs'/run_id).rglob('quality/polish-report.json')):
            report=read_json(file)
            if report['buildId']==run['result']['buildId'] and report['projectToken']==run['expectedToken']:polish_path=str(file.relative_to(root))
    if polish_path:
        from ..contracts import contained
        trace['polish']=read_json(contained(root,polish_path))
        from pathlib import Path
        history=[];changes={}
        for file in sorted((Path(root)/'ai-runs'/run_id).rglob('quality/polish-report.json')):
            report=read_json(file);history.append(dict(path=str(file.relative_to(root)),buildId=report['buildId'],status=report['status'],reviewedPages=report['reviewedPages'],repairedPages=report['repairedPages']))
            for change in report['changes']:changes[change.get('receipt') or (change['slideId'],change['round'])]=change
        trace['polishHistory']=history;trace['polishChanges']=list(changes.values())
        trace['polishTotals']=dict(reviewedPages=trace['polish']['reviewedPages'],repairedPages=len({c['slideId'] for c in changes.values()}),reports=len(history))
    request = json.loads(data)
    trace['driver']=request.get('driver','studio')
    trace['readOnly']=trace['driver']!='codex'
    trace['readOnlyReason']='原生 Agent 驱动已冻结，历史任务仅供查看' if trace['readOnly'] else None
    if trace['readOnly']:trace['canFollowup']=False
    trace['mode']=request.get('mode','improve')
    from .usage import usage_summary
    trace['usage']=usage_summary(store,run_id)
    for old,new in (('requestLimit','historicalRequestLimit'),('activeLimit','historicalActiveLimit'),('turnLimit','historicalTurnLimit')):
        if run.get(old) is not None:trace[new]=run[old]
    trace['activeSeconds']=run.get('activeSeconds',0)
    trace['memory']=store.step(root,run_id,'memory')
    trace['manualChangeCount']=len(metadata.get('manualChanges',[]))
    trace['goal'] = request['goal']
    if metadata.get('followupContext'):
        trace['conversation'] = ConversationContext.model_validate(metadata['followupContext']).model_dump(mode='json')
    if metadata.get('orchestration'):
        from .orchestration import public_orders
        trace['workOrders']=public_orders(Path(root)/'ai-runs'/run_id/'codex',trace['usage']['attempts'])
    if metadata.get('artDirection'):trace['artDirection']=metadata['artDirection']
    if metadata.get('skillBundle'):
        trace['workflow'],trace['workflowWarning'] = saved_workflow_summary(metadata['skillBundle'])
    skill_names = {s['ref']: s['title'] for stage in (trace['workflow'] or {}).get('stages', []) for s in stage['skills']}
    with store.connection() as db:
        rows = db.execute('SELECT name,result FROM steps WHERE run_id=? ORDER BY name', (run_id,)).fetchall()
        failed_rows=db.execute("SELECT payload FROM events WHERE run_id=? AND type='tool.failed' ORDER BY seq",(run_id,)).fetchall()
        children = db.execute("SELECT snapshot FROM runs WHERE project=? AND json_extract(snapshot,'$.parentRunId')=? ORDER BY created", (project_key(root),run_id)).fetchall()
    for child in children:
        value = json.loads(child['snapshot'])
        trace['followups'].append({key:value.get(key) for key in ('id','status','goal','roundNumber','message','updatedAt')})
    results = {row['name']: json.loads(row['result']) for row in rows}
    token = sha256(root/'project.json')
    builds = read_json(root/'manifest.json')['builds']
    for value in results.values():
        quality=value.get('quality',value)
        if isinstance(quality,dict) and isinstance(quality.get('checks'),list) and quality.get('buildId')==trace['buildId'] and quality.get('projectToken')==run['expectedToken']:
            trace['exportQuality']=quality
            trace['exportQualityCurrent']=quality['projectToken']==token and quality.get('buildId')==(builds[-1] if builds else None)
    for name, decision in sorted(results.items(), key=lambda item:(len(item[0]),item[0])):
        if not name.endswith(':decision'):
            continue
        turn = name.removesuffix(':decision')
        action = decision['action']
        command = action['action'] if action['tool'] == 'invoke_skill' else action
        observation = results.get(turn + ':observation')
        status = 'running' if run['status'] == 'running' else 'interrupted'
        message = '仅保存了调用决策，尚无执行结果收据'
        if observation is not None:
            outcome = observation.get('status')
            status = {'tool_error':'error', 'blocked':'blocked', 'read':'completed', 'planned':'completed',
                      'revised':'completed', 'generated':'completed','recalled':'completed',None:'completed'}.get(outcome, 'attention')
            if outcome in ('inspected','exported','visually_reviewed'):
                status='completed' if observation['quality']['status']=='passed' else 'attention'
            message = observation.get('message')
        elif command['tool'] == 'finish' and (run.get('result') or {}).get('status') == 'goal_completed':
            status, message = 'completed', command['summary']
        elif command['tool'] == 'ask_user':
            answer = results.get(turn+':answer')
            status = 'completed' if answer else 'waiting_input' if trace['pendingQuestion'] else run['status']
            message = command['question']
        trace['actions'].append(dict(step=turn, reason=decision['reason'], tool=command['tool'],
            toolTitle=TOOL_TITLES.get(command['tool'], command['tool']), slideId=command.get('slideId'),
            skillRef=action.get('skillRef'), skillTitle=skill_names.get(action.get('skillRef')),
            stageId=action.get('stageId'), status=status, message=message,
            quality=(observation or {}).get('quality'),
            image=(observation or {}).get('image'),
            vision=(observation or {}).get('vision'),
            officeReport=(observation or {}).get('officeReport'),buildId=(observation or {}).get('buildId'),
            qualityCurrent=(observation or {}).get('quality',{}).get('projectToken')==token and
                (observation or {}).get('quality',{}).get('buildId')==(builds[-1] if builds else None),
            answer=(results.get(turn+':answer') or {}).get('input',{}).get('answer')))
    if request.get('driver')=='codex':
        failures={v['progress']['toolStep']:v['progress'].get('toolError') for v in (json.loads(r['payload']) for r in failed_rows)}
        for file in sorted((Path(root)/'ai-runs'/run_id/'codex/tools').glob('*/input.json'),key=codex_tool_order):
            name='codex:tool-'+file.parent.name;value=results.get(name,{})
            call=read_json(file);arguments=call.get('arguments',{});command=call['name']
            from .trace_flow import CODEX_TOOLS
            info=CODEX_TOOLS.get(command,('production',command,''))
            trace['actions'].append(dict(step=name,tool=command,toolTitle=info[1],stageId=call.get('stageId') or (arguments.get('stageId') if command=='ppt_record_review' else info[0]),
                status=('error' if name in failures else 'running' if run['status']=='running' else 'interrupted') if name not in results else 'attention' if value.get('status')=='needs_attention' or value.get('artifactStatus') in ('needs_attention','failed','pending') else 'error' if value.get('status') in ('tool_error','blocked') else 'completed',
                callStatus=value.get('callStatus'),artifactStatus=value.get('artifactStatus'),
                slideId=arguments.get('slideId'),buildId=value.get('buildId'),officeReport=value.get('officeReport'),
                quality=value.get('quality') or (value if 'checks' in value else None),
                message=failures.get(name) or value.get('status') or ('结果收据已保存' if name in results else '仅保存了调用输入，尚无结果收据')))
    # A stopped run can still have published builds and their own saved checks.
    trace['officeFailures']=failed_office_attempts(root,trace['actions'])
    trace['receiptBuilds']=collect_build_receipts(trace['actions'],token,builds);trace['receiptFindings']=[]
    if trace['driver']=='codex':
        from .codex_tools import publication_current
        publication=publication_current(Path(root),Path(root)/'ai-runs'/run_id/'codex',metadata)
        reconcile_publication_receipts(trace['receiptBuilds'],publication)
        if (publication.get('current') is True and
                metadata.get('skillBundle',{}).get('workflow',{}).get('revision') in range(29,PRESENTATION_REVISION+1)):
            from .vision import review_pages
            folder=Path(root)/'ai-runs'/run_id/'codex'
            trace['independentPages']=[p for p,_,_ in review_pages(Path(root),folder,read_json(folder/'published.json'))]
    for saved in trace['receiptBuilds']:
        ident=saved['buildId'];quality=saved['quality'];current=saved['current']
        trace['receiptFindings'].extend(dict(stageId='delivery',stepId=saved['stepId'],buildId=ident,historical=not current,title=((i.get('slideId')+' ') if i.get('slideId') else '')+('文字越界' if i.get('code')=='office_text_overflow' else '文字框宽度' if i.get('code')=='office_tight_text_frame' else (i.get('elementId') or '交付检查')),message=i.get('message'),severity=i.get('severity'),source='本任务工具检查收据') for i in quality.get('issues',[]))
    if trace['receiptBuilds']:
        final_id=(run.get('result') or {}).get('buildId')
        saved=next((b for b in trace['receiptBuilds'] if b['buildId']==final_id),None)
        if saved is None:saved=next((b for b in reversed(trace['receiptBuilds']) if b.get('producingStepId')),None)
        if saved is None:saved=trace['receiptBuilds'][-1]
        trace['exportQuality']=saved['quality'];trace['buildId']=saved['buildId']
        trace['officeReport']=saved.get('officeReport');trace['exportQualityCurrent']=saved['current']
    from .progress import execution_state
    trace['execution']=execution_state(store,root,run_id)
    from .trace_stages import stage_trace
    trace['stageTrace']=stage_trace(store,root,run,metadata,trace['actions'])
    from .trace_flow import execution_flow,office_evidence
    trace['executionFlow']=execution_flow(trace,metadata)
    from .trace_flow import method_trace
    trace['methodTrace']=method_trace(root,run_id,metadata,trace['actions'],store=store)
    if trace['driver']=='codex':
        from .trace_flow import production_trace
        profile=production_trace(Path(root)/'ai-runs'/run_id/'codex',metadata)
        if profile:trace['productionTrace']=profile
        trace['visualEvidence']=office_evidence(root,run,results)
        inherited_preflight=Path(root)/'ai-runs'/run_id/'codex/inherited-preflight.json'
        if inherited_preflight.is_file():trace['inheritedPreflight']=read_json(inherited_preflight)
        trace['stageReviews']=[read_json(f) for f in sorted((Path(root)/'ai-runs'/run_id/'codex/reviews').glob('*.json'))]
        for review in trace['stageReviews']:
            review['stepId']=next((name for name,value in results.items() if value.get('status')=='review_saved' and value.get('stageId')==review['stageId'] and value.get('round')==review['round']),None)
            review['currentProject']=review.get('projectToken')==token
            if 'visualReadings' in review:
                review['currentProject']=bool(review['currentProject'] and (publication or {}).get('current')
                    and review.get('buildId')==trace.get('buildId') and review.get('officeReport')==trace.get('officeReport'))
            review['latestInStage']=review['round']==max(r['round'] for r in trace['stageReviews'] if r['stageId']==review['stageId'])
        for stage in trace['stageTrace']:stage['reviews']=[r for r in trace['stageReviews'] if r['stageId']==stage['id']]
        from .codex_tools import stable_hash
        trace['publicationCurrent']=publication
        if trace.get('exportQuality') is not None:
            trace['exportQualityCurrent']=False if publication.get('status')=='unpublished' else publication.get('current') if publication.get('buildId')==trace.get('buildId') else None
        if trace.get('design'):
            authoring=Path(root)/'ai-runs'/run_id/'codex/authoring'
            same=publication.get('current') is True
            check=next((v for v in reversed(trace['receiptBuilds']) if v['buildId']==publication.get('buildId') and v.get('current')),None)
            checked=bool(same and check and check.get('quality',{}).get('status')=='passed')
            for page in trace['design'].get('pages',[]):
                blueprint=page.get('blueprint') or {};revision=stable_hash(page) if blueprint and metadata.get('skillBundle',{}).get('workflow',{}).get('revision') in (18,19,20) else None
                folder=authoring/'pages'/page['slideId']
                files=[folder/'template.json',folder/'authored.json']
                saved=next((read_json(f) for f in files if f.is_file() and read_json(f).get('blueprintRevision')==revision),None)
                calls=[a for a in trace['actions'] if a.get('slideId')==page['slideId'] and a.get('tool') in ('ppt_write_page','ppt_fill_template_page')]
                page['evidence']={'blueprintRevision':revision,'called':bool(calls),'callSucceeded':any(a.get('status')=='completed' for a in calls),
                    'pageReady':bool(saved and revision),'sameVersionCheckPassed':checked if saved and revision else False,
                    'sameVersionBuild':same,'publicationStatus':publication['status'],'buildId':publication.get('buildId') if same else None}
    from .trace_flow import first_draft_style_evidence
    trace['styleEvidence']=first_draft_style_evidence(root,trace,metadata,request,results)
    return trace


def step_detail(store,root,run_id,step_id):
    """Read one saved operation; never execute or reconstruct a missing tool call."""
    import re
    from pathlib import Path
    from ..contracts import contained
    run=store.get(root,run_id)
    def saved_input(relative):
        return read_json(contained(root,relative)) if (Path(root)/relative).is_file() else None
    with store.connection() as db:
        row=db.execute('SELECT result,files FROM steps WHERE run_id=? AND name=?',(run_id,step_id)).fetchone()
        events=db.execute('SELECT type,payload,created FROM events WHERE run_id=? ORDER BY seq',(run_id,)).fetchall()
    value=dict(stepId=step_id,result=json.loads(row['result']) if row else None,
        files=[dict(path=name,sha256=hashed) for name,hashed in (json.loads(row['files']) if row else {}).items()],input=None,inputSource='not_recorded',parentCall=None,errors=[],events=[])
    if re.fullmatch(r'codex:tool-[A-Za-z0-9_.-]+',step_id):
        call=saved_input(f"ai-runs/{run_id}/codex/tools/{step_id.removeprefix('codex:tool-')}/input.json")
        if call is not None:value.update(input=call,inputSource='saved_tool_input')
    else:
        match=re.match(r'(turn-[0-9]+)(?::|$)',step_id)
        decision=store.step(root,run_id,match[1]+':decision') if match else None
        if decision and step_id==match[1]:
            value.update(input=decision.get('action'),inputSource='saved_agent_decision')
            if row is None:value['result']=store.step(root,run_id,match[1]+':observation')
            call=saved_input(f'ai-runs/{run_id}/{step_id}/tool-call.json')
            if call is not None:value.update(input=call,inputSource='saved_tool_input')
        elif decision:value['parentCall']=dict(stepId=match[1],input=decision.get('action'),source='saved_parent_decision')
    if value['parentCall'] is None:
        parent=re.match(r'(codex:tool-[A-Za-z0-9_.-]+):',step_id)
        if parent:
            call=saved_input(f"ai-runs/{run_id}/codex/tools/{parent[1].removeprefix('codex:tool-')}/input.json")
            if call is not None:value['parentCall']=dict(stepId=parent[1],input=call,source='saved_parent_tool_input')
    known=False;open_steps=[]
    for event in events:
        payload=json.loads(event['payload']);progress=payload.get('progress',{})
        name=payload.get('activeStep') if event['type']=='step.started' else payload.get('completedStep') if event['type']=='step.completed' else progress.get('toolStep') or progress.get('operationId')
        if event['type']=='step.started':open_steps.append(name)
        if event['type']=='run.failed' and open_steps and open_steps[-1]==step_id:
            value['errors'].append(dict(at=event['created'],message=(payload.get('error') or {}).get('hint') or '当前步骤失败'))
        if name==step_id:
            known=True;value['events'].append(dict(type=event['type'],at=event['created']))
            if event['type']=='tool.failed':value['errors'].append(dict(at=event['created'],message=progress.get('toolError')))
        if event['type']=='step.completed' and name in open_steps:open_steps.remove(name)
    if row is None and value['input'] is None and not known:
        raise ValueError('此步骤没有已保存的输入或结果收据')
    completed=[e['at'] for e in value['events'] if e['type']=='step.completed']
    started=[e['at'] for e in value['events'] if e['type']=='step.started']
    value['resultCurrent']=not started or bool(completed and completed[-1]>=started[-1])
    for failure in value['errors']:failure['historical']=bool(completed and completed[-1]>=failure['at'])
    value['executionEvidence']='result_receipt' if value['result'] is not None else 'failure_event' if value['errors'] else 'started_without_result' if known else 'input_only'
    value['runStatus']=run.get('status')
    return value
