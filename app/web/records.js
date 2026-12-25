"use strict";
const recordNames={agent:'AI 制作与修改',upload:'导入资料','outline-create':'生成大纲','outline-chat':'讨论大纲','outline-save':'保存大纲','office-import':'导入桌面修改稿',render:'Office 导出',build:'构建预览','ai-revise':'框选修改','ai-apply':'应用修改',patch:'页面调整','template-analyze':'模板标注'};
const recordStates={completed:'已完成',running:'执行中',failed:'未完成',interrupted:'已中断',paused:'已暂停',attention:'待处理',waiting_credentials:'等待模型',waiting_environment:'等待环境',waiting_input:'等待补充',cancelled:'已取消',needs_reconcile:'文稿已变化',completed_with_history:'已结束 · 留有告警',not_run:'本次未执行',error:'需处理',blocked:'受阻',unknown:'未证实结束',recorded:'有记录',referenced:'已引用'};
let recordTasks=[],selectedRecord=null,recordStage=new Map(),recordRevision='',recordFetch=0,recordListSignature='';
const recordPages=new Map(),recordOpenSteps=new Map(),recordAllSteps=new Map();
function recordDisplay(value){if(value==='needs_attention')return '检查需处理，见具体发现';return String(value??'').replace(/\b(?:[0-9a-f]{32,}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\b/gi,'[内部标识已隐藏]');}
function recordStatus(value){return recordStates[value]||value||'未记录';}
function recordTime(value){return value?new Intl.DateTimeFormat('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',timeZone:'Asia/Shanghai'}).format(new Date(value)):'';}
function recordBadge(value){const span=node('span',recordStatus(value),'record-badge');span.dataset.status=value;return span;}
function recordLink(label,href){const link=node('a',label,'record-link');link.href=href;return link;}

