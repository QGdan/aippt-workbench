"""Read-only execution views from saved task, provider and Office receipts."""
from pathlib import Path
import json
from urllib.parse import urlsplit
from ..runtime import read_json,sha256
from ..contracts import contained

CODEX_TOOLS={
    'ppt_context':('planning','读取资料与对象','项目资料 / 表格读取'),
    'ppt_map_data':('planning','绑定事实数据','源单元格读取 / 数据映射'),
    'ppt_save_design':('design','保存设计蓝图','结构化设计存储'),
    'ppt_prepare_resource':('design','核对夸克原件','从原件读取对象或冻结所选版式'),
    'ppt_template_view':('design','查看原版模板页','已导出的原版 PowerPoint 页图（不启动 Office）'),
    'ppt_fill_template_page':('production','适配原版内容','原版文字填充 / 声明内容区原生对象物化'),
    'ppt_study_page':('design','章节构图试排与选用','独立 PowerPoint 实图 / 可编辑源回放，不发布'),
    'ppt_write_page':('production','制作原生页面','原生图表表格 / SVG 对象物化'),
    'ppt_generate_image':('production','生成配图','工作台生图连接'),
    'ppt_patch':('refinement','定向修改对象','原生对象修订'),
    'ppt_view':('refinement','读取实际页图','已有 Office 证据读取（不启动 Office）'),
    'ppt_publish':('delivery','构建与导出','构建 / 预览 / Office 导出或复用'),
    'ppt_check':('delivery','检查交付文件','可复用检查工具（不调用模型）'),
    'ppt_record_review':('refinement','保存阶段审核','阶段 / 轮次审核收据（不调用额外模型）')}


def first_draft_style_evidence(root,trace,metadata,request,results):
    """Project saved inputs, design intent and execution receipts without live defaults."""
    workflow=(metadata.get('skillBundle') or {}).get('workflow') or {}
    workflow_ref=(f"{workflow['workflowId']}@{workflow['revision']}"
                  if workflow.get('workflowId') and workflow.get('revision') is not None
                  else (metadata.get('stageMethods') or {}).get('workflowRef'))
    style=metadata.get('firstDraftStyle') or {}
    composition=style.get('composition') or {}
    preference=(dict(id=composition.get('id'),title=composition.get('title'),source='firstDraftStyle.composition',revision=style.get('revision'))
                if composition.get('id') else dict(id=request['compositionStyle'],source='saved request') if request.get('compositionStyle') else None)
    templates=[dict(id=p['id'],title=p.get('title'),revision=p.get('revision')) for p in metadata.get('templatePackages',[])]
    design=trace.get('design') or {}
    selected=design.get('templatePack')
    selected=next((dict(p) for p in templates if p['id']==selected),dict(id=selected,revision=None)) if selected else None
    actual_driver=None;driver_evidence=[]
    recorded_driver=(trace.get('result') or {}).get('driver')
    if isinstance(recorded_driver,str) and recorded_driver:
        actual_driver='codex' if recorded_driver=='codex-cli' else recorded_driver
        driver_evidence.append('task result.driver')
    session=Path(root)/'ai-runs'/trace['runId']/'codex/events.jsonl'
    if session.is_file():
        with session.open(encoding='utf-8') as lines:
            for line in lines:
                try:event=json.loads(line)
                except ValueError:continue
                if isinstance(event,dict) and event.get('type')=='thread.started':
                    actual_driver='codex';driver_evidence.append('codex/events.jsonl:thread.started');break
    codex_call=next((a for a in trace.get('actions',[]) if a['step'].startswith('codex:tool-') and a['step'] in results),None)
    if codex_call:
        actual_driver='codex';driver_evidence.append(codex_call['step'])
    elif actual_driver is None and any(name.endswith(':decision') and name.removesuffix(':decision')+':observation' in results for name in results):
        actual_driver='studio';driver_evidence.append('saved decision + observation')
    produced=[dict(slideId=a.get('slideId'),tool=a['tool'],stepId=a['step'],
                   mode='svg-native' if a['tool']=='ppt_write_page' else 'template')
              for a in trace.get('actions',[]) if a.get('tool') in ('ppt_write_page','ppt_fill_template_page')
              and results.get(a['step'],{}).get('status') in ('page_ready','template_page_ready')]
    saved=dict(visualStyle=design.get('visualStyle'),template=selected,source=trace.get('designSource'))
    if isinstance(design.get('rationale'),str) and design['rationale'].strip():saved['rationale']=design['rationale']
    policy = style.get('palettePolicy') or {}
    profile = policy.get('profile') or {}
    frozen_palette = None
    if policy.get('mode'):
        frozen_palette = dict(mode=policy['mode'], title=profile.get('title'), reason=policy.get('selection'))
    return dict(productVersion=metadata.get('productVersion'),workflowRef=workflow_ref, frozenPalette=frozen_palette,
                templates=templates,preference=preference,
                driver=dict(requested=request.get('driver'),configured=metadata.get('decisionDriver'),actual=actual_driver,evidence=driver_evidence),
                savedDesign=saved,production=produced)



