"use strict";
const recordNames={agent:'AI 制作与修改',upload:'导入资料','outline-create':'生成大纲','outline-chat':'讨论大纲','outline-save':'保存大纲','office-import':'导入桌面修改稿',render:'Office 导出',build:'构建预览','ai-revise':'框选修改','ai-apply':'应用修改',patch:'页面调整','template-analyze':'模板标注'};
const recordStates={completed:'已完成',running:'执行中',failed:'未完成',interrupted:'已中断',paused:'已暂停',attention:'待处理',waiting_credentials:'等待模型',waiting_environment:'等待环境',waiting_input:'等待补充',cancelled:'已取消',needs_reconcile:'文稿已变化',completed_with_history:'已结束 · 留有告警',not_run:'本次未执行',error:'需处理',blocked:'受阻',unknown:'未证实结束',recorded:'有记录',referenced:'已引用'};
let recordTasks=[],selectedRecord=null,recordStage=new Map(),recordRevision='',recordFetch=0,recordListSignature='';
const recordPages=new Map(),recordOpenSteps=new Map(),recordAllSteps=new Map();
function craftLabel(value){return ({distinctive:'有明确设计特征',ordinary:'可读但通用',needs_revision:'设计需修改',uncertain:'设计未确认'})[value]||'未评估';}
function recordDisplay(value){if(value==='needs_attention')return '检查需处理，见具体发现';return String(value??'').replace(/\b(?:[0-9a-f]{32,}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\b/gi,'[内部标识已隐藏]');}
function recordStatus(value){return recordStates[value]||value||'未记录';}
function recordTime(value){return value?new Intl.DateTimeFormat('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',timeZone:'Asia/Shanghai'}).format(new Date(value)):'';}
function recordBadge(value){const span=node('span',recordStatus(value),'record-badge');span.dataset.status=value;return span;}
function recordLink(label,href){const link=node('a',label,'record-link');link.href=href;return link;}