async function drawRecordLibrary(){
  recordTasks=await json(prefix+'/api/agent/runs');
  el('record-task-count').textContent=recordTasks.length+' 条';
  if(!selectedRecord||!recordTasks.some(t=>t.id===selectedRecord))selectedRecord=(recordTasks.find(t=>t.action==='agent')||recordTasks[0])?.id;
  paintRecordList();
  paintRecordPortfolio();
  if(selectedRecord)await selectRecord(selectedRecord);
}
function paintRecordList(){
  const query=(el('record-search')?.value||'').toLowerCase(),filter=el('record-filter')?.value||'all';
  const includeRaw=!!el('record-include-raw')?.checked,seenFlows=new Set();const choices=recordTasks.filter(t=>{if(includeRaw)return true;if(t.action!=='agent')return false;const key=t.rootRunId||t.id;if(seenFlows.has(key))return false;seenFlows.add(key);return true;});const tasks=choices.filter(t=>(!query||[t.goal,t.message,t.id,recordNames[t.action]].join(' ').toLowerCase().includes(query))&&(filter==='all'||filter==='agent'&&t.action==='agent'||filter==='completed'&&t.status==='completed'||filter==='issues'&&!['completed','running','cancelled'].includes(t.status)));
  const list=el('recent-task-list'),signature=JSON.stringify([tasks.map(t=>[t.id,t.status,t.message,t.updatedAt]),selectedRecord,query,filter,includeRaw]);if(signature===recordListSignature)return;recordListSignature=signature;const focused=list.contains(document.activeElement)?document.activeElement.dataset.runId:null;list.replaceChildren();
  for(const task of tasks){
    const button=node('button',undefined,'record-task');button.type='button';button.dataset.runId=task.id;button.setAttribute('aria-pressed',String(task.id===selectedRecord));
    const top=node('span',undefined,'record-task-top');top.append(node('span',task.parentRunId?'第 '+task.roundNumber+' 轮修改':recordNames[task.action]||task.action),recordBadge(task.status));
    button.append(top,node('strong',task.goal||task.message||task.stage),node('span',recordTime(task.updatedAt),'record-task-time'));
    button.addEventListener('click',()=>selectRecord(task.id));list.append(button);
  }
  if(!tasks.length)list.append(node('p','没有匹配的任务记录。','record-empty'));if(focused)list.querySelector('[data-run-id="'+focused+'"]')?.focus({preventScroll:true});
}
async function selectRecord(id,scroll=false){
  const task=recordTasks.find(t=>t.id===id);const changed=id!==selectedRecord;selectedRecord=id;const current=el('record-current-label');if(current)current.textContent=task?recordStatus(task.status)+' · '+(recordNames[task.action]||'制作记录'):'选择制作记录';if(changed)document.querySelector('.ops-task-switcher')?.removeAttribute('open');paintRecordList();
  if(!changed&&task&&task.status!=='running'&&recordRevision===id+':'+task.revision+':'+state.token)return;
  const seq=++recordFetch,target=el('record-detail');
  if(changed)target.replaceChildren(node('p','正在读取阶段与产物…','record-empty'));
  try{const [trace,graph]=await Promise.all([json(prefix+'/api/agent/runs/'+id+'/trace'),json(prefix+'/api/agent/runs/'+id+'/graph')]);trace.graph=graph;if(seq!==recordFetch)return;if(!changed&&(recordRevision===id+':'+trace.revision+':'+state.token||opsViews.get(id)?.dragging))return;recordRevision=id+':'+trace.revision+':'+state.token;renderRecordDetail(trace,target);if(scroll)target.scrollIntoView({block:'start'});}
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
  box.append(node('h4','实际效果'),node('p','对应本任务保存版本','muted'));
  if(!rounds.length){box.append(node('p',report?.warnings?.length?'保存的页图证据无法读取或校验，请检查导出记录。':'这条记录没有保存实际页图。完成制作与导图后，可在这里查看；不会用示意图代替。','record-empty'));return box;}
  const first=rounds[0],last=rounds.at(-1),compare=stage!=='production'&&rounds.length>1,select=node('select');select.setAttribute('aria-label','选择效果页面');
  for(const page of last.images){const option=node('option',page.title||page.slideId);option.value=page.slideId;select.append(option);}
  const pageKey=trace.runId+':'+stage;if([...select.options].some(o=>o.value===recordPages.get(pageKey)))select.value=recordPages.get(pageKey);const controls=node('div',undefined,'record-effects-controls');controls.append(select,node('span',report.renderer+' · '+rounds.length+' 轮实图','muted'));box.append(controls);
  const pictures=node('div',undefined,compare?'record-compare':'record-final-image');
  const findings=node('div',undefined,'record-findings');
  const draw=()=>{pictures.replaceChildren();findings.replaceChildren();const id=select.value;
    if(compare){const before=first.images.find(p=>p.slideId===id);if(before)pictures.append(recordImage(before,first.baseline?'原版基线':'修改前 · 第 '+first.round+' 轮'));}
    const currentRound=stage==='production'?first:last,current=currentRound.images.find(p=>p.slideId===id);if(current)pictures.append(recordImage(current,currentRound.buildId===trace.inheritedPreflight?.buildId?'继承稿预检（尚非修复结果）':stage==='production'?(first.baseline?'原版基线':'首轮成稿'):'本任务保存结果 · 第 '+last.round+' 轮'));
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
function recordDuration(value){if(value==null||!Number.isFinite(value))return '—';if(value<60)return value.toFixed(value<10?1:0)+'s';return Math.floor(value/60)+'m '+Math.round(value%60)+'s';}

const opsViews=new Map(),opsEvidence=new Map();
const opsMethodStates={frozen:'已冻结',prepared:'已备载',loaded:'已加载',requested:'已请求',invoked:'显式调用'};
function opsOrderSteps(steps){
  const byParent=new Map(),ids=new Set(steps.map(s=>s.id));for(const step of steps){const key=ids.has(step.parentStepId)?step.parentStepId:null;if(!byParent.has(key))byParent.set(key,[]);byParent.get(key).push(step);}
  const ordered=[];function append(parent){const items=byParent.get(parent)||[];items.sort((a,b)=>a.callOrder!=null&&b.callOrder!=null?a.callOrder-b.callOrder:String(a.lastStartedAt||a.startedAt||'').localeCompare(String(b.lastStartedAt||b.startedAt||'')));for(const step of items){ordered.push(step);append(step.id);}}
  append(null);return ordered;
}
function opsLabel(text,kind='neutral'){const badge=node('span',text,'ops-label');badge.dataset.kind=kind;return badge;}
function opsCard(title,subtitle){const card=node('section',undefined,'ops-card'),head=node('div',undefined,'ops-card-heading');head.append(node('h3',title));if(subtitle)head.append(node('span',subtitle));card.append(head);return card;}
function opsDriverName(value){return {codex:'Codex CLI → PPT MCP',studio:'原生 Agent（历史）'}[value]||value;}
function opsStyleEvidence(evidence){
  const card=opsCard('首稿风格证据','冻结输入、已保存设计与制作收据分别记录');card.classList.add('ops-style-evidence');
  const facts=node('dl',undefined,'ops-style-facts'),saved=evidence.savedDesign||{},driver=evidence.driver||{},preference=evidence.preference;
  const row=(label,value)=>{const item=node('div');item.append(node('dt',label),node('dd',value));facts.append(item);};
  const templateName=template=>(template.title?template.title+' · ':'')+template.id+(template.revision==null?' · revision 未记录':'@'+template.revision);
  row('当次产品版本',evidence.productVersion||'未冻结记录');
  row('冻结工作流',evidence.workflowRef||'未记录');
  row('请求 / 配置驱动',[driver.requested,driver.configured].filter(Boolean).join(' / ')||'未记录');
  row('执行驱动',driver.actual?opsDriverName(driver.actual):'尚无执行凭据');
  const palette=evidence.frozenPalette;
  row('冻结模板候选',evidence.templates?.length?evidence.templates.map(templateName).join('；'):palette?.mode==='local-profile'?'自由构图':'未记录');
  if(palette)row('首稿配色依据',[palette.title||(palette.mode==='template'?'沿用所选原版':'本地色板'),palette.reason].filter(Boolean).join(' · '));
  row('用户构图偏好',preference?(preference.title||preference.id)+(preference.source==='saved request'?' · 仅请求记录':' · 冻结合同'+(preference.revision==null?'':' r'+preference.revision)):'旧任务未记录');
  row('已保存设计风格',saved.visualStyle||'未记录');
  if(saved.template)row('设计选用模板',templateName(saved.template));
  const production=evidence.production||[];
  row('成功制作收据',production.length?production.map(p=>(p.slideId||'页面未记录')+' · '+(p.mode==='svg-native'?'SVG 原生':'原版适配')).join('；'):'尚无页面制作成功收据');
  card.append(facts);
  if(saved.rationale){const reason=node('div',undefined,'ops-style-rationale');reason.append(node('strong','已保存设计理由'),node('p',saved.rationale));if(saved.source)reason.append(node('code',saved.source));card.append(reason);}
  const sources=[...(driver.evidence||[]),...production.map(p=>p.stepId)];
  if(sources.length){const details=node('details');details.append(node('summary','查看执行证据来源'),node('code',[...new Set(sources)].join(' · ')));card.append(details);}
  card.append(node('p','偏好与设计说明不等于已执行；制作收据不代表成品视觉已通过。','ops-tab-note'));
  return card;
}
function opsMethods(trace){
  if(trace.methodTrace)return trace.methodTrace;
  const values=new Map();for(const stage of trace.stageTrace||[])for(const method of stage.configuredSkills||[]){
    const current=values.get(method.ref)||{...method,state:'frozen',stageIds:[],boundSteps:[],tools:[]};current.stageIds.push(stage.id);values.set(method.ref,current);
  }return [...values.values()];
}
function opsMethodButton(method){const button=frozenSkill(method,method.state==='invoked');button.classList.add('ops-method-button');button.querySelector(':scope > span').textContent=opsMethodStates[method.state]||'状态未知';return button;}
function paintRecordPortfolio(){
  const target=el('record-portfolio');if(!target)return;
  const latest=el('task-panel')?.parentElement;if(latest)latest.hidden=!state?.job||['completed','cancelled'].includes(state.job.status);
  const running=recordTasks.filter(t=>t.status==='running').length,issues=recordTasks.filter(t=>!['completed','running','cancelled'].includes(t.status)).length;
  target.textContent='最近 '+recordTasks.length+' 条 · 运行中 '+running+' · 待处理 '+issues;
}
function renderRecordDetail(trace,target){
  target.dataset.runId=trace.runId;target.dataset.revision=trace.revision;
  const stages=trace.stageTrace||[],flow=trace.executionFlow||{},observation=flow.observability||{},requests=flow.requests||[];
  const steps=opsOrderSteps(stages.flatMap(stage=>stage.steps.map(step=>({...step,stageTitle:stage.title,stageId:stage.id}))));
  const methods=opsMethods(trace),stageName=id=>stages.find(s=>s.id===id)?.title||id||'未归属';
  const findings=[...(observation.findings||[]),...(trace.receiptFindings||[])];
  for(const review of trace.stageReviews||[])for(const finding of review.findings||[])findings.push({...finding,stageId:review.stageId,stepId:review.stepId,historical:review.latestInStage===false||review.currentProject===false,title:(finding.slideId?finding.slideId+' · ':'')+'阶段审核发现',message:finding.problem,source:'制作智能体声明 · 第 '+review.round+' 轮'+(review.latestInStage===false?' · 后续已有新审核':'')+(review.currentProject===false?' · 项目版本已变化（不表示问题已解决）':'')});
  for(const finding of trace.polish?.remainingIssues||[])findings.push({...finding,historical:trace.exportQualityCurrent===false,title:finding.slideId||'成稿问题',message:finding.problem});
  if(trace.error?.hint&&!findings.some(f=>f.message===trace.error.hint))findings.unshift({title:'任务异常',message:trace.error.hint,historical:false});
  let ui=opsViews.get(trace.runId);
  if(!ui){ui={tab:'calls',stage:'all',query:'',filter:'all',step:findings.find(f=>f.stepId)?.stepId||steps.at(-1)?.id,kind:'step',io:'overview'};opsViews.set(trace.runId,ui);}
  const root=node('div',undefined,'ops-control-room record-console');
  const header=node('header',undefined,'ops-run-header'),identity=node('div'),kicker=node('div',undefined,'ops-run-kicker');
  kicker.append(node('span','任务记录'),recordBadge(trace.status));
  const goal=trace.goal||trace.result?.summary||recordNames[trace.action]||'执行记录';identity.append(kicker,node('h2',goal.length>100?goal.slice(0,100)+'…':goal));if(goal.length>100){const details=node('details',undefined,'ops-goal-details');details.append(node('summary','查看完整任务目标'),node('p',goal));identity.append(details);}
  const route=trace.executionRoute||flow.route,meta=node('div',undefined,'ops-run-meta');
  const styleEvidence=trace.styleEvidence||trace.graph?.nodes?.find(n=>n.type==='task')?.styleEvidence;
  meta.append(opsLabel(route?.title||recordNames[trace.action]||'历史任务','route'),node('span',trace.action==='agent'?(styleEvidence?.driver?.actual?'执行驱动：'+opsDriverName(styleEvidence.driver.actual):'执行驱动未记录'):flow.driverTitle||'旧记录未保存驱动'),node('code',trace.workflow?.ref||trace.stageMethods?.workflowRef||'工作流未记录'));
  identity.append(meta);if(trace.readOnlyReason)identity.append(node('p',recordDisplay(trace.readOnlyReason),'ops-readonly-note'));const actions=node('div',undefined,'ops-run-actions');
  if(trace.workflowWarning)identity.append(node('p',trace.workflowWarning,'ops-readonly-note'));
  if(trace.buildId)actions.append(recordLink('下载 PPTX',prefix+'/artifacts/'+encodeURIComponent(trace.buildId)+'/deck.pptx'));
  if(trace.officeReport&&trace.buildId){const render=trace.officeReport.replaceAll('\\','/').split('/').at(-2);actions.append(recordLink('下载 PDF',prefix+'/artifacts/'+trace.buildId+'/deck.pdf?render='+encodeURIComponent(render)));}
  const refresh=node('button','刷新记录');refresh.type='button';refresh.addEventListener('click',()=>{recordRevision='';selectRecord(trace.runId);});actions.append(refresh);header.append(identity,actions);root.append(header);
  if(styleEvidence)root.append(opsStyleEvidence(styleEvidence));
  if(trace.execution?.canResume){const resume=node('button','继续此任务');resume.type='button';resume.disabled=busy||controlInFlight;resume.addEventListener('click',async()=>controlTask('resume',await json(prefix+'/api/agent/runs/'+trace.runId)));actions.append(resume);}
  if(trace.parentRunId){const previous=node('button','← 上一轮任务','ops-round-link');previous.type='button';previous.addEventListener('click',()=>selectRecord(trace.parentRunId));root.append(previous);}
  if(trace.followups?.length){const rounds=node('div',undefined,'ops-round-strip');rounds.append(node('span','后续轮次'));for(const follow of trace.followups){const next=node('button','第 '+follow.roundNumber+' 轮 · '+recordStatus(follow.status));next.type='button';next.addEventListener('click',()=>selectRecord(follow.id));rounds.append(next);}root.append(rounds);}
  const usage=trace.usage?.returnedUsage||{},tokens=usage.total_tokens??usage.totalTokens;
  const images=new Set((trace.polish?.visualRounds||trace.visualEvidence?.visualRounds||[]).flatMap(r=>(r.images||[]).map(p=>p.slideId))).size;
  const kpis=node('div',undefined,'ops-kpis');
  kpis.append(recordMetric('记录步骤 · 含内部步骤',steps.filter(s=>s.status==='completed').length+' / '+steps.length),recordMetric('本轮模型请求',requests.length),recordMetric(tokens==null?'本轮 token · 未回报':requests.some(r=>(r.usage?.total_tokens??r.usage?.totalTokens)==null)?'本轮 token · 部分已回报':'本轮 token · 已回报',tokens==null?'未回报':tokens.toLocaleString()),recordMetric('本轮历时',recordDuration(observation.elapsedSeconds)),recordMetric('实际页图',images+' 页'),recordMetric('发现记录 / 历史',findings.filter(f=>!f.historical).length+' / '+findings.filter(f=>f.historical).length));root.append(kpis);

  const topology=opsCard('制作流程',trace.status==='running'?'实时记录 · 线条仅表示标注的关系':'历史回看 · 线条仅表示标注的关系');topology.classList.add('ops-graph-card');
  const graphTools=node('div',undefined,'ops-graph-tools'),viewport=node('div',undefined,'ops-graph-viewport'),world=node('div',undefined,'ops-graph-world'),pipeline=node('nav');
  pipeline.hidden=true;for(const stage of stages){const button=node('button',stage.title);button.dataset.stage=stage.id;pipeline.append(button);}
  const state=ui.canvas||(ui.canvas={x:24,y:24,scale:1,collapsed:true,internal:false,history:false,follow:true});viewport.tabIndex=0;viewport.setAttribute('aria-label','执行画布，可拖动平移，滚轮缩放，方向键平移');
  const graph=trace.graph||{nodes:[],edges:[]},positions=new Map(),parents=new Set(graph.edges.filter(e=>e.type==='parent_call').map(e=>e.target)),buttons=new Map();
  if(!ui.selectedGraph){const initial=graph.nodes.find(n=>n.type==='operation'&&n.stepId===ui.step);if(initial)ui.selectedGraph=initial.id;}
  if(ui.selectedGraph&&parents.has(ui.selectedGraph))state.internal=true;
  const visibleOps=graph.nodes.filter(n=>n.type==='operation'&&!parents.has(n.id)),activeOps=visibleOps.filter(n=>!n.runId||n.runId===trace.runId),groups=[...new Set(visibleOps.map(n=>n.stage||'未归属'))];
  const lines=document.createElementNS('http://www.w3.org/2000/svg','svg');lines.classList.add('ops-graph-lines');world.append(lines);
  const labels=[];for(const title of groups){const label=node('span',title,'ops-graph-group');world.append(label);labels.push(label);}
  for(const n of graph.nodes){const button=node('button',undefined,'ops-graph-node');button.type='button';button.dataset.type=n.type;button.dataset.internal=String(parents.has(n.id));button.dataset.history=String(!!n.runId&&n.runId!==trace.runId);button.dataset.graphId=n.id;if(trace.status==='running'&&state.knownIds&&!state.knownIds.includes(n.id))button.classList.add('is-new');button.append(node('small',({task:'任务',operation:'操作',skill:'Skill',build:'产物',check:'检查发现',source:'资料',page:'页面',dataset:'数据',outline:'大纲',prior:'历史轮次'})[n.type]||n.type),node('strong',recordDisplay(n.label)),node('span',n.type==='skill'?(opsMethodStates[n.status]||'状态未知'):recordStatus(n.status)));button.addEventListener('click',()=>{ui.selectedGraph=n.id;highlight();if(n.type==='operation'){if(n.runId&&n.runId!==trace.runId){ui.kind='external';ui.graphNode=n.id;ui.relatedRun=n.runId;ui.relatedStep=n.stepId;ui.io='overview';drawInspector();}else{const step=steps.find(s=>s.id===n.stepId);if(step)selectStep(step);}}else if(n.type==='skill'&&n.runId&&n.runId!==trace.runId){ui.kind='historicalMethod';ui.graphNode=n.id;drawInspector();}else if(n.type==='skill'){if(methods.some(m=>m.ref===n.label)){ui.kind='method';ui.method=n.label;}else{ui.kind='graph';ui.graphNode=n.id;}drawInspector();}else if(n.type==='check'){const index=findings.findIndex(f=>f.message===n.message);if(index>=0){ui.kind='issue';ui.issue=index;}else{ui.kind='graph';ui.graphNode=n.id;}drawInspector();}else {ui.kind='graph';ui.graphNode=n.id;drawInspector();}});world.append(button);buttons.set(n.id,button);}
  state.knownIds=graph.nodes.map(n=>n.id);viewport.append(world);let bounds={width:1000,height:600},visibleNodes=[];
  const apply=()=>{world.style.transform=`translate(${state.x}px,${state.y}px) scale(${state.scale})`;viewport.classList.toggle('is-collapsed',state.collapsed);viewport.classList.toggle('show-internal',state.internal);viewport.classList.toggle('show-history',state.history);};
  function highlight(){for(const [id,button] of buttons)button.classList.toggle('is-selected',id===ui.selectedGraph);for(const edge of lines.children)edge.classList.toggle('is-related',!!ui.selectedGraph&&(edge.dataset.source===ui.selectedGraph||edge.dataset.target===ui.selectedGraph));lines.classList.toggle('has-selection',!!ui.selectedGraph);}
  function layout(){
    apply();positions.clear();const cols=new Map(),sizes=new Map();visibleNodes=graph.nodes.filter(n=>{const button=buttons.get(n.id);return button&&getComputedStyle(button).display!=='none';});
    const stageColumn=n=>Math.max(0,groups.indexOf(n.stage||'未归属'))*2+2;
    for(const n of visibleNodes){let col=n.type==='task'?1:0;if(n.type==='operation')col=parents.has(n.id)?stageColumn(n)+1:stageColumn(n);else if(n.type==='source'||n.type==='outline')col=0;else if(['page','dataset'].includes(n.type)){const edge=graph.edges.find(e=>(e.source===n.id||e.target===n.id)&&buttons.has(e.source===n.id?e.target:e.source));const peer=graph.nodes.find(x=>x.id===(edge&&(edge.source===n.id?edge.target:edge.source)));col=peer?.type==='operation'?stageColumn(peer)+1:1;}else if(n.type==='prior')col=1;else if(n.type==='skill')col=groups.length*2+2;else if(n.type==='build')col=groups.length*2+3;else if(n.type==='check')col=groups.length*2+4;if(!cols.has(col))cols.set(col,[]);cols.get(col).push(n);const button=buttons.get(n.id);sizes.set(n.id,{w:button.offsetWidth,h:button.offsetHeight});}
    const ordered=[...cols.keys()].sort((a,b)=>a-b),xpos=new Map();let x=40,maxY=0;for(const col of ordered){xpos.set(col,x);const items=cols.get(col),maxWidth=Math.max(...items.map(n=>sizes.get(n.id).w));let y=90;for(const n of items){const size=sizes.get(n.id);positions.set(n.id,{x,y,w:size.w,h:size.h,col});const button=buttons.get(n.id);button.style.left=x+'px';button.style.top=y+'px';y+=size.h+36;}maxY=Math.max(maxY,y);x+=maxWidth+100;}
    groups.forEach((name,index)=>{const label=labels[index],x=xpos.get(index*2+2);label.hidden=x===undefined;if(x!==undefined){label.style.left=x+'px';label.style.top='48px';}});
    const highway=maxY+30;bounds={width:Math.max(700,x+40),height:Math.max(400,highway+80)};world.style.width=bounds.width+'px';world.style.height=bounds.height+'px';lines.setAttribute('width',bounds.width);lines.setAttribute('height',bounds.height);lines.replaceChildren();
    let edgeIndex=0;for(const edge of graph.edges){if(!['sequence','parent_call','produces','checks','reports','reads','referenced','followup','explicit_skill','stage_association'].includes(edge.type))continue;const a=positions.get(edge.source),b=positions.get(edge.target);if(!a||!b)continue;const path=document.createElementNS(lines.namespaceURI,'path'),same=a.col===b.col,adjacent=Math.abs(ordered.indexOf(a.col)-ordered.indexOf(b.col))===1;let d;
      if(same){const sx=a.x+a.w,tx=b.x+b.w,sy=a.y+a.h/2,ty=b.y+b.h/2,channel=Math.max(sx,tx)+24;d=`M ${sx} ${sy} H ${channel} V ${ty} H ${tx}`;}
      else if(adjacent){const forward=a.x<b.x,sx=forward?a.x+a.w:a.x,tx=forward?b.x:b.x+b.w,sy=a.y+a.h/2,ty=b.y+b.h/2,channel=(sx+tx)/2;d=`M ${sx} ${sy} H ${channel} V ${ty} H ${tx}`;}
      else{const forward=a.x<b.x,sx=forward?a.x+a.w:a.x,tx=forward?b.x:b.x+b.w,sy=a.y+a.h/2,ty=b.y+b.h/2,sg=sx+(forward?24:-24),tg=tx+(forward?-24:24),lane=highway+(edgeIndex++%8)*7;d=`M ${sx} ${sy} H ${sg} V ${lane} H ${tg} V ${ty} H ${tx}`;}
      path.setAttribute('d',d);path.dataset.kind=edge.type;path.dataset.source=edge.source;path.dataset.target=edge.target;lines.append(path);}world.style.visibility='visible';highlight();
  }
  function zoomAt(factor,px,py){const old=state.scale,next=Math.max(.03,Math.min(2,old*factor));state.x=px-(px-state.x)*next/old;state.y=py-(py-state.y)*next/old;state.scale=next;state.follow=false;apply();}
  function control(label,fn){const button=node('button',label);button.type='button';button.addEventListener('click',fn);graphTools.append(button);return button;}
  control('放大',()=>zoomAt(1.2,viewport.clientWidth/2,viewport.clientHeight/2));control('缩小',()=>zoomAt(1/1.2,viewport.clientWidth/2,viewport.clientHeight/2));control('适应画布',()=>{state.scale=Math.min(1,Math.max(.03,Math.min((viewport.clientWidth-48)/bounds.width,(viewport.clientHeight-48)/bounds.height)));state.x=(viewport.clientWidth-bounds.width*state.scale)/2;state.y=(viewport.clientHeight-bounds.height*state.scale)/2;state.follow=false;apply();});control('定位选中',()=>{if(!positions.has(ui.selectedGraph)){if(parents.has(ui.selectedGraph))state.internal=true;if(buttons.get(ui.selectedGraph)?.dataset.type==='skill')state.collapsed=false;layout();}const pos=positions.get(ui.selectedGraph);if(!pos)return;state.scale=Math.max(.85,state.scale);state.x=viewport.clientWidth/2-(pos.x+pos.w/2)*state.scale;state.y=viewport.clientHeight/2-(pos.y+pos.h/2)*state.scale;state.follow=false;apply();});
  control('展开 / 折叠 Skill',()=>{state.collapsed=!state.collapsed;layout();});control('展开 / 折叠内部步骤',()=>{state.internal=!state.internal;layout();});if(graph.nodes.some(n=>n.runId&&n.runId!==trace.runId))control('展开 / 折叠历史轮次',()=>{state.history=!state.history;layout();});const focus=control('专注画布',()=>{const active=topology.classList.toggle('is-focused');ui.focused=active;focus.textContent=active?'退出专注':'专注画布';if(active){if(!ui.focusFramed){ui.focusFramed=true;requestAnimationFrame(()=>{const pos=positions.get(ui.selectedGraph)||positions.get(visibleOps[0]?.id);if(!pos)return;state.scale=Math.max(.85,state.scale);state.x=40-pos.x*state.scale;state.y=70-pos.y*state.scale;apply();});}}});topology.addEventListener('keydown',event=>{if(event.key==='Escape'&&topology.classList.contains('is-focused')){event.preventDefault();focus.click();}});const follow=control('跟随新操作',()=>{state.follow=!state.follow;follow.setAttribute('aria-pressed',String(state.follow));});follow.setAttribute('aria-pressed',String(state.follow));
  viewport.addEventListener('wheel',event=>{event.preventDefault();const rect=viewport.getBoundingClientRect();zoomAt(event.deltaY<0?1.1:1/1.1,event.clientX-rect.left,event.clientY-rect.top);},{passive:false});let drag=null;viewport.addEventListener('pointerdown',event=>{if(event.target.closest('button'))return;drag={x:event.clientX,y:event.clientY,ox:state.x,oy:state.y};ui.dragging=true;viewport.setPointerCapture(event.pointerId);});viewport.addEventListener('pointermove',event=>{if(!drag)return;state.x=drag.ox+event.clientX-drag.x;state.y=drag.oy+event.clientY-drag.y;state.follow=false;apply();});viewport.addEventListener('pointerup',()=>{drag=null;ui.dragging=false;});viewport.addEventListener('pointercancel',()=>{drag=null;ui.dragging=false;});viewport.addEventListener('keydown',event=>{const delta={ArrowLeft:[30,0],ArrowRight:[-30,0],ArrowUp:[0,30],ArrowDown:[0,-30]}[event.key];if(delta){event.preventDefault();state.x+=delta[0];state.y+=delta[1];state.follow=false;apply();}});
  topology.append(graphTools,node('p','线条：执行先后（不代表依赖） · 阶段方法关联（虚线） · 收据证明的父子、产物和检查','ops-graph-legend'),viewport);root.append(topology);const pendingFollow=state.follow&&trace.status==='running'&&activeOps.length>(state.lastOperationCount||0);state.lastOperationCount=activeOps.length;world.style.visibility='hidden';apply();
  const ribbon=node('div',undefined,'ops-method-ribbon');ribbon.append(node('span','SKILL / 方法追踪','ops-ribbon-title'));
  for(const method of methods){const button=node('button',undefined,'ops-method-chip');button.type='button';button.append(node('code',method.ref),opsLabel(opsMethodStates[method.state]||'状态未知',method.state));button.addEventListener('click',()=>{ui.kind='method';ui.method=method.ref;ui.selectedGraph=graph.nodes.find(n=>n.type==='skill'&&n.label===method.ref)?.id||null;highlight();drawInspector();});ribbon.append(button);}
  if(!methods.length)ribbon.append(node('span','这条旧记录未保存方法快照。','ops-muted'));root.append(ribbon);

  const workspace=node('div',undefined,'ops-analysis-layout'),main=node('div',undefined,'ops-analysis-main'),side=node('aside',undefined,'ops-inspector-column');side.setAttribute('aria-label','问题与步骤检查器');
  const ledger=opsCard('执行追踪','实际工具与方法直接展示'),tabs=node('div',undefined,'ops-tabs');tabs.setAttribute('role','tablist');
  const tabNames={calls:'调用流水',skills:'Skill 与方法',services:'模型与服务',artifacts:'页图与交付'};
  if(trace.design)tabNames.design='设计蓝图';
  for(const [id,title] of Object.entries(tabNames)){const button=node('button',title);button.type='button';button.dataset.tab=id;button.setAttribute('role','tab');button.addEventListener('click',()=>{ui.tab=id;drawMain();});tabs.append(button);}
  const body=node('div',undefined,'ops-tab-body');body.setAttribute('role','tabpanel');ledger.append(tabs,body);const ledgerDisclosure=node('details',undefined,'ops-ledger-disclosure');ledgerDisclosure.append(node('summary','展开调用台账与交付详情'),ledger);main.append(ledgerDisclosure);
  const issuePanel=opsCard('问题雷达',findings.length+' 条记录 · 可能涉及同一问题'),inspector=opsCard('节点详情','选择画布节点查看已保存证据');issuePanel.classList.add('ops-issue-panel');inspector.classList.add('ops-inspector');side.append(issuePanel);topology.append(inspector);workspace.append(main,side);root.append(workspace);

  function chooseStage(stageId,stepId){ui.stage=stageId;ui.tab='calls';if(stepId){ui.step=stepId;ui.kind='step';}drawMain();drawInspector();}
  function selectStep(step){ui.step=step.id;ui.kind='step';ui.io='overview';ui.selectedGraph=graph.nodes.find(n=>n.type==='operation'&&n.stepId===step.id)?.id||null;highlight();drawMain();drawInspector();}
  function stageMethods(step){return methods.filter(m=>m.boundSteps.includes(step.id)||m.stageIds.includes(step.stageId));}
  function drawIssues(){
    for(const child of [...issuePanel.children].slice(1))child.remove();
    if(!findings.length){const empty=node('div',undefined,'ops-clear-state');empty.append(node('span','✓'),node('strong','暂无已记录问题'),node('small','工具成功与视觉验收分别记录'));issuePanel.append(empty);return;}
    for(const [index,finding] of findings.entries()){
      const button=node('button',undefined,'ops-issue-link record-issue-link');button.type='button';button.dataset.historical=String(!!finding.historical);
      const head=node('span',undefined,'ops-issue-top');head.append(opsLabel(finding.historical?'历史告警':'待处理',finding.historical?'history':'error'),node('small',stageName(finding.stageId)));
      button.append(head,node('strong',finding.title||finding.slideId||'发现问题'),node('span',recordDisplay(finding.message||finding.problem||'查看具体发现')));
      button.addEventListener('click',()=>{ui.issue=index;ui.kind='issue';ui.selectedGraph=graph.nodes.find(n=>n.type==='check'&&n.message===finding.message)?.id||graph.nodes.find(n=>n.type==='operation'&&n.stepId===finding.stepId)?.id||null;highlight();if(finding.stepId){ui.step=finding.stepId;ui.stage=finding.stageId||'all';ui.tab='calls';}drawMain();drawInspector();});issuePanel.append(button);
    }
  }
  function drawMain(){
    for(const button of pipeline.children)button.setAttribute('aria-pressed',String(ui.stage===button.dataset.stage));
    for(const button of tabs.children)button.setAttribute('aria-selected',String(ui.tab===button.dataset.tab));body.replaceChildren();
    if(ui.tab==='calls')drawCalls();else if(ui.tab==='skills')drawSkills();else if(ui.tab==='services')drawServices();else if(ui.tab==='design')drawDesign();else drawArtifacts();
  }
  function drawCalls(){
    const toolbar=node('div',undefined,'ops-ledger-toolbar'),scope=node('button',ui.stage==='all'?'所有阶段':stageName(ui.stage)+' ×','ops-scope');scope.type='button';scope.addEventListener('click',()=>{ui.stage='all';drawMain();});
    const search=node('input');search.type='search';search.placeholder='搜索工具、Skill 或步骤';search.setAttribute('aria-label','搜索调用流水');search.value=ui.query;
    const filter=node('select');filter.setAttribute('aria-label','筛选调用状态');for(const [value,title] of [['all','全部调用'],['issues','失败 / 历史告警'],['models','含模型请求']]){const option=node('option',title);option.value=value;filter.append(option);}filter.value=ui.filter;
    toolbar.append(scope,search,filter);body.append(toolbar);
    const table=node('div',undefined,'ops-call-table');table.setAttribute('role','table');table.setAttribute('aria-label','实际工具调用流水');
    const head=node('div',undefined,'ops-call-head');for(const title of ['操作 / 工具','Skill / 阶段','状态'])head.append(node('span',title));table.append(head);
    const rows=node('div');table.append(rows);body.append(table);
    function drawRows(){rows.replaceChildren();const query=ui.query.toLowerCase();const visible=steps.filter(step=>(ui.stage==='all'||ui.stage===step.stageId)&&(!query||[step.tool,step.title,step.id,...stageMethods(step).map(m=>m.ref)].join(' ').toLowerCase().includes(query))&&(ui.filter!=='issues'||['error','attention','interrupted'].includes(step.status)||step.failures?.length)&&(ui.filter!=='models'||step.providerRequests?.length));
      for(const [index,step] of visible.entries()){
        const row=node('button',undefined,'ops-call-row');row.type='button';row.dataset.stepId=step.id;row.dataset.status=step.status;row.dataset.kind=step.kind||'step';row.setAttribute('aria-pressed',String(ui.step===step.id&&ui.kind!=='method'));row.setAttribute('aria-label','检查操作 '+(step.tool||'工具名未记录'));
        const tool=node('span',undefined,'ops-call-identity'),number=node('span',String(index+1).padStart(2,'0'),'ops-call-number'),names=node('span');names.append(node('code',step.tool||'工具名未记录'),node('small',(step.parentStepId?'内部步骤 · ':'')+recordDisplay(step.title===step.id?'工具名未记录':step.title)));tool.append(number,names);
        const method=node('span',undefined,'ops-call-method');const linked=stageMethods(step);if(linked.length){method.append(node('code',linked[0].ref),node('small',linked[0].boundSteps.includes(step.id)?'显式绑定 · '+step.stageTitle:'阶段方法 · '+step.stageTitle));}else method.append(node('span',step.stageTitle),node('small','未保存 Skill 绑定'));
        const state=node('span',undefined,'ops-call-state');state.append(recordBadge(step.status));if(step.callStatus==='completed')state.append(node('small','工具调用完成'));if(step.artifactStatus)state.append(node('small',({ready:'产物已就绪',needs_attention:'产物待处理',failed:'产物失败',pending:'产物待处理',unverified:'产物未验证'})[step.artifactStatus]||'产物状态未记录'));if(step.failures?.length)state.append(node('small',step.failures.length+' 条历史失败'));
        row.append(tool,method,state);row.addEventListener('click',()=>selectStep(step));rows.append(row);
      }
      if(!visible.length)rows.append(node('p','没有匹配的调用。可切换阶段或清除搜索。','ops-empty'));
      const footer=body.querySelector('.ops-ledger-footer');if(footer)footer.remove();body.append(node('p','显示 '+visible.length+' / '+steps.length+' 条操作 · 缺少工具名时标注未记录。','ops-ledger-footer'));
    }
    search.addEventListener('input',()=>{ui.query=search.value;drawRows();});filter.addEventListener('change',()=>{ui.filter=filter.value;drawRows();});drawRows();
  }
  function drawSkills(){
    body.append(node('p','配置、传入智能体的方法与显式 Skill 调用分别记录；不会将本地检查伪装为模型调用。','ops-tab-note'));
    for(const method of methods){const card=node('section',undefined,'ops-skill-card');const heading=node('div');heading.append(node('strong',method.title),opsLabel(opsMethodStates[method.state],method.state));card.append(heading,opsMethodButton(method),node('p',method.stageIds.map(stageName).join(' / ')+' · '+(method.invocationCount??method.boundSteps.length)+' 次显式调用 · '+method.boundSteps.length+' 个精确步骤绑定','ops-muted'));
      const tools=node('div',undefined,'ops-capability-list');for(const tool of method.tools||[])tools.append(node('code',tool));card.append(node('p','方法声明的工具','ops-muted'),tools,node('small','对应当次任务'));body.append(card);}
    if(!methods.length)body.append(node('p','当前记录没有保存 Skill 方法证据。','ops-empty'));
  }
  function drawServices(){
    const budget=node('div',undefined,'ops-budget');budget.append(node('strong','模型使用情况'),node('span',requests.length+' 次请求 / '+requests.filter(r=>r.usage).length+' 次返回用量'));
    body.append(budget);
    for(const service of observation.services||[]){const row=node('div',undefined,'ops-service-row');row.append(node('span','执行收据','ops-service-tag'),node('strong',service.name),node('span',service.receipts+' 条执行收据'));body.append(row);}
    if(requests.length){body.append(node('h4','供应商请求'));for(const request of requests){const row=node('div',undefined,'ops-provider-row');row.append(node('code',request.model),opsLabel(request.role,'loaded'),node('span',[request.host,request.protocol,stageName(request.stageId)].filter(Boolean).join(' · ')),node('small',request.status));body.append(row);}}
    else body.append(node('p','本任务没有模型请求。后续有真实请求时显示模型、服务主机、用量和 operation 归属。','ops-empty'));
    if(flow.unassignedRequests?.length)body.append(node('p',flow.unassignedRequests.length+' 次决策或旧请求没有明确的阶段绑定，单独保留，不按时间猜测。','ops-tab-note'));
  }
  function drawArtifacts(){
    if(trace.independentPages?.length){
      const card=opsCard('独立读图','单独调用当前主模型，仅发送选定的发布页图，不带讲稿、制作过程或自评。使用模型额度，不改稿。');
      for(const page of trace.independentPages){
        const row=node('div'),review=page.reading;
        row.append(node('strong',page.slideId));
        if(review?.status==='completed'){
          const opinion=review.opinion;
          row.append(node('p',({clear:'阅读清楚',needs_revision:'建议修改',uncertain:'暂不能判断'})[opinion.verdict]+' · '+review.model),
            node('p','第一眼看到 '+opinion.firstImpression),node('p','读者理解 '+opinion.readerAnswer),node('p',opinion.hierarchy));
          for(const issue of opinion.issues)row.append(node('p',issue));
          const m=review.measurements;
          if(m){
            const verdict={clear:'阅读清楚',needs_revision:'建议修改',uncertain:'暂不能判断'};
            row.append(node('p','综合判断 · '+verdict[review.combinedVerdict]),
              node('p','Office 实测 '+m.textCount+' 个文字框，越界 '+m.overflowIds.length+' 个。'+
                (m.overflowIds.length?'对象 '+m.overflowIds.join('、')+'。':'')+
                (m.pictures.length?'图片 '+m.pictures.length+' 张，匹配生成图层 '+m.matchedLayers+' 张。':'')+
                (m.segmentPercent?'分段占比 '+m.segmentPercent.join('% / ')+'%。':'')));
          }else if(review.measurementError)row.append(node('p','实测未完成，以上仅为独立读图意见。'));
          row.append(node('small','仅供视觉判断，未经人工签收。'));
        }else if(review){
          row.append(node('p',review.status==='pending'?'审核已提交，可刷新查看。':
            (review.status==='not_sent'?'请求准备失败，未发送':review.status==='failed'?'审核请求失败 '+(review.httpStatus||''):'审核结果未知')+'，未重复发送。'));
        }else{
          const send=node('button','独立审核此页');send.type='button';
          send.addEventListener('click',async()=>{
            send.disabled=true;send.textContent='正在读图…';
            try{
              await json(prefix+'/api/independent-review',{method:'POST',headers:{'Content-Type':'application/json','X-Pptflow':'workbench'},
                body:JSON.stringify({runId:trace.runId,buildId:page.buildId,slideId:page.slideId,imageSha256:page.imageSha256})});
              if(selectedRecord===trace.runId){recordRevision='';await selectRecord(trace.runId);}
            }catch(error){send.textContent='刷新任务后核对状态';row.append(node('p',error.message));}
          });
          row.append(send);
        }
        card.append(row);
      }
      body.append(card);
    }
    body.append(recordEffects(trace,'delivery'));const quality=trace.exportQuality||trace.result?.quality;
    if(trace.officeFailures?.length){const errors=opsCard('Office 导出失败','以下失败来自本任务实际发布收据，未产生成功交付；结构检查与 Office 导出分别记录。');for(const failure of trace.officeFailures)errors.append(node('p','Office 打开或导出失败：'+(failure.error||'详见保存的执行收据'),'record-error'));body.append(errors);}
    if(quality){body.append(node('p',(trace.exportQualityCurrent===false?'对应当次任务 · 已过期或未发布':trace.exportQualityCurrent===true?'对应当前构建':'同版状态未验证')+'；下列结果按各项检查范围解释。','ops-tab-note'));const checks=node('div',undefined,'ops-check-grid');for(const check of quality.checks||[]){const row=node('section');row.append(opsLabel(check.status==='passed'?'通过':check.status==='not_run'?'未执行':'待处理',check.status==='passed'?'loaded':'neutral'),node('strong',check.name),node('p',check.message));checks.append(row);}body.append(checks);}
    if(route?.ruleSources?.length){const rules=opsCard('模板规则来源','本任务冻结版本');for(const source of route.ruleSources){rules.append(node('code',source.templateId+' r'+source.revision),node('p',source.source));for(const rule of source.rules||[])rules.append(node('p',rule));}body.append(rules);}
    if(trace.stageReviews?.length){const reviews=opsCard('阶段 / 轮次审核','智能体声明与工具证据分别记录；用量以供应商收据总计为准，检查工具零调用不代表制作流程零调用。');for(const review of trace.stageReviews){const entry=node('details',undefined,'ops-review');entry.append(node('summary',stageName(review.stageId)+' · 第 '+review.round+' 轮 · '+(review.currentProject===false?'已过期 · ':review.latestInStage===false?'历史审核 · ':'')+(review.status==='passed'?'声明通过':'有待处理发现')),node('p',review.summary));if(review.visualReadings){
      const verdicts={clear:'阅读清楚',needs_revision:'设计需修改',uncertain:'仍有疑问'};
      for(const reading of review.visualReadings){
        const proof=review.pageImagesRead?.[reading.slideId]?.officeText;
        entry.append(node('strong',reading.slideId+' · '+verdicts[reading.verdict]),
          node('p','第一眼看到 '+reading.firstImpression),node('p','读者能答出 '+reading.readerAnswer),
          node('p','层级与阅读顺序 '+reading.hierarchy));
        if(proof){
          entry.append(node('small','Office 实测 '+proof.measured+' 个文字框和单元格 · '+(proof.groupTextMeasured?'组内 '+proof.grouped+' 个':'组内未测')+' · 越界 '+proof.overflow.length+' 个'));
          for(const t of proof.overflow){
            const [x,y,w,h]=t.frame,[l,top,bw,bh]=t.bound;
            const edges=[['左',x-l],['上',y-top],['右',l+bw-x-w],['下',top+bh-y-h]];
            const detail=t.name.includes('/cell-')?'单元格内容超出可用空间':edges.filter(([,n])=>n>2).map(([edge,n])=>edge+'侧超出 '+n.toFixed(2)+' pt').join('、');
            entry.append(node('p',[t.name,t.font,t.sizePt>0?t.sizePt+' pt':'混合字号',detail].filter(Boolean).join(' · ')));
          }
        }
      }
      if(review.visualStatus==='incomplete')entry.append(node('p','尚无完整的逐页视觉判断。'));
    }
    for(const finding of review.findings||[])entry.append(node('p',(finding.slideId?finding.slideId+' · ':'')+finding.problem+' → '+finding.fix));entry.append(node('small','模型 '+review.model+' · 读取当前版本页图 '+Object.keys(review.pageImagesRead||{}).length+' 页 · '+recordTime(review.createdAt)),node('p',review.note||'制作智能体声明，不等于独立验收。'));reviews.append(entry);}body.append(reviews);}
  }
  function drawDesign(){
    const design=trace.design;body.append(node('p',design.rationale||design.visualStyle||'该设计快照未保存说明。','ops-tab-note'));
    const palette=node('div',undefined,'ops-design-palette');for(const [name,color] of Object.entries(design.palette||{})){if(!/^#[0-9a-f]{6}$/i.test(color))continue;const item=node('span'),swatch=node('i');swatch.style.background=color;item.append(swatch,node('code',name+' '+color));palette.append(item);}body.append(palette);
    for(const page of design.pages||[]){const section=node('details',undefined,'ops-design-page');section.open=true;section.append(node('summary',page.slideId+' · 页面设计'),node('p',page.visualBlueprint||''));const blueprint=page.blueprint||page,e=page.evidence;if(e){section.append(node('p',e.blueprintRevision?'当前蓝图版本已保存':'蓝图版本未保存或未验证','ops-muted'),node('p',(e.called?(e.callSucceeded?'制作工具调用成功':'制作工具已调用，未见成功收据'):'尚无制作调用')+' · '+(e.pageReady?'页稿已消费当前蓝图':'当前蓝图的页稿未就绪')+' · '+(e.sameVersionCheckPassed?'同版构建检查通过':e.sameVersionBuild?'同版构建已生成，检查未通过或无证据':e.publicationStatus==='unpublished_changes'?'构建已过期':'同版构建与检查未验证'),'ops-muted'));}for(const [key,label] of [['pageMode','页面模式'],['layoutRef','版式引用'],['readerQuestion','读者问题'],['takeaway','核心结论'],['dominantVisual','主视觉'],['mustKeepFacts','保留事实'],['adjacentContrast','相邻页差异']]){const value=blueprint[key];if(value) section.append(node('h5',label),node('p',Array.isArray(value)?value.join('；'):typeof value==='string'?value:JSON.stringify(value)));}body.append(section);}
  }
  function drawInspector(){
    for(const child of [...inspector.children].slice(1))child.remove();
    if(ui.kind==='external'){
      const item=graph.nodes.find(n=>n.id===ui.graphNode);inspector.append(node('h4',recordDisplay(item?.label||'关联收据')),node('p',item?.type==='operation'?'该工具属于明确关联的历史制作轮次。':'已按本任务冻结输入及关联收据精确匹配。','ops-muted'));if(item?.tool)inspector.append(node('code',item.tool));
      const tabs=node('div',undefined,'ops-inspector-tabs');for(const [id,title] of [['input','输入'],['output','结果']]){const button=node('button',title);button.type='button';button.setAttribute('aria-pressed',String(ui.io===id));button.addEventListener('click',()=>{ui.io=id;drawInspector();});tabs.append(button);}inspector.append(tabs);
      if(ui.io==='overview'){const button=node('button','返回资料详情');button.type='button';button.addEventListener('click',()=>{ui.kind='graph';drawInspector();});inspector.append(button);return;}
      const content=node('div',undefined,'ops-evidence');content.append(node('p','读取已保存收据…','ops-muted'));inspector.append(content);const run=ui.relatedRun,step=ui.relatedStep,tab=ui.io;
      json(prefix+'/api/agent/runs/'+run+'/step?id='+encodeURIComponent(step)).then(evidence=>{if(!content.isConnected||ui.kind!=='external'||ui.io!==tab)return;const value=tab==='input'?evidence.input:evidence.result;content.replaceChildren(node('p',value===null?'该步骤没有保存独立'+(tab==='input'?'输入':'结果')+'。':'来源：对应任务的保存收据','ops-muted'),node('pre',value===null?'未记录':JSON.stringify(value,(key,item)=>(/(sha256|hash)$/i.test(key)||/^(projectToken|inputToken|requestId|stepId|operationId|providerRequestId)$/i.test(key))?undefined:typeof item==='string'?recordDisplay(item):item,2),'ops-json'));for(const error of evidence.errors||[])content.append(node('p','失败记录：'+recordDisplay(error.message),'ops-error-detail'));}).catch(error=>{if(content.isConnected)content.replaceChildren(node('p',error.message,'ops-error-detail'));});return;
    }
    if(ui.kind==='historicalMethod'){const item=graph.nodes.find(n=>n.id===ui.graphNode);if(!item)return;inspector.append(opsLabel('历史 Skill / '+(opsMethodStates[item.status]||'状态未知'),item.status),node('h4',item.title||item.label),node('code',item.label),node('p','方法加载或阶段关联不等于实际调用。','ops-muted'),node('pre',item.instructions||'未保存方法正文','ops-method-preview'));return;}
    if(ui.kind==='graph'){
      const item=graph.nodes.find(n=>n.id===ui.graphNode);if(!item)return;
      inspector.append(opsLabel(({task:'制作流程',source:'资料',page:'页面',dataset:'数据集',build:'构建',outline:'大纲',prior:'历史轮次'})[item.type]||'记录'),node('h4',recordDisplay(item.label)),recordBadge(item.status));
      if(item.type==='task'){inspector.append(node('p',recordDisplay(trace.goal||trace.result?.summary||'未记录任务目标')));if(trace.readOnlyReason)inspector.append(node('p',recordDisplay(trace.readOnlyReason),'ops-muted'));}
      else if(item.type==='source'||item.type==='page'){inspector.append(node('p',item.sourceEvidence||(item.evidence==='page_ready result'?'本任务的页面制作结果已保存。':'该节点来自工具输入引用；仅凭引用不能证明读取成功。'),'ops-muted'));if(item.relatedRunId&&item.relatedStepId){const button=node('button','查看导入收据','ops-primary-button');button.type='button';button.addEventListener('click',()=>{ui.kind='external';ui.relatedRun=item.relatedRunId;ui.relatedStep=item.relatedStepId;ui.io='overview';drawInspector();});inspector.append(button);}}
      else if(item.type==='dataset'){inspector.append(node('p',item.evidence==='dataset result'?'数据集来自本任务保存的绑定结果。':'该数据集在工具输入中被引用；来源任务未记录。','ops-muted'));}
      else if(item.type==='outline'){inspector.append(node('p',recordDisplay(item.outlineTitle||'大纲标题未记录')),node('p','保存页数：'+item.outlinePages),node('p',item.originNote,'ops-muted'));if(item.relatedRunId&&item.relatedStepId){const button=node('button','查看大纲收据','ops-primary-button');button.type='button';button.addEventListener('click',()=>{ui.kind='external';ui.relatedRun=item.relatedRunId;ui.relatedStep=item.relatedStepId;ui.io='overview';drawInspector();});inspector.append(button);}}
      else if(item.type==='prior'){inspector.append(node('p','该轮次由任务保存的父任务关联确定。','ops-muted'));const button=node('button','展开历史轮次操作','ops-primary-button');button.type='button';button.addEventListener('click',()=>{state.history=true;layout();});inspector.append(button);}
      else if(item.type==='build'){const build=item.runId&&item.buildId?{buildId:item.buildId,current:item.current}:(trace.receiptBuilds||[]).find(b=>'build:'+b.buildId===item.id)||(trace.buildId&&'build:'+trace.buildId===item.id?{buildId:trace.buildId,current:trace.exportQualityCurrent}:null);inspector.append(node('p',build?.current===false?'对应当次任务；项目已变化，结果可能过期。':'对应本任务保存的构建。','ops-muted'));if(build?.buildId)inspector.append(recordLink('下载 PPTX',prefix+'/artifacts/'+encodeURIComponent(build.buildId)+'/deck.pptx'));const view=node('button','查看页图与交付','ops-primary-button');view.type='button';view.addEventListener('click',()=>{ui.tab='artifacts';ledgerDisclosure.open=true;drawMain();ledgerDisclosure.scrollIntoView({block:'start'});});inspector.append(view);}
      else if(item.type==='check'||item.type==='skill')inspector.append(node('p','未关联详细收据；这里只显示该图节点的已记录信息。','ops-muted'));
      if(item.message)inspector.append(node('p',recordDisplay(item.message),'ops-outcome'));
      if(item.runId&&item.stepId){const button=node('button','查看历史工具收据','ops-primary-button');button.type='button';button.addEventListener('click',()=>{ui.kind='external';ui.relatedRun=item.runId;ui.relatedStep=item.stepId;ui.io='overview';drawInspector();});inspector.append(button);}
      const relation=graph.edges.find(e=>(e.source===item.id||e.target===item.id)&&[e.source,e.target].some(id=>id.startsWith('step:')));if(relation){const linked=graph.nodes.find(n=>n.id===(relation.source.startsWith('step:')?relation.source:relation.target));if(linked?.stepId){const link=node('button','查看关联工具收据','ops-primary-button');link.type='button';link.addEventListener('click',()=>{const step=steps.find(s=>s.id===linked.stepId);if(step)selectStep(step);});inspector.append(link);}}
      return;
    }
    if(ui.kind==='method'){
      const method=methods.find(m=>m.ref===ui.method);if(!method)return;inspector.append(opsLabel('Skill / '+opsMethodStates[method.state],method.state),node('h4',method.title),node('code',method.ref,'ops-inspect-identifier'),node('p',method.stageIds.map(stageName).join(' / ')),opsMethodButton(method),node('pre',method.instructions,'ops-method-preview'));return;
    }
    if(ui.kind==='issue'){
      const issue=findings[ui.issue];if(!issue)return;inspector.append(opsLabel(issue.historical?'历史告警':'当前待处理',issue.historical?'history':'error'),node('h4',issue.title||'发现问题'),node('p',recordDisplay(issue.message||issue.problem),'ops-issue-full'));
      if(issue.source)inspector.append(node('p',issue.source,'ops-muted'));if(issue.fix)inspector.append(node('p','修复建议：'+issue.fix));if(issue.stepId){const button=node('button','查看对应工具收据','ops-primary-button');button.type='button';button.addEventListener('click',()=>{const step=steps.find(s=>s.id===issue.stepId);if(step)selectStep(step);});inspector.append(button);}else inspector.append(node('p','该发现未保存明确的步骤绑定。','ops-muted'));return;
    }
    const step=steps.find(s=>s.id===ui.step);if(!step){inspector.append(node('p','选择一条调用，查看阶段、Skill、服务与原始输入输出。','ops-empty'));return;}
    const operationNode=graph.nodes.find(n=>n.type==='operation'&&n.stepId===step.id);inspector.append(recordBadge(step.status),node('h4',recordDisplay(operationNode?.label||step.title||'工具名未记录')),node('p',step.tool||'工具名未记录','ops-muted'));
    const ioTabs=node('div',undefined,'ops-inspector-tabs');for(const [id,title] of [['overview','概览'],['input','输入'],['output','结果']]){const button=node('button',title);button.type='button';button.setAttribute('aria-pressed',String(ui.io===id));button.addEventListener('click',()=>{ui.io=id;drawInspector();});ioTabs.append(button);}inspector.append(ioTabs);
    if(ui.io==='overview'){
      const fields=node('dl',undefined,'ops-facts');for(const [label,value] of [['阶段',step.stageTitle],['服务',step.service||'旧记录未保存服务名'],['保存产物',step.fileCount+' 项']])fields.append(node('dt',label),node('dd',value));inspector.append(fields);
      const linked=stageMethods(step);if(linked.length){inspector.append(node('h5','相关 Skill'));for(const method of linked)inspector.append(opsMethodButton(method));inspector.append(node('p','阶段方法关联不等于该工具显式调用了 Skill。','ops-muted'));}
      for(const failure of step.failures||[])inspector.append(node('p','历史失败：'+failure.message,'ops-error-detail'));if(step.outcome)inspector.append(node('p',recordDisplay(step.outcome),'ops-outcome'));
    }else{
      const content=node('div',undefined,'ops-evidence');content.append(node('p','读取已保存收据…','ops-muted'));inspector.append(content);const key=trace.runId+':'+step.id+':'+trace.revision;
      const render=evidence=>{if(ui.step!==step.id||ui.io==='overview'||ui.kind!=='step'||!content.isConnected)return;content.replaceChildren();const value=ui.io==='input'?evidence.input:evidence.result;content.append(node('p','已隐藏内部定位字段，业务内容来自该步骤保存的收据。','ops-muted'));
        content.append(node('p',ui.io==='input'?(value===null?'该步骤没有保存独立输入。':'来源：本步骤保存的输入'):value===null?'该步骤没有保存结果收据。':evidence.resultCurrent===false?'上一次保存结果；本次执行尚未返回新收据。':'来源：持久化执行结果','ops-muted'),node('pre',value===null?'未记录':JSON.stringify(value,(key,item)=>(/(sha256|hash)$/i.test(key)||/^(projectToken|inputToken|requestId|stepId|operationId|providerRequestId)$/i.test(key))?undefined:typeof item==='string'?recordDisplay(item):item,2),'ops-json'));
        for(const failure of evidence.errors||[])content.append(node('p',(failure.historical?'历史失败：':'失败记录：')+failure.message,'ops-error-detail'));
        if(ui.io==='output')for(const file of evidence.files||[])content.append(node('code',file.path.replaceAll('\\','/').split('/').at(-1),'ops-inspect-identifier'),node('small','已保存文件'));
      };
      if(opsEvidence.has(key))render(opsEvidence.get(key));else json(prefix+'/api/agent/runs/'+trace.runId+'/step?id='+encodeURIComponent(step.id)).then(evidence=>{opsEvidence.set(key,evidence);render(evidence);}).catch(error=>{if(content.isConnected)content.replaceChildren(node('p',error.message,'ops-error-detail'));});
    }
  }
  target.replaceChildren(root);drawMain();drawIssues();drawInspector();if(ui.focused)focus.click();requestAnimationFrame(()=>{if(!viewport.isConnected)return;layout();if(pendingFollow&&state.follow){const last=positions.get(activeOps.at(-1)?.id);if(last){state.x=viewport.clientWidth/2-(last.x+last.w/2)*state.scale;state.y=viewport.clientHeight/2-(last.y+last.h/2)*state.scale;apply();}}});
}
document.addEventListener('DOMContentLoaded',()=>{el('record-status-expand')?.addEventListener('click',event=>{const open=el('task-panel').classList.toggle('record-status-open');event.currentTarget.setAttribute('aria-expanded',String(open));event.currentTarget.textContent=open?'收起执行摘要':'展开执行摘要';});for(const id of ['record-search','record-filter','record-include-raw'])el(id)?.addEventListener(id==='record-search'?'input':'change',paintRecordList);});