def production_trace(folder,metadata):
    """Summarize the recorded developer message and the latest handoff, without reading provider payloads."""
    from hashlib import sha256 as digest
    import re
    wf=(metadata.get('skillBundle') or {}).get('workflow',{})
    text=wf.get('productionInstructions')
    if not text:return None

    def record(path):
        try:
            value=read_json(path)
            return value if isinstance(value,dict) else {}
        except (OSError,ValueError):return {}

    expected=digest(text.encode('utf-8')).hexdigest()
    declared=record(folder/'driver-input.json').get('productionAgent') or {}
    source=folder/'production/AGENTS.md'
    try:
        frozen=declared.get('role')=='developer' and declared.get('sha256')==expected and sha256(source)==expected
    except OSError:frozen=False
    packets=[p for p in (folder/'provider').glob('[0-9]*') if p.name.isdigit() and p.is_dir()]
    matched=0
    for packet in packets:
        header=record(packet/'production-context.json')
        packet_hash=expected
        if wf.get('revision',0)>=84 and metadata.get('orchestration'):
            from .production_agent import role_profile
            role=header.get('workerRole');order=header.get('workOrder','')
            if not ((role=='resources' and order=='10-resources') or
                    (role=='chapter' and re.fullmatch('30-chapter-[0-9]+',order))):continue
            packet_hash=digest(role_profile(text,role).encode()).hexdigest()
            profile=folder/'orders'/order/'production/AGENTS.md'
            if not profile.is_file() or sha256(profile)!=packet_hash:continue
        if header.get('sha256')==packet_hash and header.get('role')=='developer' and header.get('profileCount')==1:
            matched+=1
    draft=folder/'authoring'
    handover=record(draft/'handoff.json')
    rows={}
    if handover.get('workflow')=='presentation@'+str(wf.get('revision')):
        for row in handover.get('pages',[]):
            sid=row.get('slideId') if isinstance(row,dict) else None
            if not sid or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_.-]*',sid):continue
            saved=record(draft/'pages'/sid/'template.json')
            selection=saved.get('layoutSelection') or {}
            origin=row.get('materialPlacement') or {}
            target=selection.get('materialPlacement') or {}
            ids=row.get('textIds') or []
            checked=bool(saved and row.get('blueprintRevision') and saved.get('slideId')==sid
                         and saved.get('blueprintRevision')==row['blueprintRevision']
                         and saved.get('sourceSlide')==row.get('sourceSlide')
                         and selection.get('sourceSlide')==row.get('sourceSlide')
                         and selection.get('resourceReference')==row.get('source')
                         and set(ids)=={r.get('shapeId') for r in saved.get('texts',[])}
                         and all(origin.get(k)==target.get(k) for k in ('objectKey','mode','shapeId','reference','boxPt')))
            if row.get('pictureShapeId'):
                checked=bool(checked and row.get('photoCrop')==selection.get('photoCrop')
                             and [(v.get('shapeId'),v.get('assetId')) for v in saved.get('pictureFills',[])]==
                                 [(row['pictureShapeId'],row['imageAssetId'])])
            rows[sid]=dict(blueprintRevision=row.get('blueprintRevision'),sourceSlide=row.get('sourceSlide'),
                           textCount=len(ids),verified=checked)
    return dict(sha256=expected,role='developer',frozen=frozen,characters=len(text),
                instructions=text if frozen else None,matched=matched,packets=len(packets),handoff=rows)


