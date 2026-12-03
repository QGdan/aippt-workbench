"""Read-only workflow discovery and task traces for the visual workbench."""
import json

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
    return dict(ref=ref,title=skill.title,instructions=skill.instructions,tools=skill.tools,method=method,provenance=origin,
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
                         tools=[dict(name=name, title=TOOL_TITLES[name]) for name in skills[ref].tools])
                    for ref in stage.skills]) for stage in bundle.workflow.stages])


def registered_workflows():
    bundles = [load_bundle(ref) for ref in WORKFLOWS]
    latest = {}
    for bundle in bundles:
        prior = latest.get(bundle.workflow.workflowId)
        if prior is None or bundle.workflow.revision > prior.workflow.revision:
            latest[bundle.workflow.workflowId] = bundle
    return [workflow_summary(latest[key]) for key in sorted(latest)]


def task_trace(store, root, run_id):
    run = store.get(root, run_id)
    trace = dict(runId=run_id, revision=run['revision'], status=run['status'], goal=None,createdAt=run['createdAt'],updatedAt=run['updatedAt'],
                 action=run['action'],expectedToken=run['expectedToken'],
                 workflow=None, actions=[], controlRequested=run.get('controlRequested'), pausedFrom=run.get('pausedFrom'),
                 error=run.get('error'),pendingQuestion=pending_question(run), result=run.get('result'),
                 turnLimit=run.get('turnLimit'), buildId=(run.get('result') or {}).get('buildId'))
    trace.update(officeReport=(run.get('result') or {}).get('officeReport'),parentRunId=run.get('parentRunId'),rootRunId=run.get('rootRunId') or (run_id if run['action']=='agent' else None),
                 roundNumber=run.get('roundNumber',1),canFollowup=run['action']=='agent' and run['status']=='completed',
                 conversation=None,followups=[])
    metadata,_=store.request(root,run_id)
    outline=(metadata.get('outlineSnapshot') or {}).get('outline',{})
    trace['inputSummary']=dict(filename=metadata.get('filename'),model=(metadata.get('model') or {}).get('model'),outlineTitle=outline.get('title'),outlinePages=len(outline.get('pages',[])),templates=[dict(id=p['id'],title=p['title'],revision=p['revision']) for p in metadata.get('templatePackages',[])])
    from pathlib import Path
    design=Path(root)/'ai-runs'/run_id/'codex/authoring/design.json'
    if not design.is_file():design=Path(root)/'ai-runs'/run_id/'upstream-studio/design.json'
    if design.is_file():
        value=read_json(design)
        trace['design']={k:value.get(k) for k in ('rationale','visualStyle','palette','typography','pages','templatePack')}
    if run['action'] != 'agent':
        metadata,_=store.request(root,run_id)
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
    trace['mode']=request.get('mode','improve')
    from .usage import usage_summary
    trace['usage']=usage_summary(store,run_id)
    trace['requestLimit']=run.get('requestLimit') or request.get('maxModelRequests',16)
    trace['activeLimit']=run.get('activeLimit') or request.get('maxActiveSeconds',1800)
    trace['activeSeconds']=run.get('activeSeconds',0)
    trace['memory']=store.step(root,run_id,'memory')
    trace['manualChangeCount']=len(metadata.get('manualChanges',[]))
    trace['goal'] = request['goal']
    trace['turnLimit'] = run.get('turnLimit') or request.get('maxTurns',8)
    if metadata.get('followupContext'):
        trace['conversation'] = ConversationContext.model_validate(metadata['followupContext']).model_dump(mode='json')
    if metadata.get('skillBundle'):
        trace['workflow'] = workflow_summary(metadata['skillBundle'])
    skill_names = {s['ref']: s['title'] for stage in (trace['workflow'] or {}).get('stages', []) for s in stage['skills']}
    with store.connection() as db:
        rows = db.execute('SELECT name,result FROM steps WHERE run_id=? ORDER BY name', (run_id,)).fetchall()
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
        status = 'running' if run['status'] == 'running' else run['status']
        message = None
        if observation:
            outcome = observation['status']
            status = {'tool_error':'error', 'blocked':'blocked', 'read':'completed', 'planned':'completed',
                      'revised':'completed', 'generated':'completed','recalled':'completed'}.get(outcome, 'attention')
            if outcome in ('inspected','exported','visually_reviewed'):
                status='completed' if observation['quality']['status']=='passed' else 'attention'
            message = observation.get('message')
        elif command['tool'] == 'finish' and (run.get('result') or {}).get('status') == 'goal_completed':
            status, message = 'completed', command['summary']
        elif command['tool'] == 'ask_user':
            answer = results.get(turn+':answer')
            status = 'completed' if answer else 'waiting_input' if trace['pendingQuestion'] else run['status']
            message = command['question']
        elif run['status'] != 'running':
            message = run.get('message')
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
        for name,value in sorted(results.items(),key=lambda item:(len(item[0]),item[0])):
            if not name.startswith('codex:tool-'):continue
            file=Path(root)/'ai-runs'/run_id/'codex/tools'/name.removeprefix('codex:tool-')/'input.json'
            if not file.is_file():continue
            call=read_json(file);arguments=call.get('arguments',{});command=call['name']
            from .trace_flow import CODEX_TOOLS
            info=CODEX_TOOLS.get(command,('production',command,''))
            trace['actions'].append(dict(step=name,tool=command,toolTitle=info[1],stageId=arguments.get('stageId') if command=='ppt_record_review' else info[0],
                status='attention' if value.get('status')=='needs_attention' else 'completed',
                slideId=arguments.get('slideId'),buildId=value.get('buildId'),officeReport=value.get('officeReport'),
                quality=value.get('quality') or (value if 'checks' in value else None),
                message=value.get('status') or ('实际页图已读取' if command=='ppt_view' else '工具结果已保存')))
    from .progress import execution_state
    trace['execution']=execution_state(store,root,run_id)
    from .trace_stages import stage_trace
    trace['stageTrace']=stage_trace(store,root,run,metadata,trace['actions'])
    from .trace_flow import execution_flow,office_evidence
    trace['executionFlow']=execution_flow(trace,metadata)
    if trace['driver']=='codex':
        trace['visualEvidence']=office_evidence(root,run,results)
        trace['stageReviews']=[read_json(f) for f in sorted((Path(root)/'ai-runs'/run_id/'codex/reviews').glob('*.json'))]
        for stage in trace['stageTrace']:stage['reviews']=[r for r in trace['stageReviews'] if r['stageId']==stage['id']]
    return trace
