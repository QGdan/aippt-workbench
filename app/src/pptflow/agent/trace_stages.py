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
    entries={};current=stage_id((methods or {}).get('stageId',{'upload':'planning','outline-create':'planning','outline-chat':'planning','outline-save':'planning','render':'delivery','build':'delivery','office-import':'delivery','template-analyze':'design'}.get(run['action'],'production')))
    for event in events:
        value=json.loads(event['payload']);progress=value.get('progress',{})
        if progress.get('stageId'):current=stage_id(progress['stageId'])
        if event['type']=='step.started':
            name=value['activeStep']
            if name.endswith((':decision',':observation')):continue
            entry=entries.setdefault(name,dict(id=name,title=value.get('stage',name),stageId=action_stages.get(name) or (step_stage(name,current) if run['action']=='agent' else current),startedAt=event['created']))
            entry.pop('failure',None)
            entry['lastStartedAt']=event['created']
        elif event['type']=='step.completed' and value.get('completedStep') in entries:
            entry=entries[value['completedStep']];entry['finishedAt']=event['created']
            entry['seconds']=max(0,round((datetime.fromisoformat(event['created'])-datetime.fromisoformat(entry['lastStartedAt'])).total_seconds(),1))
        elif event['type']=='tool.failed':
            name=progress['toolStep'];entry=entries.setdefault(name,dict(id=name,title=progress['tool'],tool=progress['tool'],stageId=stage_id(progress['stageId']),startedAt=event['created']))
            entry.update(finishedAt=event['created'],failure=progress['toolError'])
            entry.setdefault('failures',[]).append(dict(at=event['created'],message=progress['toolError']))
    for name,entry in entries.items():
        result,files=receipts.get(name,({},{}))
        page=next((p for p in (metadata.get('outlineSnapshot') or {}).get('outline',{}).get('pages',[]) if name.endswith(p['slideId'])),None)
        entry.update(status='error' if entry.get('failure') else (('error' if result.get('status') in ('tool_error','blocked','incomplete_deck') else 'attention' if result.get('status') in ('needs_attention','repair_skipped') else 'completed') if name in receipts else 'running' if run['status']=='running' else 'interrupted'),
            outcome=entry.get('failure') or result.get('message') or result.get('summary') or result.get('status'),fileCount=len(files),slideId=result.get('slideId') or (page or {}).get('slideId'),pageTitle=(page or {}).get('title'))
        entry['resultStatus']=result.get('status');entry['officeAction']=result.get('officeAction')
        stages[entry['stageId']]['steps'].append(entry)
    for action in actions:
        key=stage_id(action.get('stageId'))
        if key in stages:stages[key]['invocations'].append({k:action.get(k) for k in ('step','skillRef','skillTitle','tool','toolTitle','status','message','reason')})
    for stage in stages.values():
        active=stage['steps'];states={s['status'] for s in active}
        stage['status']='error' if 'error' in states else 'attention' if 'attention' in states else 'running' if 'running' in states else 'interrupted' if 'interrupted' in states else 'completed' if active or stage['invocations'] else 'not_run'
        stage['seconds']=round(sum(s.get('seconds',0) for s in active if not any(t['id'].startswith(s['id']+':') for t in active if t is not s)),1)
    final=run.get('result') or {}
    if run['status']=='completed' and final.get('polishStatus')=='polished' and final.get('remainingIssues')==0 and stages['refinement']['steps']:
        stages['refinement']['status']='completed'
    if run['status']=='completed' and final.get('qualityCurrent') and final.get('quality',{}).get('status')=='passed' and stages['delivery']['steps']:
        stages['delivery']['status']='completed'
    if run['status']=='completed' and final.get('driver')=='codex' and final.get('quality',{}).get('status')=='passed':
        for stage in stages.values():
            historical=sum(s['status'] in ('error','attention','interrupted') for s in stage['steps'])
            if historical:stage.update(status='completed_with_history',historicalIssues=historical)
    return list(stages.values())