def method_trace(root,run_id,metadata,actions=(),store=None):
    """Distinguish frozen configuration, proven driver loading and explicit invocation."""
    from hashlib import sha256 as digest
    from .trace_stages import stage_id
    skills={};stages={}
    for skill in metadata.get('skillBundle',{}).get('skills',[]):
        ref=f"{skill['skillId']}@{skill['revision']}";skills[ref]=skill
    for stage in metadata.get('skillBundle',{}).get('workflow',{}).get('stages',[]):
        for ref in stage['skills']:stages.setdefault(ref,[]).append(stage_id(stage['stageId']))
    method=metadata.get('stageMethods') or {}
    for skill in method.get('skills',[]):
        ref=skill.get('ref') or f"{skill['skillId']}@{skill['revision']}"
        skills[ref]=skill;stages.setdefault(ref,[]).append(stage_id(method['stageId']))
    file=Path(root)/'ai-runs'/run_id/'codex/driver-input.json'
    loaded={r['ref']:r['sha256'] for r in read_json(file).get('frozenMethods',[])} if file.is_file() else {}
    session=Path(root)/'ai-runs'/run_id/'codex/events.jsonl'
    thread_started=False
    if session.is_file():
        with session.open(encoding='utf-8') as log:
            for line in log:
                try:event=json.loads(line)
                except ValueError:continue
                if event.get('type')=='thread.started':thread_started=True;break
    from collections import Counter,defaultdict
    orders=defaultdict(list);capability=defaultdict(Counter);tool_counts=defaultdict(Counter)
    if metadata.get('orchestration'):
        for state in (Path(root)/'ai-runs'/run_id/'codex/orders').glob('*/state.json'):
            receipt=read_json(state);file=state.parent/'assignment.json'
            if not file.is_file():continue
            assignment=read_json(file)
            if assignment.get('loadMode')!='on-demand':
                if receipt.get('status')=='completed' and receipt.get('requests'):
                    for item in assignment.get('methods',[]):
                        orders[item['ref'],item['sha256']].append(receipt['id'])
                continue
            events=assignment.get('capabilityTrace',[]);ledger=state.parent/'capabilities.json'
            if receipt.get('status')=='running' and ledger.is_file():events=read_json(ledger)
            returned=any(ev['status']=='catalog_returned' for ev in events)
            for card in assignment['capabilityCatalog']['skills']:
                cap=capability[card['ref']];cap['available']+=1;cap['catalogReturned']+=int(returned)
            for event in events:
                ref=event.get('skillRef');status=event.get('status')
                if not ref:continue
                cap=capability[ref]
                if event['event']=='skill_help':cap['helpRequested']+=1
                if status=='loaded':
                    cap['helpLoaded']+=1
                    for item in assignment['methods']:
                        if item['ref']==ref and receipt['id'] not in orders[ref,item['sha256']]:
                            orders[ref,item['sha256']].append(receipt['id'])
                elif status=='invoked':tool_counts[ref][event['tool']]+=1
                cap[status]+=1
    invocations=[];rejected={}
    if store is not None:
        with store.connection() as db:
            events=db.execute("SELECT payload FROM events WHERE run_id=? AND type='agent.skill' ORDER BY seq",(run_id,)).fetchall()
            failed=db.execute("SELECT payload FROM events WHERE run_id=? AND type='tool.failed' ORDER BY seq",(run_id,)).fetchall()
        invocations=[json.loads(e['payload']).get('progress',{}) for e in events]
        for event in failed:
            info=json.loads(event['payload']).get('progress',{})
            if info.get('tool')=='ppt_invoke_skill' and info.get('skillRef') and info.get('toolStep'):
                rejected.setdefault(info['skillRef'],[]).append(info['toolStep'])
    rows=[]
    for ref,skill in skills.items():
        hashed=digest(skill['instructions'].encode()).hexdigest()
        requested=[a['step'] for a in actions if a.get('skillRef')==ref]
        executed=[e for e in invocations if e.get('status') not in ('started','running','failed','error') and any(s.get('ref')==ref for s in e.get('skills',[]))]
        calls=[e['operationId'] for e in executed if e.get('operationId')]
        state='invoked' if executed else ('loaded' if thread_started else 'prepared') if loaded.get(ref)==hashed else 'requested' if requested else 'frozen'
        assigned=orders.get((ref,hashed),[])
        if assigned and not executed:state='loaded'
        cap=capability[ref]
        if cap['available'] and not executed:
            state='invoked' if cap['invoked'] else 'loaded' if assigned else 'available'
        counts=Counter(e['tool'] for e in executed if e.get('tool')) or tool_counts[ref]
        count=len(executed) or cap['invoked']
        rows.append(dict(**({'workOrders':assigned} if assigned else {}),ref=ref,title=skill['title'],stageIds=list(dict.fromkeys(stages.get(ref,[]))),
            state=state,sha256=hashed,boundSteps=calls,requestedSteps=requested,invocationCount=count,
            rejectedSteps=rejected.get(ref,[]),driverLoaded=bool(assigned) or thread_started and loaded.get(ref)==hashed,instructions=skill['instructions'],tools=skill.get('mcpTools') if skill.get('mcpTools') is not None else skill.get('tools',[]),
            catalogReturned=bool(cap['catalogReturned']),skillHelpRequested=cap['helpRequested'],skillHelpLoaded=cap['helpLoaded'],
            capabilityRequested=cap['requested'],capabilityRejected=cap['rejected'],capabilityFailed=cap['failed'],
            toolInvocationCounts=dict(counts),
            evidence='recorded_skill_execution_event' if executed else 'worker_call_receipt' if cap['invoked'] else
                     'worker_help_response' if cap['helpLoaded'] else 'worker_catalog' if cap['available'] else
                     'completed_work_order' if assigned else 'codex_thread_and_frozen_methods' if state=='loaded' else
                     'prepared_driver_input' if state=='prepared' else 'saved_skill_decision' if requested else 'frozen_task_configuration'))
    return rows


