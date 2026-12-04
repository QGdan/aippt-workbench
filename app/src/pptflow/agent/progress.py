"""Public execution facts derived from durable receipts and stream checkpoints."""
import json,time
from pathlib import Path
from ..runtime import read_json


def execution_state(store,root,run_id):
    run=store.get(root,run_id);metadata,data=store.request(root,run_id)
    with store.connection() as db:
        rows=db.execute('SELECT name,result FROM steps WHERE run_id=? ORDER BY name',(run_id,)).fetchall()
        events=db.execute("SELECT type,payload,created FROM events WHERE run_id=? AND (type LIKE 'stage.%' OR type='agent.skill') ORDER BY seq",(run_id,)).fetchall()
    pages={};stage_events=[]
    results={row['name']:json.loads(row['result']) for row in rows}
    for row in rows:
        value=json.loads(row['result'])
        if value.get('status')=='page_ready':pages[value['slideId']]=dict(index=value['pageIndex'],slideId=value['slideId'],title=value['title'],status='cached')
        elif 'native-template-page-' in row['name'] and value.get('sourceSlide'):
            ident=row['name'].split('native-template-page-',1)[1]
            outline=(metadata.get('outlineSnapshot') or {}).get('outline',{}).get('pages',[])
            for index,page in enumerate(outline,1):
                if page['slideId']==ident:pages[ident]=dict(index=index,slideId=ident,title=page['title'],status='cached')
    for event in events:
        value=json.loads(event['payload']);progress=value.get('progress')
        if progress:stage_events.append(dict(**progress,at=event['created'],message=value.get('stage')))
    bundle=metadata.get('skillBundle',{})
    skill_names={f"{s['skillId']}@{s['revision']}":s['title'] for s in bundle.get('skills',[])}
    stages={s['stageId']:s for s in bundle.get('workflow',{}).get('stages',[])}
    methods=metadata.get('stageMethods')
    if methods:
        stages[methods['stageId']]=dict(skills=[s['ref'] for s in methods['skills']])
        skill_names.update({s['ref']:s['title'] for s in methods['skills']})
    for index,event in enumerate(stage_events):
        if not event.get('skills') and event['stageId'] in stages:
            event['skills']=[dict(ref=ref,title=skill_names.get(ref,ref)) for ref in stages[event['stageId']]['skills']]
        if event.get('status')=='running' and (index<len(stage_events)-1 or run['status']!='running'):event['status']='unknown'
    if stage_events and run['status'] in ('failed','interrupted','paused','waiting_credentials','waiting_environment'):
        stage_events[-1]['status']='error' if run['status']=='failed' else run['status']
    for name,decision in results.items():
        if not name.endswith(':decision'):continue
        action=decision.get('action',{});observed=results.get(name.removesuffix(':decision')+':observation')
        if action.get('tool')!='invoke_skill' or not observed:continue
        event=next((e for e in reversed(stage_events) if e.get('operationId') and e.get('operationId')==name.removesuffix(':decision')),None)
        if event:
            event['status']='error' if observed.get('status') in ('blocked','tool_error') else 'completed'
            event['message']=observed.get('message') or {'planned':'整稿页面已保存','generated':'PPTX与网页预览已生成','revised':'指定页面修改已保存','exported':'Office导出已完成'}.get(observed.get('status'),'工具结果已保存')
    stream=None
    paths=list((Path(root)/'ai-runs'/run_id).rglob('progress.json'))
    if paths:
        latest=max(paths,key=lambda p:p.stat().st_mtime)
        try:stream=read_json(latest);stream['ageSeconds']=max(0,time.time()-stream.get('updatedAt',time.time()))
        except (OSError,ValueError):pass
    current=run.get('progress') or (dict(stageId=methods['stageId'],skills=[dict(ref=s['ref'],title=s['title']) for s in methods['skills']],status='running' if run['status']=='running' else 'unknown') if methods else None)
    if current and not current.get('skills') and current.get('stageId') in stages:
        current={**current,'skills':[dict(ref=ref,title=skill_names.get(ref,ref)) for ref in stages[current['stageId']]['skills']]}
    if current and run['status']!='running' and current.get('status')=='running':current={**current,'status':'unknown'}
    if methods and not stage_events:stage_events.append(dict(**current,message=methods['goal']))
    expected=len((metadata.get('outlineSnapshot') or {}).get('outline',{}).get('pages',[]))
    if run['action']=='agent' and json.loads(data).get('mode','improve')=='improve':expected=0
    frozen=run['action']=='agent' and json.loads(data).get('driver','studio')!='codex'
    retryable=not frozen and run['status'] in ('failed','interrupted','paused','waiting_credentials','waiting_environment')
    latest_stages={s['stageId']:s for s in stage_events}
    order={name:index for index,name in enumerate(('planning','intake','outline','outline-refine','design','production','draft','refinement','polish','repair','review','delivery','deliver','office','template-index'))}
    ordered_stages=sorted(latest_stages.values(),key=lambda s:order.get(s['stageId'],len(order)))
    return dict(runId=run_id,status=run['status'],stage=run['stage'],current=current,completedSteps=len(rows),
        cachedPages=len(pages),pageCount=expected,pages=sorted(pages.values(),key=lambda p:p['index']),stream=stream,stages=ordered_stages,canResume=retryable,readOnly=frozen,readOnlyReason='原生 Agent 驱动已冻结，历史任务仅供查看' if frozen else None,
        cacheMessage=f'已缓存 {len(pages)}/{expected} 页，完成的页面不会重新请求模型' if expected else f'已保存 {len(rows)} 个执行步骤')