async function drawRecordLibrary(){
  recordTasks=await json(prefix+'/api/agent/runs');
  const latest=recordTasks.find(t=>t.action==='agent');
  const current=recordTasks.find(t=>t.id===state.job?.id&&t.action==='agent'&&t.status==='running');
  if(!selectedRecord||!recordTasks.some(t=>t.id===selectedRecord))selectedRecord=(current||latest||recordTasks.find(t=>t.action!=='template-analyze'))?.id;
  el('task-latest').disabled=!latest||latest.id===selectedRecord;
  paintRecordList();
  paintRecordPortfolio();
  if(selectedRecord)await selectRecord(selectedRecord);
  else {
    const empty=node('div',undefined,'ops-empty-state');
    empty.append(node('strong','暂无制作记录'),node('p','大纲生成、制作和导出记录将显示在这里。'),recordLink('前往内容策划','#outline'));
    el('record-detail').replaceChildren(empty);
  }
}
el('task-latest').addEventListener('click',()=>{
  const latest=recordTasks.find(task=>task.action==='agent');
  if(latest)selectRecord(latest.id);
});
function paintRecordList(){
  const query=(el('record-search')?.value||'').toLowerCase(),filter=el('record-filter')?.value||'all';
  const includeRaw=!!el('record-include-raw')?.checked,seenFlows=new Set();const choices=recordTasks.filter(t=>{if(includeRaw)return true;if(t.action!=='agent')return !recordTasks.some(r=>r.action==='agent')&&t.action!=='template-analyze';const key=t.rootRunId||t.id;if(seenFlows.has(key))return false;seenFlows.add(key);return true;});const tasks=choices.filter(t=>(!query||[t.goal,t.message,t.id,recordNames[t.action]].join(' ').toLowerCase().includes(query))&&(filter==='all'||filter==='agent'&&t.action==='agent'||filter==='completed'&&t.status==='completed'||filter==='issues'&&!['completed','running','cancelled'].includes(t.status)));
  el('record-task-count').textContent=choices.length+' 条';
  const list=el('recent-task-list'),signature=JSON.stringify([tasks.map(t=>[t.id,t.status,t.message,t.updatedAt]),selectedRecord,query,filter,includeRaw]);if(signature===recordListSignature)return;recordListSignature=signature;const focused=list.contains(document.activeElement)?document.activeElement.dataset.runId:null;list.replaceChildren();
  for(const task of tasks){
    const button=node('button',undefined,'record-task');button.type='button';button.dataset.runId=task.id;button.setAttribute('aria-pressed',String(task.id===selectedRecord));
    const top=node('span',undefined,'record-task-top');top.append(node('span',task.parentRunId?'第 '+task.roundNumber+' 轮修改':recordNames[task.action]||task.action),recordBadge(task.status));
    button.append(top,node('strong',task.goal||task.message||task.stage),node('span',recordTime(task.updatedAt),'record-task-time'));
    button.addEventListener('click',()=>selectRecord(task.id));list.append(button);
  }
  if(!tasks.length)list.append(node('p','没有匹配的任务记录。','record-empty'));if(focused)list.querySelector('[data-run-id="'+focused+'"]')?.focus({preventScroll:true});
}
function recordKey(id,revision){
  const b=currentBuild();
  return [id,revision,state.token,b?.id,b?.office,b?.reviewed].join(':');
}
async function selectRecord(id,scroll=false){
  el('task-latest').disabled=(recordTasks.find(t=>t.action==='agent')?.id??id)===id;
  const task=recordTasks.find(t=>t.id===id);const changed=id!==selectedRecord;selectedRecord=id;const current=el('record-current-label');if(current)current.textContent=task?recordStatus(task.status)+' · '+(recordNames[task.action]||'制作记录'):'选择制作记录';if(changed)document.querySelector('.ops-task-switcher')?.removeAttribute('open');paintRecordList();
  if(!changed&&task&&task.status!=='running'&&recordRevision===recordKey(id,task.revision))return;
  const seq=++recordFetch,target=el('record-detail');
  if(changed)target.replaceChildren(node('p','正在读取阶段与产物…','record-empty'));
  try{const [trace,graph]=await Promise.all([json(prefix+'/api/agent/runs/'+id+'/trace'),json(prefix+'/api/agent/runs/'+id+'/graph')]);trace.graph=graph;if(seq!==recordFetch)return;if(!changed&&(recordRevision===recordKey(id,trace.revision)||opsViews.get(id)?.dragging))return;recordRevision=recordKey(id,trace.revision);renderRecordDetail(trace,target);if(scroll)target.scrollIntoView({block:'start'});}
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
const recordResourceScopes={donors:'跨套素材',templates:'模板库',pages:'替换库',assets:'素材库',collection:'专用组件页',collections:'专用素材 PPT',replacement:'模板标记元素'};

function resourceSearchHit(steps,slideId,scopes,reference){
  if(!reference)return;
  const matches=s=>s.status==='completed'&&s.resource?.kind==='resource-search'&&
    scopes.includes(s.resource.scope)&&s.resource.matches?.includes(reference);
  // An earlier suite-wide search may be reused. A different page's ranked results
  // are not evidence that the current page performed that search.
  return steps.findLast(s=>matches(s)&&s.resource.slideId===slideId)||
    steps.findLast(s=>matches(s)&&!s.resource.slideId);
}

function originalComparison(trace,binding,ui,steps,openStep){
  if(!binding?.frozenPages?.length)return null;
  const pages=Object.entries(binding.pages).filter(([,ref])=>binding.frozenPages.includes(ref.split('#P')[1]));
  if(!pages.length)return null;
  const proof=trace.polish||trace.visualEvidence;
  const originalBuild=proof?.visualRounds?.findLast(round=>round.buildId===trace.buildId);
  const latest=currentBuild();
  const compareLatest=latest?.office&&latest.id!==trace.buildId&&state.delivery?.buildId===trace.buildId;
  const box=node('section',undefined,'ops-compare'),controls=node('div',undefined,'ops-compare-head');
  const select=node('select'),gallery=node('div',undefined,'ops-compare-grid');
  select.setAttribute('aria-label','选择原版对照页');
  for(const [id,ref] of pages){
    const title=originalBuild?.images?.find(p=>p.slideId===id)?.title;
    select.append(new Option([id,title,'原第 '+ref.split('#P')[1]+' 页'].filter(Boolean).join(' · '),id));
  }
  if(pages.some(([id])=>id===ui.compared))select.value=ui.compared;
  controls.append(node('strong','原版对照'),select);
  const decision=node('div',undefined,'muted ops-decision');
  const actions=node('nav',undefined,'ops-source-path');
  actions.setAttribute('aria-label','本页制作证据');
  box.append(controls,decision,gallery,actions);
  function show(){
    const slideId=ui.compared=select.value;
    const ref=binding.pages[slideId],n=ref.split('#P')[1];
    const by=binding.selectionSource?.[slideId],material=binding.materialRefs?.[slideId];
    const transfer=binding.transfers?.[slideId];
    const verifiedStep=transfer&&steps.findLast(s=>s.status==='completed'&&s.materialBuildId===trace.buildId&&
      s.materialChecks?.[slideId]?.verified&&s.materialChecks[slideId].mediaSha256===transfer.mediaSha256);
    decision.hidden=!by;
    decision.replaceChildren();
    if(by){
      decision.append([by==='model'?'AI 选页':'版式自动匹配',binding.pageReasons?.[slideId]].filter(Boolean).join(' · '));
      if(material){
        const origin=transfer?.mode==='pair'?'同套':'跨套';
        const label=verifiedStep?origin+'原件已放入':transfer?origin+'对象已选，待核对':material===ref?'同页标记素材':'素材参考';
        const link=node('a',label+' '+material,'text-link');
        if(verifiedStep)link.title='原件对象 '+transfer.shapeId+' · 本页 '+verifiedStep.materialChecks[slideId].pictureIds.length+' 处 · 原始媒体指纹相同';
        link.href='#settings/resources/assets/'+material.replace('#P','/');
        decision.append('　',link);
      }
    }
    actions.replaceChildren();
    const pageHit=resourceSearchHit(steps,slideId,['pages'],ref);
    const materialHit=resourceSearchHit(steps,slideId,['assets','replacement','collection','donors'],material);
    const assetQuery=steps.findLast(s=>s.status==='completed'&&s.resource?.kind==='resource-search'&&
      s.resource.scope==='assets'&&s.resource.slideId===slideId);
    const marks=[
      ['替换页命中',s=>s===pageHit],
      ['素材检索',s=>s===assetQuery&&s!==materialHit],
      ['素材命中',s=>s===materialHit],
      ['查看素材',s=>transfer&&s.resource?.kind==='resource-view'&&s.resource.reference===material],
      ['核对对象',s=>transfer&&s.resource?.kind==='resource-objects'&&s.resource.reference===material],
      ['原页预览',s=>s.resource?.kind==='resource-view'&&s.resource.reference===ref],
      ['选版',s=>s.resource?.kind==='resource-bound'&&s.resource.pages?.[slideId]===ref],
      ['读取原稿',s=>s.tool==='ppt_template_view'&&s.sourceSlide===Number(n)],
      ['读取原框',s=>s.tool==='ppt_context'&&s.contextSlideId===slideId&&s.sourceSlide===Number(n)],
      ['保存设计',s=>s.tool==='ppt_save_design'&&s.designRevisions?.[slideId]],
      ['填充',s=>s.tool==='ppt_fill_template_page'&&s.slideId===slideId&&s.sourceSlide===Number(n)],
      ['核对成品',s=>s===verifiedStep],
      ['查看成稿',s=>s.tool==='ppt_view'&&s.slideId===slideId]
    ];
    for(const [label,match] of marks){
      const hit=steps.findLast(s=>s.status==='completed'&&match(s));
      if(!hit)continue;
      const jump=node('button',label,'quiet-button');jump.type='button';
      jump.title=hit.tool||hit.title;jump.dataset.evidence=hit.id;
      jump.setAttribute('aria-pressed',String(ui.step===hit.id&&ui.kind==='step'));
      jump.onclick=()=>openStep(hit);actions.append(jump);
    }
    actions.hidden=!actions.childElementCount;
    const original={slideId,title:'夸克原版 · 第 '+n+' 页',url:'/api/agent/runs/'+trace.runId+'/originals/'+n+'.jpg'};
    gallery.replaceChildren(recordImage(original,original.title));
    const draft=originalBuild?.images?.find(p=>p.slideId===slideId);
    if(draft)gallery.append(recordImage(draft,compareLatest?'任务导出页':'任务导出 · '+slideId));
    const index=state.deck.slides.findIndex(p=>p.slideId===slideId);
    if(compareLatest&&index>=0){
      const url='/artifacts/'+encodeURIComponent(latest.id)+'/slide-'+String(index+1).padStart(3,'0')+'.png';
      gallery.append(recordImage({url,slideId,title:state.deck.slides[index].headline},'当前修订 '+latest.revision));
    }
  }
  select.onchange=show;
  show();
  return box;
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
const opsMethodStates={available:'可用 · 未加载',frozen:'已冻结',prepared:'已备载',loaded:'已加载',requested:'已请求',invoked:'显式调用'};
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
  const recent=recordTasks.filter(t=>t.action!=='template-analyze');
  const running=recent.filter(t=>t.status==='running').length,issues=recent.filter(t=>!['completed','running','cancelled'].includes(t.status)).length;
  target.textContent='最近操作 '+recent.length+' 条 · 运行中 '+running+' · 待处理 '+issues;
}
function renderRecordDetail(trace,target){
  target.dataset.runId=trace.runId;target.dataset.revision=trace.revision;
  const stages=trace.stageTrace||[],flow=trace.executionFlow||{},observation=flow.observability||{},requests=flow.requests||[];
  const steps=opsOrderSteps(stages.flatMap(stage=>stage.steps.map(step=>({...step,stageTitle:stage.title,stageId:stage.id}))));
  const resourceSteps=steps.filter(s=>s.resource);
  const binding=resourceSteps.find(s=>s.resource.kind==='resource-bound')?.resource;
  const methods=opsMethods(trace),stageName=id=>stages.find(s=>s.id===id)?.title||id||'未归属';
  const findings=[...(observation.findings||[]),...(trace.receiptFindings||[])];
  for(const review of trace.stageReviews||[])for(const finding of review.findings||[])findings.push({...finding,stageId:review.stageId,stepId:review.stepId,historical:review.latestInStage===false||review.currentProject===false,title:(finding.slideId?finding.slideId+' · ':'')+'阶段审核发现',message:finding.problem,source:'制作智能体声明 · 第 '+review.round+' 轮'+(review.latestInStage===false?' · 后续已有新审核':'')+(review.currentProject===false?' · 项目版本已变化（不表示问题已解决）':'')});
  for(const finding of trace.polish?.remainingIssues||[])findings.push({...finding,historical:trace.exportQualityCurrent===false,title:finding.slideId||'成稿问题',message:finding.problem});
  if(trace.error?.hint&&!findings.some(f=>f.message===trace.error.hint))findings.unshift({title:'任务异常',message:trace.error.hint,historical:false});
  let ui=opsViews.get(trace.runId);
  if(!ui){ui={tab:'calls',stage:'all',query:'',filter:'all',step:findings.find(f=>f.stepId)?.stepId||steps.at(-1)?.id,kind:'step',io:'overview'};opsViews.set(trace.runId,ui);}
  const latest=currentBuild();
  const changedBuild=Boolean(trace.buildId&&latest&&trace.buildId!==latest.id);
  const root=node('div',undefined,'ops-control-room record-console');
  const header=node('header',undefined,'ops-run-header'),identity=node('div'),kicker=node('div',undefined,'ops-run-kicker');
  kicker.append(node('span',changedBuild?'历史任务':'任务记录'),recordBadge(trace.status));
  const goal=trace.goal||trace.result?.summary||recordNames[trace.action]||'执行记录';identity.append(kicker,node('h2',goal.length>100?goal.slice(0,100)+'…':goal));if(goal.length>100){const details=node('details',undefined,'ops-goal-details');details.append(node('summary','查看完整任务目标'),node('p',goal));identity.append(details);}
  const route=trace.executionRoute||flow.route,meta=node('div',undefined,'ops-run-meta');
  const styleEvidence=trace.styleEvidence||trace.graph?.nodes?.find(n=>n.type==='task')?.styleEvidence;
  meta.append(opsLabel(route?.title||recordNames[trace.action]||'历史任务','route'),node('span',trace.action==='agent'?(styleEvidence?.driver?.actual?'执行驱动：'+opsDriverName(styleEvidence.driver.actual):'执行驱动未记录'):flow.driverTitle||'旧记录未保存驱动'),node('code',trace.workflow?.ref||trace.stageMethods?.workflowRef||'工作流未记录'));
  identity.append(meta);if(trace.readOnlyReason)identity.append(node('p',recordDisplay(trace.readOnlyReason),'ops-readonly-note'));const actions=node('div',undefined,'ops-run-actions');
  if(trace.workflowWarning)identity.append(node('p',trace.workflowWarning,'ops-readonly-note'));
  if(changedBuild){
    const latestPath=prefix+'/artifacts/'+encodeURIComponent(latest.id)+'/deck.';
    const revision='修订 '+latest.revision;
    actions.append(recordLink(revision+' · PPTX',latestPath+'pptx'));
    if(latest.office)actions.append(recordLink(revision+' · PDF',latestPath+'pdf'));
    const note=latest.reviewed&&latest.office?'已通过审核':latest.office?'已导出，待审核':'已构建，待导图';
    const status=node('p','当前'+revision+' '+note+'。下方为原任务的执行记录。','ops-revision-note');
    status.dataset.verified=String(!!(latest.reviewed&&latest.office));
    identity.prepend(status);
  }
  if(trace.buildId){
    const path=prefix+'/artifacts/'+encodeURIComponent(trace.buildId)+'/deck.';
    const links=changedBuild?node('details',undefined,'ops-prior-download'):actions;
    if(changedBuild){links.append(node('summary','任务原稿'));actions.append(links);}
    links.append(recordLink('下载 PPTX',path+'pptx'));
    if(trace.officeReport){
      const render=trace.officeReport.replaceAll('\\','/').split('/').at(-2);
      links.append(recordLink('下载 PDF',path+'pdf?render='+encodeURIComponent(render)));
    }
  }
  const refresh=node('button','刷新记录');refresh.type='button';refresh.addEventListener('click',()=>{recordRevision='';selectRecord(trace.runId);});actions.append(refresh);header.append(identity,actions);root.append(header);
  if(binding){
    const origin=node('div',undefined,'ops-origin');
    const title=(binding.title||'').replace(/_?Q[\da-f]{10}\.pptx$/i,'').replaceAll('_',' · ');
    origin.append(node('strong',binding.reused?'原件已复用':'已从夸克取件'),
      recordLink([title,binding.reference].filter(Boolean).join(' · '),'#settings/resources/templates/'+binding.reference));
    for(const [id,ref] of Object.entries(binding.pages)){
      const [code,n]=ref.split('#P');
      origin.append(recordLink(id+' ← 原第 '+n+' 页','#settings/resources/pages/'+code+'/'+n));
    }
    if(binding.notice)origin.append(node('span',binding.notice));
    root.append(origin);
  }
  if(trace.execution?.canResume&&trace.action!=='template-analyze'&&trace.runId!==el('task-panel').dataset.activeRun){const resume=node('button','继续此任务');resume.type='button';resume.disabled=busy||controlInFlight;resume.addEventListener('click',async()=>controlTask('resume',await json(prefix+'/api/agent/runs/'+trace.runId)));actions.append(resume);}
  if(trace.parentRunId){const previous=node('button','← 上一轮任务','ops-round-link');previous.type='button';previous.addEventListener('click',()=>selectRecord(trace.parentRunId));root.append(previous);}
  if(trace.followups?.length){const rounds=node('div',undefined,'ops-round-strip');rounds.append(node('span','后续轮次'));for(const follow of trace.followups){const next=node('button','第 '+follow.roundNumber+' 轮 · '+recordStatus(follow.status));next.type='button';next.addEventListener('click',()=>selectRecord(follow.id));rounds.append(next);}root.append(rounds);}
  const usage=trace.usage?.returnedUsage||{},tokens=usage.total_tokens??usage.totalTokens;
  const images=new Set((trace.polish?.visualRounds||trace.visualEvidence?.visualRounds||[]).flatMap(r=>(r.images||[]).map(p=>p.slideId))).size;
  const kpis=node('div',undefined,'ops-kpis');
  kpis.append(
    recordMetric('完成步骤',steps.filter(s=>s.status==='completed').length+' / '+steps.length),
    recordMetric('模型请求',requests.length),
    recordMetric(tokens==null?'用量未返回':requests.some(r=>(r.usage?.total_tokens??r.usage?.totalTokens)==null)?'部分用量 · Token':'用量 · Token',tokens==null?'—':tokens.toLocaleString()),
    recordMetric('本轮用时',recordDuration(observation.elapsedSeconds)),
    recordMetric('实图页数',images),
    recordMetric(changedBuild?'当时提醒记录 / 历史':'当前提醒记录 / 历史',findings.filter(f=>!f.historical).length+' / '+findings.filter(f=>f.historical).length));
  kpis.lastElementChild.title='按回执和检查记录计数。同一个问题可能被多次记录。';
  root.append(kpis);

  const topology=opsCard('制作流程',trace.status==='running'?'实时记录 · 线条仅表示标注的关系':'历史回看 · 线条仅表示标注的关系');topology.classList.add('ops-graph-card');
  const graphTools=node('div',undefined,'ops-graph-tools'),viewport=node('div',undefined,'ops-graph-viewport'),world=node('div',undefined,'ops-graph-world'),pipeline=node('nav');
  pipeline.className='ops-stage-strip';
  pipeline.setAttribute('aria-label','按阶段筛选记录');
  for(const stage of stages){
    const button=node('button');
    button.type='button';
    button.dataset.stage=stage.id;
    button.append(node('strong',stage.title),recordBadge(stage.status),node('small',stage.steps.length+' 步'));
    button.addEventListener('click',()=>{
      const active=ui.stage===stage.id;
      ui.query='';ui.filter='all';
      chooseStage(active?'all':stage.id,active?undefined:stage.steps.at(-1)?.id);
    });
    pipeline.append(button);
  }
  if(stages.length)root.append(pipeline);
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
  topology.append(graphTools,node('p','线条：执行先后（不代表依赖） · 阶段方法关联（虚线） · 收据证明的父子、产物和检查','ops-graph-legend'),viewport);const pendingFollow=state.follow&&trace.status==='running'&&activeOps.length>(state.lastOperationCount||0);state.lastOperationCount=activeOps.length;world.style.visibility='hidden';apply();
  const workspace=node('div',undefined,'ops-analysis-layout'),main=node('div',undefined,'ops-analysis-main'),side=node('aside',undefined,'ops-inspector-column');side.setAttribute('aria-label','问题与步骤检查器');
  const ledger=node('section',undefined,'ops-card ops-ledger'),tabs=node('div',undefined,'ops-tabs');tabs.setAttribute('role','tablist');
  const tabNames={calls:'执行记录'};
  if(resourceSteps.length)tabNames.resources='资源追踪';
  Object.assign(tabNames,{graph:'流程图',artifacts:'页图与交付',services:'模型用量',skills:'方法'});
  if(trace.design)tabNames.design='设计蓝图';
  for(const [id,title] of Object.entries(tabNames)){const button=node('button',title);button.type='button';button.dataset.tab=id;button.setAttribute('role','tab');button.addEventListener('click',()=>{
    ui.tab=id;
    if(id==='resources'&&(ui.kind!=='step'||!resourceSteps.some(s=>s.id===ui.step))){
      selectStep(resourceSteps.find(s=>s.resource.kind==='resource-bound')||resourceSteps[0]);
    }else drawMain();
  });tabs.append(button);}
  const body=node('div',undefined,'ops-tab-body');
  body.setAttribute('role','tabpanel');
  ledger.append(tabs,body);main.append(ledger);
  const issuePanel=opsCard(changedBuild?'原任务问题':'问题与提醒',findings.length+' 条记录'),inspector=opsCard('步骤详情','查看输入与结果');
  issuePanel.classList.add('ops-issue-panel');
  inspector.classList.add('ops-inspector');
  side.append(inspector,issuePanel);workspace.append(main,side);
  root.append(workspace);
  if(styleEvidence){
    const evidence=node('details',undefined,'ops-detail-fold');
    evidence.append(node('summary','首稿风格与执行依据'),opsStyleEvidence(styleEvidence));
    evidence.open=!!ui.showEvidence;
    evidence.addEventListener('toggle',()=>{ui.showEvidence=evidence.open;});
    root.append(evidence);
  }

  function chooseStage(stageId,stepId){ui.stage=stageId;ui.tab='calls';if(stepId){ui.step=stepId;ui.kind='step';}drawMain();drawInspector();}
  function selectStep(step){ui.step=step.id;ui.kind='step';ui.io='overview';ui.selectedGraph=graph.nodes.find(n=>n.type==='operation'&&n.stepId===step.id)?.id||null;highlight();drawMain();drawInspector();}
  function isBound(method,step){
    return method.boundSteps.includes(step.id)||!!step.childStepId&&method.boundSteps.includes(step.childStepId);
  }
  function stageMethods(step){
    const bound=methods.filter(m=>isBound(m,step));
    return bound.length?bound:methods.filter(m=>m.stageIds.includes(step.stageId));
  }
  function drawIssues(){
    for(const child of [...issuePanel.children].slice(1))child.remove();
    if(!findings.length){const empty=node('div',undefined,'ops-clear-state');empty.append(node('span','✓'),node('strong','暂无已记录问题'),node('small','工具成功与视觉验收分别记录'));issuePanel.append(empty);return;}
    for(const [index,finding] of findings.entries()){
      const button=node('button',undefined,'ops-issue-link record-issue-link');button.type='button';button.dataset.historical=String(!!finding.historical);
      const head=node('span',undefined,'ops-issue-top');head.append(opsLabel(finding.historical?'历史告警':changedBuild?'当时待处理':'待处理',finding.historical?'history':'error'),node('small',stageName(finding.stageId)));
      button.append(head,node('strong',finding.title||finding.slideId||'发现问题'),node('span',recordDisplay(finding.message||finding.problem||'查看具体发现')));
      button.addEventListener('click',()=>{ui.issue=index;ui.kind='issue';ui.selectedGraph=graph.nodes.find(n=>n.type==='check'&&n.message===finding.message)?.id||graph.nodes.find(n=>n.type==='operation'&&n.stepId===finding.stepId)?.id||null;highlight();if(finding.stepId){ui.step=finding.stepId;ui.stage=finding.stageId||'all';ui.tab='calls';}drawMain();drawInspector();});issuePanel.append(button);
    }
  }
  function drawMain(){
    for(const button of pipeline.children)button.setAttribute('aria-pressed',String(ui.stage===button.dataset.stage));
    for(const button of tabs.children)button.setAttribute('aria-selected',String(ui.tab===button.dataset.tab));body.replaceChildren();
    workspace.classList.toggle('show-graph',ui.tab==='graph');
    if(ui.tab==='graph'){
      if(inspector.parentElement!==topology)topology.append(inspector);
      body.append(topology);
      requestAnimationFrame(()=>{if(viewport.isConnected)layout();});
      return;
    }
    if(inspector.parentElement!==side)side.prepend(inspector);
    if(ui.tab==='calls')drawCalls();
    else if(ui.tab==='resources')drawResources();
    else if(ui.tab==='skills')drawSkills();
    else if(ui.tab==='services')drawServices();
    else if(ui.tab==='design')drawDesign();
    else drawArtifacts();
  }
  function drawResources(){
    const compare=originalComparison(trace,binding,ui,steps,selectStep);
    if(compare)body.append(compare);
    for(const step of resourceSteps){
      const r=step.resource;
      const row=node('section',undefined,'ops-resource-line');
      const view=r.scope==='templates'||r.kind==='resource-bound'?'templates':r.scope==='pages'?'pages':'assets';
      const scope=recordResourceScopes[r.scope]||'资源库';
      const count=r.matches?.length&&r.total>r.matches.length&&Number.isInteger(r.offset)
        ? (r.offset+1)+'–'+(r.offset+r.matches.length)+' / '+r.total : r.total+' 项';
      const title=r.kind==='resource-search'?scope+' · '+(r.focusTitle?[r.slideId,r.focusTitle].join(' '):r.query||'全部')+' · '+count :
        r.kind==='resource-view'?scope+' · 查看原页' : r.kind==='resource-bound'?
        (r.reused?'复用原版':'夸克取件并适配'):'核对原生对象 · '+r.total+' 个';
      const pick=node('button',title,'quiet-button');pick.type='button';pick.onclick=()=>selectStep(step);
      pick.setAttribute('aria-pressed',String(ui.step===step.id&&ui.kind==='step'));
      row.append(pick);
      for(const ref of r.matches||[r.reference]){
        if(!ref)continue;
        const [code,n]=ref.split('#P');
        const terms=r.matchTerms?.[ref];
        const label=terms?ref+' · '+(terms.join(' / ')||'同套备选'):ref;
        row.append(recordLink(label,'#settings/resources/'+view+'/'+code+(n?'/'+n:'')));
      }
      if(r.notice)row.append(node('small',r.notice));
      body.append(row);
    }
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
        const method=node('span',undefined,'ops-call-method');const linked=stageMethods(step);if(linked.length){method.append(node('code',linked[0].ref),node('small',isBound(linked[0],step)?'显式绑定 · '+step.stageTitle:'阶段方法 · '+step.stageTitle));}else method.append(node('span',step.stageTitle),node('small','未保存 Skill 绑定'));
        const state=node('span',undefined,'ops-call-state');state.append(recordBadge(step.status));if(step.callStatus==='completed')state.append(node('small','工具调用完成'));if(step.artifactStatus)state.append(node('small',({ready:'产物已就绪',needs_attention:'产物待处理',failed:'产物失败',pending:'产物待处理',unverified:'产物未验证'})[step.artifactStatus]||'产物状态未记录'));if(step.failures?.length)state.append(node('small',step.failures.length+' 条历史失败'));
        row.append(tool,method,state);row.addEventListener('click',()=>selectStep(step));rows.append(row);
      }
      if(!visible.length)rows.append(node('p','没有匹配的调用。可切换阶段或清除搜索。','ops-empty'));
      const footer=body.querySelector('.ops-ledger-footer');if(footer)footer.remove();body.append(node('p','显示 '+visible.length+' / '+steps.length+' 条操作 · 缺少工具名时标注未记录。','ops-ledger-footer'));
    }
    search.addEventListener('input',()=>{ui.query=search.value;drawRows();});filter.addEventListener('change',()=>{ui.filter=filter.value;drawRows();});drawRows();
  }
  function drawSkills(){
    const proof=trace.productionTrace;
    if(proof){
      const panel=node('section',undefined,'ops-profile'),head=node('div'),pages=Object.values(proof.handoff||{});
      const all=proof.packets>0&&proof.matched===proof.packets;
      head.append(node('strong','本次制作规范'),opsLabel(proof.frozen?'已核对任务副本':'副本未核对',proof.frozen?'loaded':'prepared'));
      panel.append(head);
      const packetText=proof.packets?proof.matched+' / '+proof.packets+' 份转发记录只有一条匹配的开发者消息':'暂无转发记录';
      panel.append(node('p',packetText+'。'+(all?'':'未核对的记录不计入。')+'记录范围仅限本次制作，不含另行发起的审读。'));
      if(pages.length){
        const matches=pages.filter(p=>p.verified).length;
        panel.append(node('p','逐页交接　'+matches+' / '+pages.length+' 页的蓝图版本、选用原页、文字框编号与素材选择对应实际填充。'));
      }
      if(proof.instructions){
        const details=node('details'),summary=node('summary','查看 AGENTS.md　·　'+proof.characters+' 字符');
        details.append(summary,node('pre',proof.instructions),node('code','SHA-256　'+proof.sha256));
        panel.append(details);
      }
      body.append(panel);
    }
    body.append(node('p','方法按本次任务的版本展示。加载、调用返回和提交失败分别统计，文件质量另行检查。','ops-tab-note'));
    for(const method of methods){
      const card=node('section',undefined,'ops-skill-card'),heading=node('div');
      heading.append(node('strong',method.title),opsLabel(opsMethodStates[method.state],method.state));
      const completed=method.invocationCount??method.boundSteps.length;
      const states=[method.stageIds.map(stageName).join(' / ')];
      if(method.catalogReturned)states.push('可用 Skill 目录');
      if((method.skillHelpLoaded||0)>0)states.push('按需加载 '+method.skillHelpLoaded+' 次');
      if(method.capabilityFailed)states.push('执行错误 '+method.capabilityFailed+' 次');
      if((method.capabilityRejected||0)>0)states.push('拒绝调用 '+method.capabilityRejected+' 次');
      if(method.driverLoaded&&!method.skillHelpLoaded)states.push('已随角色指令加载');
      states.push('调用返回 '+completed+' 次');
      if(method.rejectedSteps?.length)states.push('提交失败 '+method.rejectedSteps.length+' 次');
      states.push(method.boundSteps.length+' 个精确步骤绑定');
      card.append(heading,opsMethodButton(method),node('p',states.join(' · '),'ops-muted'));
      for(const id of method.rejectedSteps||[]){
        const step=steps.find(s=>s.id===id);if(!step)continue;
        const jump=node('button',step.resolvedBy?'查看已纠正的提交':'查看失败提交','quiet-button');
        jump.type='button';jump.onclick=()=>selectStep(step);card.append(jump);
      }
      const tools=node('div',undefined,'ops-capability-list');
      for(const tool of method.tools||[])tools.append(node('code',tool));
      card.append(node('p','方法声明的工具','ops-muted'),tools);
      const counts=method.toolInvocationCounts||{};
      if(Object.keys(counts).length){
        const used=node('p','按 Skill 实际调用：'+Object.entries(counts).map(([name,count])=>name+' × '+count).join('、'),'ops-muted');
        card.append(used);
      }
      card.append(node('small','对应当次任务'));body.append(card);
    }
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
          if(opinion.craft)row.append(node('p','独立设计判断 · '+craftLabel(opinion.craft)+'。'+opinion.craftEvidence));
          for(const issue of opinion.issues)row.append(node('p',issue));
          const m=review.measurements;
          if(m){
            const verdict={clear:'阅读清楚',needs_revision:'建议修改',uncertain:'暂不能判断'};
            row.append(node('p',(opinion.craft?'含设计判断 · ':'综合判断 · ')+verdict[review.combinedVerdict]),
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
    if(trace.workOrders?.length){
      const jobs=opsCard('Agent 工作单','主管分派与质检，专业会话只提交候选，宿主统一合稿与发布。');
      const roles={dispatch:'主管 · 分派',direction:'美术指导',resources:'原件与素材',chapter:'章节制作',reference:'宿主 · 代表页试排',reading:'主管 · 参照取舍',proof:'主管 · 选稿',quality:'主管 · 成品质检'};
      for(const work of trace.workOrders){
        const row=node('details',undefined,'ops-review');
        const status={running:'执行中',failed:'未完成',completed:'已完成',interrupted:'已中断'}[work.status]||work.status;
        row.append(node('summary',[roles[work.role]||work.role,work.pages.join('、'),status].join(' · ')),
          node('p',work.mission),node('p',work.skills.length?'分配方法：'+work.skills.join('、'):'本地编译 · 无模型请求'),
          node('small',work.role==='reference'?'仅生成试排图，不发布':work.tools.length?'开放工具：'+work.tools.join('、'):'结构化判断 · 无制作工具'));
        if(work.referenceMode){
          const reference=work.referenceMode==='source'?'代表页所在章':work.referenceMode==='contract'?'不沿用试排图，按设计合同执行':
            work.referenceReturned===true?'工具已返回参照图':work.referenceReturned===false?'可用，未取图':'可按需取图';
          row.append(node('p','视觉参照 '+work.referenceSlide+' · '+reference));
        }
        if(work.capabilityCatalog){
          const events=work.capabilityTrace||[],catalog=work.capabilityCatalog;
          row.append(node('p',events.some(e=>e.status==='catalog_returned')?'已返回 MCP 工具目录':'已分配目录，尚无 MCP 目录回执'));
          for(const skill of catalog.skills){
            const actions=events.filter(e=>e.skillRef===skill.ref),calls=actions.filter(e=>e.status==='invoked');
            const label=actions.some(e=>e.status==='loaded')?'已加载':'未加载';
            const detail=node('details',undefined,'ops-review');
            detail.append(node('summary',skill.ref+' · '+label+' · 调用返回 '+calls.length+' 次'));
            if(skill.pages)detail.append(node('p','适用页：'+skill.pages.join('、')));
            detail.append(node('p','可调用：'+skill.mcpTools.join('、')));
            for(const [key,title] of Object.entries({useWhen:'适用',avoidWhen:'不适用',requires:'准备',returns:'交接'}))detail.append(node('p',title+'：'+skill.boundary[key]));
            row.append(detail);
          }
          const labels={loaded:'返回方法正文',invoked:'调用返回',returned:'直接读取',rejected:'已拒绝',failed:'工具失败'};
          const causes={not_loaded:'尚未加载方法',page_not_assigned:'页不属于该方法',tool_not_declared:'工具未授权',unassigned_skill:'方法未分配',invalid_scope_or_arguments:'范围或参数不符'};
          for(const e of events)if(labels[e.status])row.append(node('p',[e.callId?'#'+e.callId:null,labels[e.status],e.skillRef,e.tool,causes[e.reason]||e.reason].filter(Boolean).join(' · '),'ops-muted'));
        }
        if(work.requests!=null)row.append(node('p','模型请求 '+work.requests+' 次'));
        if(work.inputPeak!=null)row.append(node('p','输入 token · 首次 '+(work.firstInput?.toLocaleString()??'未回报')+' / 峰值 '+work.inputPeak.toLocaleString()+' / 已回报累计 '+work.totalInput.toLocaleString()));
        if(work.summary)row.append(node('p',work.summary));
        if(work.errorType)row.append(node('p','异常：'+work.errorType+'，保留已完成成果。'));
        jobs.append(row);
      }
      body.append(jobs);
    }
    if(trace.artDirection){
      const art=trace.artDirection;
      const card=opsCard('整稿设计方向',art.language);
      card.append(node('p',art.sequence.map(s=>s.slideId+' '+s.role).join(' → ')),node('small',art.grid));
      for(const step of art.sequence){
        const detail=node('details',undefined,'ops-review'),plan=art.pages[step.slideId];
        detail.append(node('summary',step.slideId+' · '+plan.role),node('p',plan.focus),node('p',plan.transition));
        if(plan.basis)detail.append(node('small',plan.basis));
        if(plan.primaryEvidence)detail.append(node('p','主证据 · '+plan.primaryEvidence));
        for(const idea of plan.alternatives)detail.append(node('p','构图备选 · '+idea));
        if(plan.constraint)detail.append(node('p',plan.constraint));
        card.append(detail);
      }
      body.append(card);
    }
    if(trace.stageReviews?.length){const reviews=opsCard('阶段 / 轮次审核','智能体声明与工具证据分别记录；用量以供应商收据总计为准，检查工具零调用不代表制作流程零调用。');for(const review of trace.stageReviews){const entry=node('details',undefined,'ops-review');entry.append(node('summary',stageName(review.stageId)+' · 第 '+review.round+' 轮 · '+(review.currentProject===false?'已过期 · ':review.latestInStage===false?'历史审核 · ':'')+(review.status==='passed'?'声明通过':'有待处理发现')),node('p',review.summary));if(review.visualReadings){
      const verdicts={clear:'阅读清楚',needs_revision:'设计需修改',uncertain:'仍有疑问'};
      for(const reading of review.visualReadings){
        const image=review.pageImagesRead?.[reading.slideId], proof=image?.officeText;
        const task=image?.readerTask;
        entry.append(node('strong',reading.slideId+' · '+verdicts[reading.verdict]));
        if(reading.craft)entry.append(node('p',(review.reviewer==='supervisor'?'主管设计质检 · ':'作者设计自评 · ')+craftLabel(reading.craft)+'。'+(reading.craftEvidence||'未给出可核对的依据。')));
        const process=image?.compositionSignals?.processGeometry;
        if(process){
          const details=node('details',undefined,'ops-review');
          details.append(node('summary',`流程关系 · 箭头路径 ${process.arrowPaths} 条 · 待核落点 ${process.unmatchedTips.length} 处 · 文字相交线索 ${process.textIntersections.length} 处`));
          details.append(node('p',`原生双端绑定 ${process.bothEndsBound} 条；未解析箭头 ${process.unsupportedArrowIds.length} 条。`+process.scope));
          for(const tip of process.unmatchedTips)details.append(node('p',`路径 #${tip.shapeId} · 箭头坐标 ${tip.tipPt.join(', ')} pt · `+(tip.gapPt==null?'未找到可比轮廓':`距最近轮廓或路径 #${tip.nearestShapeId} 为 ${tip.gapPt} pt`)));
          for(const hit of process.textIntersections)details.append(node('p',`路径 #${hit.arrow} 与文字 #${hit.textShape}「${hit.label}」的实测范围相交`));
          entry.append(details);
        }
        if(image?.compositionSignals?.repeatedGroups>=3)entry.append(node('small','实测 '+image.compositionSignals.repeatedGroups+' 组相近的文字框结构。'+image.compositionSignals.inspect));
        if(task){
          if(task.objective||task.title)entry.append(node('p','原定目标 '+(task.objective||task.title)));
          if(task.bullets?.length)entry.append(node('p','要点 '+task.bullets.join(' · ')));
          if(task.readerQuestion)entry.append(node('p','设计提问 '+task.readerQuestion));
          const plan=image.designEvidence;
          if(plan?.takeaway)entry.append(node('p','预期结论 '+plan.takeaway));
          if(plan?.evidenceGrouping||plan?.visualChoice)entry.append(node('p','选图依据（设计阶段） '+[plan.evidenceGrouping,plan.visualChoice].filter(Boolean).join(' · ')));
        }
        entry.append(node('p','第一眼看到 '+reading.firstImpression),node('p',(review.reviewer==='supervisor'?'主管据图回答 ':'作者据图回答 ')+reading.readerAnswer),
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
      const issue=findings[ui.issue];if(!issue)return;inspector.append(opsLabel(issue.historical?'历史告警':changedBuild?'当时待处理':'当前待处理',issue.historical?'history':'error'),node('h4',issue.title||'发现问题'),node('p',recordDisplay(issue.message||issue.problem),'ops-issue-full'));
      if(issue.source)inspector.append(node('p',issue.source,'ops-muted'));if(issue.fix)inspector.append(node('p','修复建议：'+issue.fix));if(issue.stepId){const button=node('button','查看对应工具收据','ops-primary-button');button.type='button';button.addEventListener('click',()=>{const step=steps.find(s=>s.id===issue.stepId);if(step)selectStep(step);});inspector.append(button);}else inspector.append(node('p','该发现未保存明确的步骤绑定。','ops-muted'));return;
    }
    const step=steps.find(s=>s.id===ui.step);if(!step){inspector.append(node('p','选择一条调用，查看阶段、Skill、服务与原始输入输出。','ops-empty'));return;}
    const operationNode=graph.nodes.find(n=>n.type==='operation'&&n.stepId===step.id);inspector.append(recordBadge(step.status),node('h4',recordDisplay(operationNode?.label||step.title||'工具名未记录')),node('p',step.tool||'工具名未记录','ops-muted'));
    const ioTabs=node('div',undefined,'ops-inspector-tabs');for(const [id,title] of [['overview','概览'],['input','输入'],['output','结果']]){const button=node('button',title);button.type='button';button.setAttribute('aria-pressed',String(ui.io===id));button.addEventListener('click',()=>{ui.io=id;drawInspector();});ioTabs.append(button);}inspector.append(ioTabs);
    if(ui.io==='overview'){
      const fields=node('dl',undefined,'ops-facts');
      const facts=[['阶段',step.stageTitle]];
      const slide=step.contextSlideId||step.slideId;
      if(slide)facts.push(['大纲页',slide]);
      if(step.sourceSlide)facts.push(['原页',String(step.sourceSlide)]);
      if(step.contextFrameIds?.length)facts.push(['原文字框',step.contextFrameIds.join('、')]);
      const handoff=trace.productionTrace?.handoff||{};
      if(step.designRevisions){
        const ids=Object.keys(step.designRevisions);
        facts.push(['保存蓝图',ids.length+' 页']);
        const same=ids.filter(id=>handoff[id]?.blueprintRevision===step.designRevisions[id]);
        if(same.length)facts.push(['相同版本',same.length+' 页出现在交接记录中'],['填充核对',same.filter(id=>handoff[id].verified).length+' 页一致']);
      }
      if(step.tool==='ppt_fill_template_page'&&handoff[slide]?.sourceSlide===step.sourceSlide){
        const row=handoff[slide];
        facts.push(['当前蓝图',row.blueprintRevision?.slice(0,12)+'…'],['当前交接',row.verified?'原页、框号及素材一致':'尚未核对一致']);
      }
      if(step.materialChecks){
        for(const [id,item] of Object.entries(step.materialChecks)){
          const ids=item.pictureIds||[];
          const message=item.verified?'媒体一致 · 成品对象 '+ids.join('、'):'未核对一致';
          facts.push([id+' 素材',item.reference+' · 原对象 '+item.sourceShapeId+' · '+message]);
        }
      }
      if(step.reviewStatus)facts.push(['自查结论',step.reviewStatus==='needs_repair'?'画面仍需修改':'待处理']);
      if(step.resource){
        const r=step.resource;
        if(r.kind==='resource-bound')facts.push(['来源',r.reused?'已核对本机原件':'夸克网盘'],['原稿',r.originalPages+' 页'],['选用',Object.keys(r.pages).length+' 页']);
        else if(r.kind==='resource-search'){
          facts.push(['检索范围',recordResourceScopes[r.scope]||'资源库']);
          if(r.focusTitle)facts.push(['按页排序',r.focusTitle]);
          if(r.query||!r.focusTitle)facts.push(['关键词',r.query||'全部']);
          facts.push(['本次返回',(r.matches?.length||0)+' 项'],['匹配总数',r.total+' 项']);
        }
        else if(r.kind==='resource-objects'){
          facts.push([r.sourceOrigin?'可移植原图':'原生对象',r.total+' 个']);
          if(r.sourceOrigin)facts.push(['原件来源',r.sourceOrigin==='quark-download'?'本次从夸克读取':'本机已校验副本']);
        }
        if(r.reference)facts.push(['原件引用',r.reference]);
      }else facts.push(['服务',step.service||'旧记录未保存服务名']);
      if(step.fileCount)facts.push(['步骤附件',step.fileCount+' 项']);
      for(const [label,value] of facts)fields.append(node('dt',label),node('dd',value));
      inspector.append(fields);
      if(step.resolvedBy){
        const successor=steps.find(s=>s.id===step.resolvedBy);
        if(successor){
          const jump=node('button','已由后续调用纠正 · 查看结果','quiet-button');
          jump.type='button';jump.onclick=()=>selectStep(successor);inspector.append(jump);
        }
      }
      const linked=stageMethods(step);
      if(linked.length){
        const explicit=isBound(linked[0],step);
        inspector.append(node('h5',explicit?'本步调用的 Skill':'同阶段 Skill'));
        for(const method of linked){
          const button=opsMethodButton(method);
          if(!explicit)button.querySelector(':scope > span').textContent='本步无显式绑定';
          inspector.append(button);
        }
      }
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
  target.replaceChildren(root);drawMain();drawIssues();drawInspector();if(ui.focused&&ui.tab==='graph')focus.click();requestAnimationFrame(()=>{if(!viewport.isConnected)return;layout();if(pendingFollow&&state.follow){const last=positions.get(activeOps.at(-1)?.id);if(last){state.x=viewport.clientWidth/2-(last.x+last.w/2)*state.scale;state.y=viewport.clientHeight/2-(last.y+last.h/2)*state.scale;apply();}}});
}
document.addEventListener('DOMContentLoaded',()=>{el('record-status-expand')?.addEventListener('click',event=>{const open=el('task-panel').classList.toggle('record-status-open');event.currentTarget.setAttribute('aria-expanded',String(open));event.currentTarget.textContent=open?'收起执行摘要':'展开执行摘要';});for(const id of ['record-search','record-filter','record-include-raw'])el(id)?.addEventListener(id==='record-search'?'input':'change',paintRecordList);});