def execution_flow(trace,metadata):
    stages=trace['stageTrace'];steps={s['id']:s for stage in stages for s in stage['steps']}
    requests=[]
    for attempt in trace.get('usage',{}).get('attempts',[]):
        operation=attempt.get('operation') or ''
        step=steps.get(operation.removeprefix(trace['runId']+':'))
        config=metadata.get('imageModel' if attempt['role']=='image' else 'model') or {}
        requests.append(dict(id=attempt['id'],stageId=step['stageId'] if step else None,
            stepId=step['id'] if step else None,model=attempt['model'],role=attempt['role'],status=attempt['status'],
            host=urlsplit(config.get('endpoint','')).hostname,protocol=config.get('protocol'),
            startedAt=attempt.get('startedAt'),seconds=round(attempt['finishedAt']-attempt['startedAt'],2) if attempt.get('finishedAt') and attempt.get('startedAt') else None,
            usage=attempt.get('usage')))
    for stage in stages:
        stage['providerRequests']=[r for r in requests if r['stageId']==stage['id']]
        for step in stage['steps']:
            command=step.get('tool') or step.get('title','')
            if step.get('resource'):
                step['tool']=command
                step['service']='夸克原件与本机制作包' if step['resource']['kind'] in ('resource-bound','resource-objects') else '本机资源库'
            elif command in CODEX_TOOLS:
                step['tool']=command;step['title']=CODEX_TOOLS[command][1]
                step['service']=CODEX_TOOLS[command][2]
                if command=='ppt_publish':
                    if step.get('resultStatus')=='needs_attention':step['service']='PPT-master SVG 质量检查（未完成导出）'
                    elif step['status']=='completed':step['service']=('PPT-master → 原生导入 → ' if trace.get('mode')=='create' else '原生对象修订 → ')+'构建 / Office 导出或复用'
            elif 'office-check' in step['id']:step['service']='PPTX / Office 证据检查'
            elif step['id'].endswith(':office'):step['service']={'rendered':'Microsoft PowerPoint 实际导出','reused':'已有 Office 导出证据复用（未启动 Office）'}.get(step.get('officeAction'),'Office 导出或已有证据复用（旧记录未区分）')
            elif 'export-build' in step['id']:step['service']='PPTX 构建或已有构建复用'
            elif 'preview-label' in step['id']:step['service']='模板视觉标注 / 主模型'
            elif step.get('tool')=='preview':step['service']='网页预览'
            step['providerRequests']=[r for r in stage['providerRequests'] if r['stepId']==step['id']]
    driver=trace.get('driver','studio')
    title='本地工具执行'
    if metadata.get('outlineOrder'):driver,title='outline','独立大纲 Agent'
    elif trace.get('action','agent')=='agent':title='Codex CLI → PPT MCP' if driver=='codex' else '原生 Agent（已冻结历史）'
    return dict(driver=driver,driverTitle=title,
        requests=requests,unassignedRequests=[r for r in requests if not r['stageId']],
        route=metadata.get('executionRoute'),observability=observability(trace,requests),
        note='服务说明来自工具实现路径；导出步骤可能复用已保存证据。模型请求只按保存的 operation 归属，旧记录和 Codex 决策请求单列，不按时间猜测阶段。')


def observability(trace,requests):
    """Aggregate real receipts; nested step durations are not added as elapsed time."""
    from datetime import datetime,timezone
    def timestamp(value):
        return datetime.fromisoformat(value.replace('Z','+00:00')).timestamp() if value else None
    start=timestamp(trace.get('createdAt'))
    end=datetime.now(timezone.utc).timestamp() if trace.get('status')=='running' else timestamp(trace.get('finishedAt') or trace.get('updatedAt'))
    services={};timeline=[];findings=[]
    steps={s['id']:s for stage in trace['stageTrace'] for s in stage['steps']}
    for stage in trace['stageTrace']:
        for step in stage['steps']:
            began=timestamp(step.get('lastStartedAt') or step.get('startedAt'));finished=timestamp(step.get('finishedAt'))
            if began is not None:
                timeline.append(dict(id=step['id'],stageId=stage['id'],title=step['title'],tool=step.get('tool'),
                    status=step['status'],startSeconds=round(max(0,began-start),2) if start else 0,
                    seconds=round(max(0,finished-began),2) if finished is not None else None,service=step.get('service')))
            service=step.get('service')
            if service:
                row=services.setdefault(service,dict(name=service,receipts=0,issues=0))
                row['receipts']+=1;row['issues']+=step.get('status') in ('error','attention','interrupted')
            if step.get('status') in ('error','attention','interrupted'):
                child=steps.get(step.get('childStepId'))
                if child and child.get('status')==step['status']:
                    continue
                findings.append(dict(stageId=stage['id'],stepId=step['id'],title=step['title'],
                                     message=step.get('outcome'),historical=bool(step.get('resolvedBy'))))
            elif step.get('failures'):
                for failure in step['failures']:
                    findings.append(dict(stageId=stage['id'],stepId=step['id'],title=step['title'],message=failure['message'],historical=True))
    return dict(elapsedSeconds=round(max(0,end-start),1) if start and end else None,
        timeline=sorted(timeline,key=lambda s:s['startSeconds']),services=list(services.values()),findings=findings,
        modelRequests=len(requests),reportedUsageRequests=sum(r.get('usage') is not None for r in requests),
        note='时间轴按实际步骤起止绘制；嵌套、并行步骤可能重叠。服务数量为执行收据，不等同于供应商计费次数。')


