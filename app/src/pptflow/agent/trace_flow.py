"""Read-only execution views from saved task, provider and Office receipts."""
from pathlib import Path
from urllib.parse import urlsplit
from ..runtime import read_json,sha256
from ..contracts import contained

CODEX_TOOLS={
    'ppt_context':('planning','读取资料与对象','项目资料 / 表格读取'),
    'ppt_map_data':('planning','绑定事实数据','源单元格读取 / 数据映射'),
    'ppt_save_design':('design','保存设计蓝图','结构化设计存储'),
    'ppt_template_view':('design','查看原版模板页','已导出的原版 PowerPoint 页图（不启动 Office）'),
    'ppt_fill_template_page':('production','适配原版内容','原版文字填充 / 声明内容区原生对象物化'),
    'ppt_write_page':('production','制作原生页面','原生图表表格 / SVG 对象物化'),
    'ppt_generate_image':('production','生成配图','工作台生图连接'),
    'ppt_patch':('refinement','定向修改对象','原生对象修订'),
    'ppt_view':('refinement','读取实际页图','已有 Office 证据读取（不启动 Office）'),
    'ppt_publish':('delivery','构建与导出','构建 / 预览 / Office 导出或复用'),
    'ppt_check':('delivery','检查交付文件','可复用检查工具（不调用模型）'),
    'ppt_record_review':('refinement','保存阶段审核','阶段 / 轮次审核收据（不调用额外模型）')}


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
            if command in CODEX_TOOLS:
                step['tool']=command;step['title']=CODEX_TOOLS[command][1]
                step['service']=CODEX_TOOLS[command][2]
                if command=='ppt_publish':
                    if step.get('resultStatus')=='needs_attention':step['service']='PPT-master SVG 质量检查（未完成导出）'
                    elif step['status']=='completed':step['service']=('PPT-master → 原生导入 → ' if trace.get('mode')=='create' else '原生对象修订 → ')+'构建 / Office 导出或复用'
            elif 'office-check' in step['id']:step['service']='PPTX / Office 证据检查'
            elif step['id'].endswith(':office'):step['service']={'rendered':'Microsoft PowerPoint 实际导出','reused':'已有 Office 导出证据复用（未启动 Office）'}.get(step.get('officeAction'),'Office 导出或已有证据复用（旧记录未区分）')
            elif 'export-build' in step['id']:step['service']='PPTX 构建或已有构建复用'
            elif 'preview' in step['id']:step['service']='网页预览'
            step['providerRequests']=[r for r in stage['providerRequests'] if r['stepId']==step['id']]
    return dict(driver=trace.get('driver','studio'),driverTitle='Codex CLI → PPT MCP' if trace.get('driver')=='codex' else '工作台内置调度',
        requests=requests,unassignedRequests=[r for r in requests if not r['stageId']],
        note='服务说明来自工具实现路径；导出步骤可能复用已保存证据。模型请求只按保存的 operation 归属，旧记录和 Codex 决策请求单列，不按时间猜测阶段。')


def office_evidence(root,run,results):
    """Only show this run's receipt builds, plus an exact frozen-input baseline."""
    from ..audit import inspect_office
    from ..compiler import find_build
    root=Path(root);receipts=[];seen=set();warnings=[]
    for value in [*results.values(),run.get('result') or {}]:
        if value.get('buildId') and value.get('officeReport'):
            key=(value['buildId'],value['officeReport'])
            if key not in seen:seen.add(key);receipts.append(value)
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
        note='已核对任务版本的 PPTX、PDF 与页图哈希；保存页图不等于模型已审核。')
