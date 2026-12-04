"""Stage views from actual receipts; configured methods are not skill invocations."""
import json,re
from datetime import datetime

NAMES={'planning':'资料与大纲','design':'整体设计','production':'页面制作','refinement':'精修返修','delivery':'交付与导出'}


def stage_id(value):
    return {'intake':'planning','outline':'planning','outline-refine':'planning','draft':'production','composition':'production',
        'visual':'design','polish':'refinement','repair':'refinement','review':'refinement','refine':'refinement',
        'deliver':'delivery','office':'delivery','check':'delivery','template-index':'design'}.get(value,value)


def step_stage(name,fallback):
    if re.fullmatch(r'codex:tool-[^:]+',name):return stage_id(fallback)
    if re.search(r'outline|materials|source-read',name):return 'planning'
    if re.search(r'direction|art-direct',name):return 'design'
    if re.search(r'(?<![a-z])review|repair|vision|polish|upstream-render|native-template-[12]',name):return 'refinement'
    if re.search(r'export|office|preview|build',name):return 'delivery'
    if re.search(r'page-|compose|author|publish|native-template-page',name):return 'production'
    return stage_id(fallback) if stage_id(fallback) in NAMES else 'production'


def stage_trace(store,root,run,metadata,actions=()):
    with store.connection() as db:
        events=db.execute('SELECT type,payload,created FROM events WHERE run_id=? ORDER BY seq',(run['id'],)).fetchall()
        rows=db.execute('SELECT name,result,files FROM steps WHERE run_id=?',(run['id'],)).fetchall()
    receipts={r['name']:(json.loads(r['result']),json.loads(r['files'])) for r in rows}
    bundle=metadata.get('skillBundle',{});methods=metadata.get('stageMethods')
    skills={f"{s['skillId']}@{s['revision']}":s['title'] for s in bundle.get('skills',[])}
    instructions={f"{s['skillId']}@{s['revision']}":s['instructions'] for s in bundle.get('skills',[])}
    configured={stage_id(s['stageId']):s['skills'] for s in bundle.get('workflow',{}).get('stages',[])}
    if methods:
        configured[stage_id(methods['stageId'])]=[s['ref'] for s in methods['skills']]
        skills.update({s['ref']:s['title'] for s in methods['skills']})
        instructions.update({s['ref']:s.get('instructions','') for s in methods['skills']})
    stages={k:dict(id=k,title=v,steps=[],invocations=[],configuredSkills=[dict(ref=r,title=skills.get(r,r),instructions=instructions.get(r,'')) for r in configured.get(k,[])]) for k,v in NAMES.items()}
    action_stages={a['step']:stage_id(a.get('stageId')) for a in actions if stage_id(a.get('stageId')) in NAMES}
    action_tools={a['step']:a['tool'] for a in actions if a.get('tool')}
    entries={};current=stage_id((methods or {}).get('stageId',{'upload':'planning','outline-create':'planning','outline-chat':'planning','outline-save':'planning','render':'delivery','build':'delivery','office-import':'delivery','template-analyze':'design'}.get(run['action'],'production')))
    active_name=None;tool_times={}
    for event in events:
        value=json.loads(event['payload']);progress=value.get('progress',{})
        if progress.get('stageId'):current=stage_id(progress['stageId'])
        if event['type']=='tool.returned' and progress.get('operationId'):tool_times[progress['operationId']]=progress
        if event['type']=='step.started':
            name=value['activeStep']
            if name.endswith((':decision',':observation')):continue
            entry=entries.setdefault(name,dict(id=name,title=value.get('stage',name),stageId=action_stages.get(name) or (step_stage(name,current) if run['action']=='agent' else current),startedAt=event['created']))
            entry.pop('failure',None)
            entry.pop('finishedAt',None);entry.pop('seconds',None)
            entry['inFlight']=True
            entry['lastStartedAt']=event['created']
            active_name=name
        elif event['type']=='step.completed' and value.get('completedStep') in entries:
            entry=entries[value['completedStep']];entry['finishedAt']=event['created'];entry['inFlight']=False
            entry['seconds']=max(0,round((datetime.fromisoformat(event['created'])-datetime.fromisoformat(entry['lastStartedAt'])).total_seconds(),1))
            if active_name==entry['id']:active_name=None
        elif event['type']=='run.failed' and active_name in entries:
            entry=entries[active_name];message=(value.get('error') or {}).get('hint') or '任务在当前步骤失败'
            entry.update(finishedAt=event['created'],failure=message,inFlight=False)
            entry.setdefault('failures',[]).append(dict(at=event['created'],message=message))
        elif event['type']=='tool.failed':
            name=progress['toolStep'];entry=entries.setdefault(name,dict(id=name,title=progress['tool'],tool=progress['tool'],stageId=stage_id(progress['stageId']),startedAt=event['created']))
            entry.update(finishedAt=event['created'],failure=progress['toolError'],inFlight=False)
            entry.setdefault('failures',[]).append(dict(at=event['created'],message=progress['toolError']))
    for name,entry in entries.items():
        result,files=receipts.get(name,({},{}))
        page=next((p for p in (metadata.get('outlineSnapshot') or {}).get('outline',{}).get('pages',[]) if name.endswith(p['slideId'])),None)
        entry.update(status='error' if entry.get('failure') else ('running' if run['status']=='running' else 'interrupted') if entry.get('inFlight') else (('error' if result.get('status') in ('tool_error','blocked','incomplete_deck') else 'attention' if result.get('status') in ('needs_attention','repair_skipped') or result.get('artifactStatus') in ('needs_attention','failed','pending') else 'completed') if name in receipts else 'running' if run['status']=='running' else 'interrupted'),
            outcome=entry.get('failure') or result.get('message') or result.get('summary') or result.get('status'),fileCount=len(files),slideId=result.get('slideId') or (page or {}).get('slideId'),pageTitle=(page or {}).get('title'))
        entry['resultStatus']=result.get('status');entry['officeAction']=result.get('officeAction')
        entry['callStatus']=result.get('callStatus');entry['artifactStatus']=result.get('artifactStatus')
        if result.get('service'):entry['service']=result['service']
        if action_tools.get(name) or result.get('tool'):entry['tool']=action_tools.get(name) or result['tool']
        stages[entry['stageId']]['steps'].append(entry)
    # Direct tools may return without an internal ctx.step (e.g. read_slide).
    # Keep the actual invocation separate from its internal implementation steps.
    for index,action in enumerate(actions):
        if action.get('tool') in ('finish','ask_user') or action['step'] in entries:continue
        ident=action['step'];children=[e for name,e in entries.items() if name.startswith(ident+':')]
        key=stage_id(action.get('stageId'))
        if key not in stages:
            child_stages={e['stageId'] for e in children};key=next(iter(child_stages)) if len(child_stages)==1 else 'unassigned'
        if key not in stages:stages[key]=dict(id=key,title='未归属调用',steps=[],invocations=[],configuredSkills=[])
        result,files=receipts.get(ident+':observation',({},{}))
        starts=[e['startedAt'] for e in children if e.get('startedAt')];ends=[e['finishedAt'] for e in children if e.get('finishedAt')]
        entry=dict(id=ident,title=action.get('toolTitle') or action['tool'],tool=action['tool'],kind='tool_call',stageId=key,
            status=action.get('status','interrupted'),outcome=action.get('message') or result.get('message') or result.get('status'),
            fileCount=len(files),slideId=action.get('slideId'),callOrder=index,startedAt=min(starts) if starts else None,
            finishedAt=max(ends) if ends else None,timingSource='recorded_children' if starts else 'not_recorded',
            resultStatus=result.get('status'),callStatus=action.get('callStatus'),artifactStatus=action.get('artifactStatus'))
        entry['seconds']=max(0,round((datetime.fromisoformat(entry['finishedAt'])-datetime.fromisoformat(entry['startedAt'])).total_seconds(),1)) if entry['startedAt'] and entry['finishedAt'] else None
        if ident in tool_times:
            timing=tool_times[ident];entry.update(startedAt=timing['startedAt'],finishedAt=timing['finishedAt'],seconds=timing['seconds'],timingSource='tool_execution_event')
        entries[ident]=entry;stages[key]['steps'].append(entry)
        for child in children:child.update(parentStepId=ident,callOrder=index,kind='internal_step')
    for entry in entries.values():
        if any(a['step']==entry['id'] for a in actions):entry['kind']='tool_call'
        entry.setdefault('kind','tool_call' if entry.get('tool') else 'recorded_step')
        if not entry.get('parentStepId'):
            parents=[a['step'] for a in actions if entry['id'].startswith(a['step']+':') and a['step'] in entries]
            if parents:entry.update(parentStepId=max(parents,key=len),kind='internal_step')
    for action in actions:
        key=stage_id(action.get('stageId'))
        if key in stages:stages[key]['invocations'].append({k:action.get(k) for k in ('step','skillRef','skillTitle','tool','toolTitle','status','message','reason','callStatus','artifactStatus')})
    for stage in stages.values():
        active=stage['steps'];states={s['status'] for s in active}
        stage['status']='error' if 'error' in states else 'attention' if 'attention' in states else 'running' if 'running' in states else 'interrupted' if 'interrupted' in states else 'completed' if active or stage['invocations'] else 'not_run'
        prior_failures=sum(len(s.get('failures',[])) for s in active)
        if stage['status']=='completed' and prior_failures:stage.update(status='completed_with_history',historicalIssues=prior_failures)
        stage['seconds']=round(sum((s.get('seconds') or 0) for s in active if not any(t['id'].startswith(s['id']+':') for t in active if t is not s)),1)
    final=run.get('result') or {}
    if run['status']=='completed' and final.get('polishStatus')=='polished' and final.get('remainingIssues')==0 and stages['refinement']['steps'] and stages['refinement']['status'] not in ('error','attention','running','interrupted'):
        stages['refinement']['status']='completed'
    if run['status']=='completed' and final.get('qualityCurrent') and final.get('quality',{}).get('status')=='passed' and stages['delivery']['steps'] and stages['delivery']['status'] not in ('error','attention','running','interrupted'):
        stages['delivery']['status']='completed'
    return list(stages.values())