def receipt_office_report(root,value):
    """Resolve only the render directory recorded by this receipt."""
    if not value.get('buildId'):return None
    from ..compiler import find_build
    dest=find_build(root,value['buildId'])
    if value.get('officeReport'):
        return str(contained(dest,value['officeReport']).relative_to(dest)).replace('\\','/')
    if value.get('status')!='rendered' or not value.get('render'):return None
    render=Path(value['render'])
    if not render.is_absolute():render=dest/render
    relative=render.resolve().relative_to(dest.resolve())
    if len(relative.parts)!=2 or relative.parts[0]!='render':raise ValueError('Invalid recorded render directory')
    return str(relative/'office-result.json').replace('\\','/')


def office_evidence(root,run,results):
    """Only show this run's receipt builds, plus an exact frozen-input baseline."""
    from ..audit import inspect_office
    from ..compiler import find_build
    root=Path(root);receipts=[];seen=set();warnings=[]
    for value in [*results.values(),run.get('result') or {}]:
        try:report=receipt_office_report(root,value)
        except (ValueError,OSError,KeyError) as exc:
            warnings.append(dict(buildId=value.get('buildId'),message=str(exc)));continue
        if report:
            key=(value['buildId'],report)
            if key not in seen:seen.add(key);receipts.append({**value,'officeReport':report})
    initial=root/'agent-runs'/run['id']/'project.initial.json'
    if receipts and initial.is_file():
        initial_hash=sha256(initial)
        for build_id in reversed(read_json(root/'manifest.json')['builds']):
            if build_id>=receipts[0]['buildId']:continue
            dest=find_build(root,build_id);manifest=read_json(dest/'build.json')
            if manifest.get('inputSha256')==initial_hash and manifest.get('files',{}).get('render'):
                receipts.insert(0,dict(buildId=build_id,officeReport=manifest['files']['render'],baseline=True));break
    rounds=[]
    for value in sorted(receipts,key=lambda v:v['buildId']):
        try:
            dest=find_build(root,value['buildId']);report,_,_=inspect_office(dest,contained(dest,value['officeReport']))
            slides=read_json(dest/'project.json')['deck']['slides'];render=report.parent.name
            images=[dict(slideId=p['slideId'],title=p.get('headline') or p['slideId'],
                url=f'/artifacts/{dest.name}/slide-{i:03d}.png?render={render}') for i,p in enumerate(slides,1)]
            rounds.append(dict(round=len(rounds)+1,buildId=dest.name,baseline=bool(value.get('baseline')),images=images))
        except (ValueError,OSError,KeyError,TypeError) as exc:
            warnings.append(dict(buildId=value['buildId'],message=str(exc)))
    return dict(renderer='Microsoft PowerPoint',visualRounds=rounds,warnings=warnings,
        note='已核对任务版本的 PPTX、PDF 与页图哈希；保存页图不等于模型已审核。' if rounds else '本任务没有可核验的 Office 页图与 PDF 收据。')


