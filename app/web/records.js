"use strict";
const recordNames={agent:'AI 制作与修改',upload:'导入资料','outline-create':'生成大纲','outline-chat':'讨论大纲','outline-save':'保存大纲','office-import':'导入桌面修改稿',render:'Office 导出',build:'构建预览','ai-revise':'框选修改','ai-apply':'应用修改',patch:'页面调整','template-analyze':'模板标注'};
const recordStates={completed:'已完成',running:'执行中',failed:'未完成',interrupted:'已中断',paused:'已暂停',attention:'待处理',waiting_credentials:'等待模型',waiting_environment:'等待环境',waiting_input:'等待补充',cancelled:'已取消',needs_reconcile:'文稿已变化',completed_with_history:'已结束 · 留有告警',not_run:'本次未执行',error:'需处理',blocked:'受阻'};
let recordTasks=[],selectedRecord=null,recordStage=new Map(),recordRevision='',recordFetch=0,recordListSignature='';
const recordPages=new Map(),recordOpenSteps=new Map(),recordAllSteps=new Map();
function recordStatus(value){return recordStates[value]||value||'未记录';}
function recordTime(value){return value?new Intl.DateTimeFormat('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',timeZone:'Asia/Shanghai'}).format(new Date(value)):'';}
function recordBadge(value){const span=node('span',recordStatus(value),'record-badge');span.dataset.status=value;return span;}
function recordLink(label,href){const link=node('a',label,'record-link');link.href=href;return link;}

