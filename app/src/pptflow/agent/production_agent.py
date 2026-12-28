"""Per-task presentation instructions, isolated from repository maintenance guidance."""
from hashlib import sha256
from ..runtime import write_json


def native_run(meta):
    wf=(meta.get('skillBundle') or {}).get('workflow',{})
    plan=meta.get('resourcePlan') or {}
    return bool(wf.get('revision') in (71,72) and wf.get('productionInstructions')
                and plan.get('fixedReference') and not meta.get('savedDraft')
                and (meta.get('executionRoute') or {}).get('id')=='template-fill')


def freeze_agent(meta,folder):
    text=meta.get('skillBundle',{}).get('workflow',{}).get('productionInstructions')
    if not text:return {}
    path=folder/'production'/'AGENTS.md'
    path.parent.mkdir(exist_ok=True)
    raw=text.encode('utf-8')
    if not path.exists():path.write_bytes(raw)
    if path.read_bytes()!=raw:raise ValueError('本轮制作规范与任务冻结的指令不一致。')
    return dict(source='production/AGENTS.md',sha256=sha256(raw).hexdigest(),
                bytes=len(raw),scope='production',role='developer')


def attach_agent(payload,protocol,meta):
    """Only the trusted frozen platform profile has developer priority. Keep user data separate."""
    text=meta.get('skillBundle',{}).get('workflow',{}).get('productionInstructions')
    if not text:return
    field='messages' if protocol=='chat-completions' else 'input'
    history=payload.get(field) or []
    if isinstance(history,str):history=[dict(role='user',content=history)]
    instructions=dict(role='developer',content=text)
    if instructions not in history:
        at=0
        while at<len(history) and history[at].get('role') in ('system','developer'):at+=1
        payload[field]=history[:at]+[instructions]+history[at:]
    return dict(sha256=sha256(text.encode('utf-8')).hexdigest(),role='developer',
                profileCount=payload[field].count(instructions),inputItems=len(payload[field]))


def production_prompt(meta,request):
    family=meta['resourcePlan']['fixedReference']
    limit='首稿任务。仅发布一次。发布后以 ppt_check 核对文件，以 ppt_view 逐页看本次实图，在 delivery 保存一次 ppt_record_review。只报告实际发现，不修、不重发。' if request.firstDraftOnly else '根据实际发布与检查回执判断交付情况，遵守用户指定的修改范围。'
    return (
        '在已选原生模板 '+family+' 内进行内容适配。用 ppt_context() 读任务与进度。'
        '没有绑定时按当前大纲页 ID 检索并看完整原页。仅在任务允许时按需跨套借用已核实的独立对象，保持主套系。'
        '每个步骤使用下方冻结方法和工具的实际字段。课件的设计、制作和检查由你在一个任务中完成。'
        '只对用户授权的内容操作。不得生成截图、裁剪预览图或重绘整页，不添加审核信息。'
        '不要调用未获授权的外部服务或生图。'+limit+
        '\n用户任务\n'+request.goal)


def freeze_route(meta):
    """Freeze the applicable instructions once. A resumed task uses only its own copy."""
    bundle=meta.get('skillBundle') or {}
    if bundle.get('workflow',{}).get('revision') not in (71,72):return
    if native_run(meta):
        meta['resourcePlan']['guide']=('主套系已固定。每个大纲页按 slideId 查 pages 与需要的 assets。'
            '需要独立对象且用户允许时以 donors 跨套检索，先核对再决定是否放入。')
        return
    # Unchanged free composition and editing paths keep the prior, longer method, without
    # advertising an inspect/transfer contract that is unavailable in those contexts.
    from .skills import load_bundle
    general={s.skillId:s.instructions for s in load_bundle('presentation@70').skills}
    for skill in bundle['skills']:
        if skill['skillId'] in ('ppt-resources','ppt-art-director','ppt-upstream-author'):
            skill['instructions']=general[skill['skillId']].replace('ppt-resources@3','ppt-resources@5' if bundle['workflow']['revision']==72 else 'ppt-resources@4')


def page_selection(selection):
    detail={k:v for k,v in selection.items() if k in ('sourceSlide','resourceReference','reason','textRoles',
                                                   'readingOrder','nativeTypography','preserveSourcePage')}
    item=selection.get('materialPlacement')
    if item:
        detail['materialPlacement']={k:item[k] for k in ('reference','shapeId','mode','objectKey','boxPt')}
        if spec:=selection.get('studyModes',{}).get(item['mode']):detail['readingOrder']=spec
    return detail


def handoff(meta,folder,design,revisions,decisions):
    """A compact, deterministic bridge between design and production, never generated prose."""
    rows=[]
    for item in design['pages']:
        sid=item['slideId']
        selection=page_selection(meta['layoutSelections'][sid])
        b=item['blueprint']
        row=dict(slideId=sid,sourceSlide=selection['sourceSlide'],blueprintRevision=revisions[sid],
                 headline=b['headline'],takeaway=b['takeaway'],visual=b['dominantVisual'],
                 textIds=[int(k) for k in selection.get('textRoles',{})],
                 source=selection.get('resourceReference'),reason=selection.get('reason',''))
        for k in ('readingOrder','materialPlacement'):
            if k in selection:row[k]=selection[k]
        notes=decisions.get(sid,{})
        if notes.get('fit'):row['fit']=notes['fit']
        if notes.get('continuity',{}).get('inspect'):row['inspect']=notes['continuity']['inspect']
        rows.append(row)
    write_json(folder/'handoff.json',dict(workflow='presentation@'+str(meta.get('skillBundle',{}).get('workflow',{}).get('revision',71)),pages=rows))
    return rows


def read_handoff(folder,sid=None):
    from ..runtime import read_json
    path=folder/'handoff.json'
    if not path.is_file():return dict(status='unplanned',guide='先按 slideId 读取原页与大纲并保存蓝图。')
    saved=read_json(path)
    rows=[]
    for row in saved['pages']:
        if sid and sid!=row['slideId']:continue
        file=folder/'pages'/row['slideId']/'template.json'
        ready=file.is_file() and read_json(file).get('blueprintRevision')==row['blueprintRevision']
        rows.append(dict(row,filled=ready))
    if sid and not rows:raise ValueError('本次交接中没有该页。')
    return dict(workflow=saved['workflow'],pages=rows)