def _graph_tool_label(step, args, label):
    """Keep repeated searches and native-page reads distinguishable in the graph."""
    info=step.get('resource') or {}
    if info.get('kind')=='resource-search':
        scope={'templates':'模板库','pages':'替换库','assets':'素材库','donors':'跨套素材','replacement':'模板标记素材',
               'collection':'组件页','collections':'素材 PPT'}.get(info.get('scope'),'资源库')
        count=len(info.get('matches') or [])
        offset=info.get('offset')
        focus=info.get('slideId')
        span=f"{offset+1}–{offset+count} / {info['total']}" if count and isinstance(offset,int) and isinstance(info.get('total'),int) else f'返回 {count} 条'
        return ' · '.join(s for s in (scope,focus,span) if s)
    if info.get('kind')=='resource-view' and info.get('reference'):
        return '预览原页 · '+info['reference']
    if info.get('kind')=='resource-bound':
        return ('复用原件' if info.get('reused') else '按需取件')+f" · 选版 {len(info.get('pages') or {})} 页"
    if step.get('tool')=='ppt_context':
        if args.get('sourceSlide'):
            return f"原第 {args['sourceSlide']} 页 · "+('限定文字角色' if args.get('role') else '读取文字框')
        if args.get('method')=='savedDesign':
            return f"回读蓝图 · 偏移 {args.get('offset',0)}"
    nested=step.get('tool')=='ppt_invoke_skill'
    tool=args.get('tool') if nested else step.get('tool')
    fields=args.get('arguments') if nested else args
    if isinstance(fields,dict):
        slide=fields.get('slideId') or step.get('slideId')
        source=fields.get('sourceSlide') or step.get('sourceSlide')
        if tool=='ppt_fill_template_page' and source and slide:return f'填充 {slide} ← 原第 {source} 页'
        if tool=='ppt_template_view' and source:return f'查看原稿 · 第 {source} 页'
        if tool=='ppt_view' and slide:return f'查看成稿 · {slide}'
    return label