async function drawRecordLibrary(){
  recordTasks=await json(prefix+'/api/agent/runs');
  el('record-task-count').textContent=recordTasks.length+' 条';
  paintRecordList();
  if(!selectedRecord||!recordTasks.some(t=>t.id===selectedRecord))selectedRecord=recordTasks[0]?.id;
  if(selectedRecord)await selectRecord(selectedRecord);
}
function paintRecordList(){
  const query=(el('record-search')?.value||'').toLowerCase(),filter=el('record-filter')?.value||'all';
  const tasks=recordTasks.filter(t=>(!query||[t.goal,t.message,t.id,recordNames[t.action]].join(' ').toLowerCase().includes(query))&&(filter==='all'||filter==='agent'&&t.action==='agent'||filter==='completed'&&t.status==='completed'||filter==='issues'&&!['completed','running','cancelled'].includes(t.status)));
  const list=el('recent-task-list'),signature=JSON.stringify([tasks.map(t=>[t.id,t.status,t.message,t.updatedAt]),selectedRecord,query,filter]);if(signature===recordListSignature)return;recordListSignature=signature;const focused=list.contains(document.activeElement)?document.activeElement.dataset.runId:null;list.replaceChildren();
  for(const task of tasks){
    const button=node('button',undefined,'record-task');button.type='button';button.dataset.runId=task.id;button.setAttribute('aria-pressed',String(task.id===selectedRecord));
    const top=node('span',undefined,'record-task-top');top.append(node('span',task.parentRunId?'第 '+task.roundNumber+' 轮修改':recordNames[task.action]||task.action),recordBadge(task.status));
    button.append(top,node('strong',task.goal||task.message||task.stage),node('span',recordTime(task.updatedAt)+' · '+task.id.slice(0,6),'record-task-time'));
    button.addEventListener('click',()=>selectRecord(task.id));list.append(button);
  }
  if(!tasks.length)list.append(node('p','没有匹配的任务记录。','record-empty'));if(focused)list.querySelector('[data-run-id="'+focused+'"]')?.focus({preventScroll:true});
}
async function selectRecord(id,scroll=false){
  const task=recordTasks.find(t=>t.id===id);const changed=id!==selectedRecord;selectedRecord=id;paintRecordList();
  if(!changed&&task&&task.status!=='running'&&recordRevision===id+':'+task.revision)return;
  const seq=++recordFetch,target=el('record-detail');
  if(changed)target.replaceChildren(node('p','正在读取阶段与产物…','record-empty'));
  try{const trace=await json(prefix+'/api/agent/runs/'+id+'/trace');if(seq!==recordFetch)return;recordRevision=id+':'+trace.revision;renderRecordDetail(trace,target);if(scroll)target.scrollIntoView({block:'start'});}
  catch(error){if(seq===recordFetch){recordRevision='';target.replaceChildren(node('p',error.message,'record-error'));}}
}
function recordMetric(label,value){const box=node('div');box.append(node('strong',String(value)),node('span',label));return box;}
function frozenSkill(skill,invoked){
  const button=node('button',undefined,'record-skill');button.type='button';button.append(node('strong',skill.title),node('code',skill.ref),node('span',invoked?'实际调用':'阶段配置'));
  button.addEventListener('click',()=>{
    const dialog=node('dialog',undefined,'record-method-dialog'),head=node('div',undefined,'record-dialog-head'),close=node('button','关闭');close.type='button';close.addEventListener('click',()=>dialog.close());head.append(node('h2',skill.title),close);
    const body=node('div',undefined,'record-method-body');body.append(node('code',skill.ref),node('p','本任务保存的 Skill 正文。阶段配置不等于本次已调用。','muted'),node('pre',skill.instructions||'旧记录未保存方法正文。'));
    dialog.append(head,body);document.body.append(dialog);dialog.addEventListener('close',()=>dialog.remove());dialog.showModal();
  });return button;
}
function recordImage(page,label){
  const box=node('div',undefined,'record-image-panel');box.append(node('h4',label));
  const button=node('button',undefined,'record-image-button');button.type='button';button.setAttribute('aria-label','放大'+label);const img=node('img');img.alt=label+'：'+(page.title||page.slideId);img.src=prefix+page.url;img.loading='lazy';button.append(img);
  button.addEventListener('click',()=>{const dialog=node('dialog',undefined,'record-image-dialog'),head=node('div',undefined,'record-dialog-head'),close=node('button','关闭');close.type='button';close.addEventListener('click',()=>dialog.close());head.append(node('strong',page.title||page.slideId),close);const large=img.cloneNode();dialog.append(head,large);document.body.append(dialog);dialog.addEventListener('close',()=>dialog.remove());dialog.showModal();});box.append(button);return box;
}
function recordEffects(trace,stage){
  const report=trace.polish||trace.visualEvidence,rounds=(report?.visualRounds||[]).filter(r=>r.images?.length),box=node('section',undefined,'record-effects');
  box.append(node('h4','实际效果'));
  if(!rounds.length){box.append(node('p','这条记录没有保存实际页图。完成制作与导图后，可在这里查看；不会用示意图代替。','record-empty'));return box;}
  const first=rounds[0],last=rounds.at(-1),compare=stage==='refinement'&&rounds.length>1,select=node('select');select.setAttribute('aria-label','选择效果页面');
  for(const page of last.images){const option=node('option',page.title||page.slideId);option.value=page.slideId;select.append(option);}
  const pageKey=trace.runId+':'+stage;if([...select.options].some(o=>o.value===recordPages.get(pageKey)))select.value=recordPages.get(pageKey);const controls=node('div',undefined,'record-effects-controls');controls.append(select,node('span',report.renderer+' · '+rounds.length+' 轮实图','muted'));box.append(controls);
  const pictures=node('div',undefined,compare?'record-compare':'record-final-image');
  const findings=node('div',undefined,'record-findings');
  const draw=()=>{pictures.replaceChildren();findings.replaceChildren();const id=select.value;
    if(compare){const before=first.images.find(p=>p.slideId===id);if(before)pictures.append(recordImage(before,'修改前 · 第 '+first.round+' 轮'));}
    const current=(stage==='production'?first:last).images.find(p=>p.slideId===id);if(current)pictures.append(recordImage(current,stage==='production'?'首轮成稿':'当前结果 · 第 '+last.round+' 轮'));
    const review=report.reviews?.[id];if(review?.summary)findings.append(node('p',review.summary));
    const problems=(report.remainingIssues||[]).filter(i=>i.slideId===id);for(const issue of problems)findings.append(node('p',(issue.category==='delivery'?'交付核验：':issue.category==='fact'?'事实核对：':'')+issue.problem+' → '+issue.fix,'record-error'));
    const evidence=report.deliveryEvidence;if(evidence){const checks=[evidence.export?.sameBuildPptxPdfAndImages?'PPTX / PDF 同版已核对':'同版导出待核对'];if(evidence.comparison?.status==='compared'){checks.push(evidence.comparison.speakerNotes?.status==='compared'?(evidence.comparison.speakerNotes.allUnchanged?'讲稿保持':'讲稿有变化'):'讲稿保持情况待核对');if(evidence.comparison.outsideScopeSvgUnchanged!==null)checks.push(evidence.comparison.outsideScopeSvgUnchanged?'其他页面设计源保持':'其他页面设计源待核对');}findings.append(node('p',checks.join(' · '),'muted'));}
    const changes=(trace.polishChanges||report.changes||[]).filter(c=>c.slideId===id);if(changes.length)findings.append(node('p','已记录 '+changes.length+' 次针对性修改 · '+changes.reduce((n,c)=>n+(c.operations||0),0)+' 项操作','muted'));
    if(!trace.polish)findings.append(node('p',report.note,'muted'));
    else if(!problems.length)findings.append(node('p','本轮模型未记录剩余问题；视觉效果仍以实际页图为准。','muted'));
  };select.addEventListener('change',()=>{recordPages.set(pageKey,select.value);draw();});draw();box.append(pictures,findings);return box;
}
function recordRequests(requests){
  const list=node('div',undefined,'record-requests');
  for(const r of requests){const row=node('div',undefined,'record-request'),usage=r.usage||{},tokens=usage.total_tokens??usage.totalTokens;
    row.append(node('strong',r.model),node('span',[r.host,r.protocol,r.role,r.status==='returned'?'已返回':r.status,r.seconds===null?null:r.seconds+'s',tokens===undefined?null:tokens.toLocaleString()+' token'].filter(Boolean).join(' · ')));
    row.title=r.id;list.append(row);}
  return list;
}
function recordFlow(trace){
  const flow=trace.executionFlow,box=node('section',undefined,'record-flow');if(!flow)return box;
  const head=node('div',undefined,'record-flow-heading');head.append(node('h3','任务调度'),node('span',flow.driverTitle,'record-driver'));box.append(head);
  box.append(node('p','提交与冻结输入 → 智能体决策 → 工具执行 → 结果收据 → 继续、修复或交付','record-flow-route'));
  const stats=node('p',undefined,'record-flow-stats'),usage=trace.usage?.returnedUsage||{},tokens=usage.total_tokens??usage.totalTokens;
  const elapsed=trace.status==='completed'&&trace.createdAt&&trace.updatedAt?Math.round((new Date(trace.updatedAt)-new Date(trace.createdAt))/1000):null;
  stats.textContent=[elapsed===null?null:elapsed+'s 任务历时（含等待）',tokens===undefined?null:tokens.toLocaleString()+' 个已报告 token',trace.activeSeconds===undefined?null:Math.round(trace.activeSeconds)+'s 已记活跃耗时',flow.requests.filter(r=>r.role==='image').length+' 次生图服务请求'].filter(Boolean).join(' · ');box.append(stats);
  const details=node('details',undefined,'record-provider-detail');details.append(node('summary','决策调度 / 未归属阶段的模型请求 · '+flow.unassignedRequests.length+' 次'),node('p',flow.note,'muted'),recordRequests(flow.unassignedRequests));box.append(details);
  return box;
}
function recordStageReviews(trace,stage){
  const box=node('section',undefined,'record-reviews');box.append(node('h4','阶段 / 轮次审核'));
  if(!stage.reviews?.length){box.append(node('p','本阶段没有单独的审核收据；工具检查与历史诊断仍可在下面查看。','muted'));return box;}
  for(const review of stage.reviews){
    const row=node('details',undefined,'record-step'),heading=node('summary');heading.append(node('span','第 '+review.round+' 轮 · '+(review.status==='passed'?'声明通过':'有待返修项')+' · '+review.findings.length+' 项发现'),node('span',recordTime(review.createdAt),'muted'));row.append(heading,node('p',review.summary));
    for(const finding of review.findings)row.append(node('p',(finding.slideId?finding.slideId+' · ':'')+finding.problem+' → '+finding.fix,finding.severity==='blocking'?'record-error':'muted'));
    row.append(node('p','制作智能体 '+review.model+' · 声明审核 '+review.reviewedSlides.length+' 页 · 当前版本页图工具已读取 '+Object.keys(review.pageImagesRead).length+' 页','muted'));
    row.append(node('p',review.note+(review.projectToken!==trace.expectedToken?' 对应历史项目版本。':''),'muted'));const key=trace.runId+':review:'+stage.id+':'+review.round;row.open=recordOpenSteps.get(key)||false;row.addEventListener('toggle',()=>recordOpenSteps.set(key,row.open));box.append(row);
  }return box;
}
function renderRecordDetail(trace,target){
  target.dataset.runId=trace.runId;target.dataset.revision=trace.revision;
  const header=node('header',undefined,'record-detail-header'),label=node('div',undefined,'record-kicker');label.append(node('span',recordNames[trace.action]||trace.action),recordBadge(trace.status),node('code',trace.runId.slice(0,8)));const title=trace.goal||trace.result?.summary||recordNames[trace.action]||'执行记录';header.append(label,node('h2',title.length>64?title.slice(0,64)+'…':title));if(title.length>64){const more=node('details',undefined,'record-goal');more.append(node('summary','查看本次完整要求'),node('p',title));header.append(more);}
  if(trace.error?.hint)header.append(node('p',trace.error.hint,'record-error'));
  const metrics=node('div',undefined,'record-metrics'),steps=(trace.stageTrace||[]).flatMap(s=>s.steps),report=trace.polish;
  const savedPages=new Set((report?.visualRounds||trace.visualEvidence?.visualRounds||[]).flatMap(r=>(r.images||[]).map(p=>p.slideId))).size;
  metrics.append(recordMetric('已保存步骤',steps.filter(s=>s.status==='completed').length),recordMetric('模型请求',trace.usage?.requests??'—'),recordMetric('已存实际页图',savedPages),recordMetric(report?'复查待处理项':'阶段审核收据',report?report.remainingIssues.length:(trace.stageReviews||[]).length));header.append(metrics);
  const actions=node('div',undefined,'record-detail-actions');
  if(trace.buildId){actions.append(recordLink('下载 PPTX',prefix+'/artifacts/'+encodeURIComponent(trace.buildId)+'/deck.pptx'));if(trace.officeReport){const render=trace.officeReport.replaceAll('\\','/').split('/').at(-2);actions.append(recordLink('下载 PDF',prefix+'/artifacts/'+trace.buildId+'/deck.pdf?render='+encodeURIComponent(render)));}}
  if(trace.execution?.canResume){const button=node('button','从进度继续');button.type='button';button.disabled=busy||controlInFlight;button.addEventListener('click',async()=>controlTask('resume',await json(prefix+'/api/agent/runs/'+trace.runId)));actions.append(button);}if(trace.parentRunId){const previous=node('button','查看上一轮');previous.type='button';previous.addEventListener('click',()=>selectRecord(trace.parentRunId));actions.append(previous);}for(const follow of trace.followups||[]){const next=node('button','第 '+follow.roundNumber+' 轮 · '+recordStatus(follow.status));next.type='button';next.addEventListener('click',()=>selectRecord(follow.id));actions.append(next);}header.append(actions);
  const layout=node('div',undefined,'record-stage-layout'),rail=node('nav',undefined,'record-stage-rail');rail.setAttribute('aria-label','执行阶段');const content=node('div',undefined,'record-stage-content');
  const stages=trace.stageTrace||[];let selected=recordStage.get(trace.runId)||stages.find(s=>s.status==='running')?.id||stages.find(s=>s.status==='error'||s.status==='attention')?.id||stages.find(s=>['completed','completed_with_history'].includes(s.status))?.id||'production';
  const draw=()=>{rail.replaceChildren();content.replaceChildren();
    for(const [i,stage] of stages.entries()){const button=node('button',undefined,'record-stage');button.type='button';button.dataset.stage=stage.id;button.setAttribute('aria-pressed',String(selected===stage.id));button.append(node('span',String(i+1).padStart(2,'0'),'record-stage-number'),node('strong',stage.title),node('span',recordStatus(stage.status),'record-stage-state'),node('span',stage.steps.length+' 步 · '+(stage.providerRequests||[]).length+' 请求','record-stage-count'));button.addEventListener('click',()=>{selected=stage.id;recordStage.set(trace.runId,selected);draw();});rail.append(button);}
    const stage=stages.find(s=>s.id===selected);if(!stage){content.append(node('p','旧记录没有可解析的阶段明细。','record-empty'));return;}
    const heading=node('div',undefined,'record-stage-heading');heading.append(node('h3',stage.title),recordBadge(stage.status));content.append(heading);
    const input=trace.inputSummary||{},context=node('p',undefined,'record-context');context.textContent=[input.filename,input.model,input.outlinePages?input.outlinePages+' 页大纲':null,...(input.templates||[]).map(p=>p.title+' r'+p.revision)].filter(Boolean).join(' · ');if(context.textContent)content.append(context);
    if(trace.driver==='codex')content.append(recordStageReviews(trace,stage));if(stage.historicalIssues)content.append(node('p','最终任务已完成；此阶段保留 '+stage.historicalIssues+' 条此前失败或告警，最新审核见轮次收据。','muted'));
    if(stage.status==='not_run')content.append(node('p','本次任务未执行这个阶段。资料上传和大纲讨论可能保存在独立任务中，可从左侧记录选择。','record-empty'));
    if(stage.providerRequests?.length){const requests=node('details',undefined,'record-provider-detail');requests.append(node('summary','阶段模型与服务请求 · '+stage.providerRequests.length+' 次'),recordRequests(stage.providerRequests));content.append(requests);}
    const methods=node('details',undefined,'record-methods');methods.append(node('summary','Skill 与方法 · '+stage.configuredSkills.length+' 项配置 / '+stage.invocations.length+' 次工具调用'));const called=new Set(stage.invocations.map(a=>a.skillRef));
    if(stage.configuredSkills.length){const list=node('div',undefined,'record-skills');for(const skill of stage.configuredSkills)list.append(frozenSkill(skill,called.has(skill.ref)));methods.append(list);}else methods.append(node('p','此阶段没有冻结的 Skill 配置。','muted'));
    for(const action of stage.invocations){const line=node('p',undefined,'record-invocation');line.append(node('strong',action.toolTitle+' · '+recordStatus(action.status)),node('span',action.reason||action.message||''));methods.append(line);}content.append(methods);
    if(stage.id==='design'&&trace.design){const design=node('section',undefined,'record-design');design.append(node('h4','实际设计方案'),node('p',trace.design.rationale||trace.design.visualStyle||''));const palette=node('div',undefined,'record-palette');for(const [name,color] of Object.entries(trace.design.palette||{})){if(!/^#[0-9a-f]{6}$/i.test(color))continue;const chip=node('span',undefined,'record-color');chip.style.backgroundColor=color;chip.title=name+' '+color;chip.setAttribute('aria-label',chip.title);palette.append(chip);}design.append(palette);for(const page of trace.design.pages||[]){const detail=node('details');detail.append(node('summary',page.slideId+' · 查看构图与表达'),node('p',page.visualBlueprint||''));design.append(detail);}content.append(design);}
    if(['production','refinement','delivery'].includes(stage.id)&&stage.status!=='not_run')content.append(recordEffects(trace,stage.id));
    const quality=trace.exportQuality||trace.result?.quality;if(stage.id==='delivery'&&quality){const checks=node('section',undefined,'record-checks');checks.append(node('h4','文件与 Office 核对'));for(const check of quality.checks.filter(c=>['build_structure','office'].includes(c.name))){checks.append(node('p',(check.name==='office'?'Office 导出证据':'文件结构')+' · '+({passed:'已通过',failed:'需处理',not_run:'未检查'}[check.status]||check.status)),node('p',check.message,'muted'));}if(!trace.exportQualityCurrent&&!trace.result?.qualityCurrent)checks.append(node('p','对应本任务保存版本；当前文稿可能已更新。','muted'));content.append(checks);}
    const trail=node('section',undefined,'record-step-section');trail.append(node('h4','工具与执行步骤'));
    if(!stage.steps.length)trail.append(node('p','没有保存内部步骤收据；不能据此推断工具已执行。','muted'));
    const stepRows=[],allKey=trace.runId+':'+stage.id;for(const [index,step] of stage.steps.entries()){const row=node('details',undefined,'record-step'),summary=node('summary'),label=node('span',undefined,'record-step-label');label.append(node('strong',step.title+(step.pageTitle?' · '+step.pageTitle:step.slideId?' · '+step.slideId:'')));if(step.service)label.append(node('small',(step.tool?step.tool+' → ':'')+step.service));summary.append(label,recordBadge(step.status),node('time',step.seconds===undefined?'':step.seconds+'s'));row.append(summary);const meta=node('div',undefined,'record-step-meta');meta.append(node('p',String(step.outcome||'本步骤尚未返回完整结果。')),node('p','保存产物 '+step.fileCount+' 项 · '+recordTime(step.startedAt),'muted'),node('code',step.id));for(const failure of step.failures||[])meta.append(node('p','历史失败 · '+failure.message,'record-error'));if(step.providerRequests?.length)meta.append(recordRequests(step.providerRequests));row.append(meta);const stepKey=trace.runId+':'+step.id;row.open=recordOpenSteps.get(stepKey)||false;row.addEventListener('toggle',()=>recordOpenSteps.set(stepKey,row.open));row.hidden=index>=6&&!recordAllSteps.get(allKey);stepRows.push(row);trail.append(row);}if(stage.steps.length>6){const more=node('button',recordAllSteps.get(allKey)?'收起详细步骤':'展开全部 '+stage.steps.length+' 个步骤');more.type='button';more.setAttribute('aria-expanded',String(recordAllSteps.get(allKey)||false));more.addEventListener('click',()=>{const open=more.getAttribute('aria-expanded')!=='true';recordAllSteps.set(allKey,open);stepRows.forEach((row,index)=>row.hidden=!open&&index>=6);more.setAttribute('aria-expanded',String(open));more.textContent=open?'收起详细步骤':'展开全部 '+stage.steps.length+' 个步骤';});trail.append(more);}if(stage.status==='completed'&&stage.steps.some(s=>s.status==='attention'))trail.append(node('p','步骤保留当轮发现，阶段状态依据最终结果；可对照修改前后页图查看。','muted'));content.append(trail);
  };draw();layout.append(rail,content);
  const raw=node('details',undefined,'record-technical');raw.append(node('summary','原始决策、用量与诊断'));let loaded=false;raw.addEventListener('toggle',()=>{if(raw.open&&!loaded){loaded=true;const box=node('div');renderLegacyTaskTrace(trace,box);raw.append(box);}});
  target.replaceChildren(header,recordFlow(trace),layout,raw);
}
document.addEventListener('DOMContentLoaded',()=>{el('record-status-expand')?.addEventListener('click',event=>{const open=el('task-panel').classList.toggle('record-status-open');event.currentTarget.setAttribute('aria-expanded',String(open));event.currentTarget.textContent=open?'收起执行摘要':'展开执行摘要';});for(const id of ['record-search','record-filter'])el(id)?.addEventListener(id==='record-search'?'input':'change',paintRecordList);});