def execution_graph(store,root,run_id,after=0,project_token=None,include_ancestors=True):
    """Project saved receipts as a full snapshot; sequence is not causality."""
    from .inspection import task_trace
    run=store.get(root,run_id)
    with store.connection() as db:
        last=db.execute('SELECT COALESCE(MAX(seq),0) FROM events WHERE run_id=?',(run_id,)).fetchone()[0]
    if after and after==last and not run.get('parentRunId') and project_token and project_token==sha256(Path(root)/'project.json'):return dict(revision=run['revision'],lastSeq=last,unchanged=True)
    trace=task_trace(store,root,run_id)
    nodes=[dict(id='task',type='task',label='制作流程',status=trace['status'],message='历史记录：当时因旧限制停止；当前版本不再施加该限制。' if (trace.get('result') or {}).get('status')=='request_limit' else None,evidence='task snapshot')];edges=[]
    if trace.get('styleEvidence') is not None:nodes[0]['styleEvidence']=trace['styleEvidence']
    steps=[{**step,'stageTitle':stage['title']} for stage in trace.get('stageTrace',[]) for step in stage['steps']]
    steps.sort(key=lambda x:(x.get('startedAt') or '',x.get('callOrder') if x.get('callOrder') is not None else 999999))
    seen=set()
    from .inspection import step_detail
    resources={};parent_links={};ancestors=[]
    try:frozen_sources=read_json(Path(root)/'agent-runs'/run_id/'project.initial.json').get('sources',[])
    except (OSError,ValueError,KeyError):frozen_sources=[]
    source_names={v['sourceId']:Path(v['path']).name for v in frozen_sources}
    for index,step in enumerate(steps):
        ident='step:'+step['id'];seen.add(step['id']);label=step.get('title') or '工具名未记录';tool=step.get('tool');input_saved=None;output_saved=None
        if tool:
            label=tool
            try:
                detail=step_detail(store,root,run_id,step['id']);input_saved=detail.get('input') is not None;output_saved=detail.get('result') is not None;inputs=detail.get('input') or {};args=inputs.get('arguments',{}) if isinstance(inputs,dict) else {};result=detail.get('result') or {}
                if tool=='ppt_invoke_skill':
                    label='调用 '+str(args.get('skillRef') or 'Skill 未记录')+' · '+str(args.get('tool') or '工具未记录')
                if tool=='ppt_context':
                    label=('读取资料 '+source_names.get(args['sourceId'],str(args['sourceId'])) if args.get('sourceId') else '读取页面 '+str(args['slideId'])+(' 讲稿' if args.get('includeNotes') else '') if args.get('slideId') else '读取方法 '+str(args['method']) if args.get('method') else '读取任务概览')
                    for key,kind in (('sourceId','source'),('slideId','page')):
                        if args.get(key):
                            resource=kind+':'+str(args[key]);resources.setdefault(resource,dict(id=resource,type=kind,label=('资料 '+source_names.get(args[key],str(args[key])) if kind=='source' else '页面 '+str(args[key])),status='referenced',evidence='tool input selector'))
                            edges.append(dict(source=resource,target=ident,type='referenced',evidence='tool input selector'))
                label=_graph_tool_label(step,args,label)
                if isinstance(result,dict):
                    if tool=='ppt_invoke_skill' and result.get('status')=='skill_invoked' and result.get('childStep'):
                        parent_links[step['id'],result['childStep']]='skill wrapper result childStep'
                    for data in result.get('datasets',[]):
                        if not isinstance(data,dict) or not data.get('datasetId'):continue
                        resource='dataset:'+data['datasetId'];resources[resource]=dict(id=resource,type='dataset',label='数据集 · '+(data.get('categoryLabel') or '已绑定数据'),status='recorded',evidence='dataset result')
                        edges.append(dict(source=ident,target=resource,type='produces',evidence='dataset result'))
                    for obj in args.get('nativeObjects',[]) if detail.get('result') is not None else []:
                        if isinstance(obj,dict) and obj.get('dataRef'):
                            edges.append(dict(source='dataset:'+obj['dataRef'],target=ident,type='reads',evidence='native object input'))
                if isinstance(result,dict) and result.get('slideId') and result.get('status') in ('page_ready','template_page_ready'):
                    resource='page:'+str(result['slideId']);evidence=result['status']+' result'
                    resources[resource]=dict(id=resource,type='page',label='页面 '+str(result['slideId']),status='recorded',evidence=evidence)
                    edges.append(dict(source=ident,target=resource,type='produces',evidence=evidence))
            except (ValueError,OSError,KeyError,TypeError):pass
        nodes.append(dict(id=ident,type='operation',label=label,tool=tool,kind=step.get('kind'),status=step['status'],stage=step['stageTitle'],stepId=step['id'],inputSaved=input_saved,outputSaved=output_saved,evidence='saved step / event'))
        edges.append(dict(source='task',target=ident,type='contains',evidence='task receipt'))
        if index and steps[index-1].get('startedAt') and step.get('startedAt') and steps[index-1]['startedAt']<step['startedAt']:
            edges.append(dict(source='step:'+steps[index-1]['id'],target=ident,type='sequence',evidence='recorded start times'))
    # Only a source path naming the exact upload task, matching frozen bytes and receipt,
    # establishes a cross-task relation; never infer it from nearby timestamps.
    if run.get('action')=='agent':
        for source in frozen_sources:
            sid=source.get('sourceId');ident='source:'+str(sid)
            entry=resources.setdefault(ident,dict(id=ident,type='source',label='资料 '+source_names.get(sid,str(sid)),status='referenced',evidence='frozen task input'))
            entry['flowInput']=True;entry['sourceEvidence']='本次制作冻结输入；导入收据未匹配'
            edges.append(dict(source=ident,target='task',type='referenced',evidence='frozen source input'))
            parts=Path(source.get('path','')).parts
            try:
                if len(parts)<4 or parts[0]!='agent-runs' or parts[2]!='inputs':continue
                upload_id=parts[1];upload=store.get(root,upload_id);upload_meta,_=store.request(root,upload_id)
                from ..contracts import contained
                file=contained(root,source['path']);result=upload.get('result') or {}
                if upload.get('action')!='upload' or upload.get('status')!='completed' or upload_meta.get('sourceId')!=sid or upload_meta.get('filename')!=file.name or result.get('sourceId')!=sid or result.get('published') is not True or not file.is_file() or sha256(file)!=source.get('sha256'):continue
                with store.connection() as db:row=db.execute('SELECT result FROM steps WHERE run_id=? AND name=?',(upload_id,'publish')).fetchone()
                if row is None:continue
                receipt=json.loads(row['result'])
                if receipt.get('sourceId')!=sid or receipt.get('published') is not True:continue
                entry.update(status='completed',sourceEvidence='本次冻结输入与对应导入收据已匹配',relatedRunId=upload_id,relatedStepId='publish')
            except (OSError,ValueError,KeyError,TypeError):continue
        parent=run.get('parentRunId');visited={run_id};target='task'
        while include_ancestors and parent and parent not in visited:
            visited.add(parent)
            try:previous=store.get(root,parent)
            except ValueError:break
            ancestors.append(parent);ident='prior:'+parent;resources[ident]=dict(id=ident,type='prior',label='上一轮制作',status=previous.get('status','unknown'),relatedRunId=parent,evidence='explicit parentRunId')
            edges.append(dict(source=ident,target=target,type='followup',evidence='saved parentRunId'));target=ident;parent=previous.get('parentRunId')
        metadata,_=store.request(root,run_id);snapshot=metadata.get('outlineSnapshot') or {}
        if snapshot.get('outline'):
            origin='复用大纲输入' if snapshot.get('runId')=='reused-business-input' else '已保存大纲输入'
            resources['outline:input']=dict(id='outline:input',type='outline',label=origin,status='recorded',evidence='frozen outline snapshot',outlineTitle=snapshot['outline'].get('title'),outlinePages=len(snapshot['outline'].get('pages',[])),originNote='本任务冻结的大纲快照；未据此推断大纲由模型生成。')
            entry=resources['outline:input'];saved_run=snapshot.get('runId');revision=snapshot.get('revision')
            try:
                if saved_run and saved_run!='reused-business-input' and isinstance(revision,int):
                    previous=store.get(root,saved_run);saved=store.step(root,saved_run,'outline-publish')
                    if previous.get('action') in ('outline-create','outline-chat','outline-save') and previous.get('status')=='completed' and saved==snapshot:
                        entry.update(label={'outline-create':'模型生成的大纲','outline-chat':'模型处理的大纲','outline-save':'用户保存的大纲'}[previous['action']],relatedRunId=saved_run,relatedStepId='outline-publish',originNote='已按冻结快照与对应大纲收据精确匹配。')
            except (OSError,ValueError,KeyError,TypeError):pass
            edges.append(dict(source='outline:input',target='task',type='referenced',evidence='frozen outline snapshot'))
    for edge in edges:
        source=edge.get('source','')
        if source.startswith('dataset:') and source not in resources:
            resources[source]=dict(id=source,type='dataset',label='已引用数据集（来源任务未记录）',status='referenced',evidence='native object input; originating receipt unavailable')
    nodes.extend(resources.values())
    # The same invocation can be attested by both the wrapper and its saved child.
    for step in steps:
        if step.get('parentStepId') in seen:parent_links.setdefault((step['parentStepId'],step['id']),'saved step relation')
    for (parent,child),evidence in parent_links.items():
        if parent in seen and child in seen:edges.append(dict(source='step:'+parent,target='step:'+child,type='parent_call',evidence=evidence))
    for method in trace.get('methodTrace',[]):
        ident='skill:'+method['ref'];nodes.append(dict(id=ident,type='skill',label=method['ref'],title=method.get('title'),instructions=method.get('instructions'),status=method['state'],evidence=method.get('evidence')))
        for step in steps:
            explicit=step['id'] in method.get('boundSteps',[])
            if explicit or step['stageId'] in method.get('stageIds',[]):edges.append(dict(source=ident,target='step:'+step['id'],type='explicit_skill' if explicit else 'stage_association',evidence='invocation event' if explicit else 'frozen stage configuration'))
    saved_builds=trace.get('receiptBuilds') or ([dict(buildId=trace['buildId'],stepId=None,current=None)] if trace.get('buildId') else [])
    for index,build in enumerate(saved_builds):
        ident='build:'+build['buildId'];nodes.append(dict(id=ident,type='build',label='本任务保存的构建 '+str(index+1),buildId=build['buildId'],status='completed',current=build.get('current'),evidence='build receipt'))
        if build.get('producingStepId') in seen:edges.append(dict(source='step:'+build['producingStepId'],target=ident,type='produces',evidence='operation result'))
    for index,finding in enumerate(trace.get('receiptFindings',[])):
        ident='check:'+str(index);nodes.append(dict(id=ident,type='check',label=finding['title'],status='error' if finding.get('severity')=='error' else 'attention',message=finding['message'],stepId=finding.get('stepId'),evidence='saved quality check'))
        if finding.get('buildId') in {b['buildId'] for b in saved_builds}:edges.append(dict(source='build:'+finding['buildId'],target=ident,type='checks',evidence='quality receipt'))
        if finding.get('stepId') in seen:edges.append(dict(source='step:'+finding['stepId'],target=ident,type='reports',evidence='checking operation result'))
    # Include only explicitly named ancestor rounds, with original run ownership retained.
    for ancestor in ancestors:
        prior=execution_graph(store,root,ancestor,include_ancestors=False);mapping={'task':'prior:'+ancestor}
        for item in prior.get('nodes',[]):
            if item['id']=='task':continue
            matched=next((n for n in nodes if item.get('type')=='source' and item.get('relatedRunId') and n.get('type')=='source' and n.get('relatedRunId')==item.get('relatedRunId') and n.get('relatedStepId')==item.get('relatedStepId')),None)
            ident=matched['id'] if matched else 'round:'+ancestor+':'+item['id'];mapping[item['id']]=ident
            if not matched:
                entry={**item,'id':ident,'runId':ancestor}
                if entry.get('type')=='operation':entry['stage']='历史轮次 · '+(entry.get('stage') or '未归属')
                nodes.append(entry)
        for edge in prior.get('edges',[]):
            if edge['source'] in mapping and edge['target'] in mapping:edges.append({**edge,'source':mapping[edge['source']],'target':mapping[edge['target']]})
    return dict(revision=trace['revision'],lastSeq=last,unchanged=False,nodes=nodes,edges=edges,summary=dict(status=trace['status'],requests=len(trace.get('executionFlow',{}).get('requests',[]))))
