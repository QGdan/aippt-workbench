"use strict";
let outlineDraft=null,outlineDirty=false;
let outlineLayouts=null,layoutTimer;
const titlePolicyPicker=document.createElement('select');
titlePolicyPicker.id='title-policy';
titlePolicyPicker.add(new Option('按原意提炼','semantic'));
titlePolicyPicker.add(new Option('逐字保留','verbatim'));
const titleLabel=document.createElement('label');
titleLabel.className='route-picker';
titleLabel.append('上屏标题',titlePolicyPicker);
el('creation-route').closest('label').after(titleLabel);

// A save can change the revision and messages without changing the matching inputs.
function layoutRequestBody(){
  if(!outlineDraft||['hybrid','svg-native'].includes(el('creation-route').value))return null;
  return JSON.stringify({outline:outlineDraft.outline,templateId:currentTemplate(),route:el('creation-route').value});
}

function drawPageLayout(slot,page,match){
  const preview=node('img'),select=node('select'),reason=node('span',undefined,'muted');
  preview.loading='lazy';preview.alt='';
  select.disabled=busy;
  select.setAttribute('aria-label','第 '+slot.dataset.page+' 页换版');
  const label=layout=>'原版第 '+layout.sourceSlide+' 页 · '+layout.title;
  const recommended=page.options.find(layout=>layout.sourceSlide===page.selected);
  const inFamily=match.resourcePlan?.fixedReference&&!match.overrides.size;
  select.append(option('auto',inFamily?'AI 按内容选页':'推荐 · '+(recommended?label(recommended):match.familyId?'待选择原页或确认局部内容区':'自由构图（SVG）')));
  for(const layout of page.options)select.append(option(String(layout.sourceSlide),label(layout)));
  select.append(option('svg','明确不套用本页原版（独立 SVG）'));
  const update=()=>{
    const choice=match.overrides.get(page.slideId);
    select.value=choice===undefined?'auto':choice===null?'svg':String(choice);
    const current=inFamily?null:choice===undefined?recommended:page.options.find(layout=>layout.sourceSlide===choice);
    preview.hidden=!current?.preview;
    if(current?.preview){preview.src=prefix+current.preview;preview.alt=label(current)+'预览';}
    reason.textContent=inFamily?'制作时检索本套替换页与相关素材。':choice===undefined?page.reason:current?current.reason||current.notes:'本页不套用原版，使用 SVG 自由构图。';
    reason.title=current?.notes||'';
  };
  select.addEventListener('change',()=>{
    if(select.value==='auto')match.overrides.delete(page.slideId);
    else match.overrides.set(page.slideId,select.value==='svg'?null:Number(select.value));
    if(match.resourcePlan?.fixedReference){drawOutlineLayouts();return;}
    update();
    drawLayoutSummary(match);
  });
  const controls=node('div');controls.append(select,reason);
  slot.replaceChildren(preview,controls);slot.hidden=false;update();
}

function drawLayoutSummary(match){
  const summary=el('outline-layout-summary');
  summary.hidden=!match;
  summary.replaceChildren();
  if(match?.familyId)summary.append(node('strong',match.familyTitle));
  if(!match)return;
  let description=match.summary;
  if(match.pages&&match.overrides.size){
    const count=[...match.pages.values()].filter(page=>
      (match.overrides.has(page.slideId)?match.overrides.get(page.slideId):page.selected)!=null).length;
    description=`${count} / ${match.pages.size} 页使用原版，已手选 ${match.overrides.size} 页。`;
  }
  summary.append(node('span',description,'muted'));
  if(match.resourcePlan?.pending&&!match.resourcePlan.fixedReference){
    const list=node('div',undefined,'outline-candidates');
    for(const hit of match.resourcePlan.choices){
      const link=node('a',hit.title,'text-link');
      link.href='#settings/resources/templates/'+hit.reference;
      link.title=hit.reference+' · '+hit.pages+' 页';
      list.append(link);
    }
    summary.append(list);
  }
}

function drawOutlineLayouts(){
  const match=outlineLayouts;
  drawLayoutSummary(match);
  for(const slot of document.querySelectorAll('.outline-layout')){
    const page=match?.pages?.get(slot.dataset.slideId);
    if(page)drawPageLayout(slot,page,match);
    else {slot.hidden=true;slot.replaceChildren();}
  }
}

async function fetchOutlineLayouts(match){
  try {
    const result=await json(prefix+'/api/template-match',{method:'POST',headers:{'Content-Type':'application/json','X-Pptflow':'workbench'},body:match.body});
    if(match!==outlineLayouts)return;
    match.resourcePlan=result.resourcePlan;
    if(result.familyId){
      match.pages=new Map(result.pages.map(page=>[page.slideId,page]));
      match.familyId=result.familyId;match.familyTitle=result.familyTitle;
    }
    match.summary=result.summary||(result.familyId?'可在同套内换版。':'暂无匹配原版，可继续制作。');
  }catch{
    if(match!==outlineLayouts)return;
    match.summary='暂时无法推荐版式，可按当前设置继续制作。';
  }
  drawOutlineLayouts();
}

function refreshOutlineLayouts({editing=false,redraw=false}={}){
  const body=layoutRequestBody();
  if(body===(outlineLayouts?.body??null)){
    if(redraw)drawOutlineLayouts();
    return;
  }
  clearTimeout(layoutTimer);
  outlineLayouts=body?{body,overrides:new Map(),summary:'正在匹配原版…'}:null;
  drawOutlineLayouts();
  if(!outlineLayouts)return;
  if(editing)layoutTimer=setTimeout(fetchOutlineLayouts,400,outlineLayouts);
  else fetchOutlineLayouts(outlineLayouts);
}

function outlineControls() {
  el('save-outline').disabled=busy||!outlineDraft||!outlineDirty;
  el('compose-outline').disabled=busy||!outlineDraft;
  el('outline-add-page').hidden=!outlineDraft;
  el('outline-add-page').disabled=busy;
  el('outline-chat').querySelector('button').disabled=busy;
  el('outline-chat').querySelector('button').textContent=outlineDraft?'修改大纲':'生成大纲';
  for(const input of document.querySelectorAll('#outline-pages input,#outline-pages textarea,#outline-pages button,#outline-pages select,#outline-summary input,#outline-summary textarea'))input.disabled=busy||input.dataset.boundary==='true';
}

function dirtyOutline(){outlineDirty=true;refreshOutlineLayouts({editing:true});el('outline-status').textContent='有未保存的修改；发送聊天或制作PPT时会先保存。';outlineControls();}

async function loadOutlineView() {
  const result=await json(prefix+'/api/outline');
  if(outlineDirty&&outlineDraft){outlineControls();return;}
  outlineDraft=result.draft;renderOutlineView();
}

function renderOutlineView() {
  const target=el('outline-pages');target.replaceChildren();el('outline-summary').replaceChildren();
  if(!outlineDraft){
    refreshOutlineLayouts();
    target.append(el('outline-welcome').content.cloneNode(true));
    for(const button of target.querySelectorAll('[data-example]')){
      button.addEventListener('click',()=>{
        const input=el('outline-message');
        input.setRangeText(button.dataset.example,input.selectionStart,input.selectionEnd,'end');
        input.focus();
      });
    }
    outlineControls();
    return;
  }
  const content=outlineDraft.outline;
  const deckTitle=node('input');deckTitle.value=content.title;deckTitle.maxLength=200;deckTitle.setAttribute('aria-label','大纲总标题');deckTitle.addEventListener('input',()=>{content.title=deckTitle.value;dirtyOutline();});
  const narrative=node('textarea');narrative.value=content.narrative;narrative.rows=2;narrative.maxLength=1500;narrative.setAttribute('aria-label','叙事主线');narrative.addEventListener('input',()=>{content.narrative=narrative.value;dirtyOutline();});
  el('outline-summary').append(deckTitle,labeled('叙事主线',narrative),node('p',content.pages.length+' 页 · 大纲版本 '+outlineDraft.revision,'outline-version'));
  if(outlineDraft.materialReading?.documents.length){const reading=outlineDraft.materialReading,characters=reading.documents.reduce((n,d)=>n+(d.readCharacters||0),0);el('outline-summary').append(node('p','已读取 '+reading.documents.length+' 份资料的可解析文字，共 '+characters.toLocaleString()+' 字符'+(reading.mode==='summarized'?'；分段笔记已缓存，大纲使用压缩摘要，可按原文核对细节。':'。'),'muted'));}
  for(const [index,page] of content.pages.entries()) {
    const card=node('article',undefined,'outline-card');card.dataset.slideId=page.slideId;
    const heading=node('div',undefined,'outline-card-heading');heading.append(node('span',String(index+1).padStart(2,'0'),'outline-index'));
    for(const [label,move] of [['上移',-1],['下移',1],['删除',0]]) {
      const button=node('button',label,'quiet-button');button.type='button';button.disabled=busy || (move===-1&&index===0)||(move===1&&index===content.pages.length-1)||(move===0&&content.pages.length===1);
      button.dataset.boundary=String((move===-1&&index===0)||(move===1&&index===content.pages.length-1)||(move===0&&content.pages.length===1));
      button.addEventListener('click',()=>{if(move){[content.pages[index],content.pages[index+move]]=[content.pages[index+move],content.pages[index]];}else content.pages.splice(index,1);dirtyOutline();renderOutlineView();});heading.append(button);
    }
    const title=node('input');title.value=page.title;title.maxLength=160;title.setAttribute('aria-label','第'+(index+1)+'页标题');title.addEventListener('input',()=>{page.title=title.value;dirtyOutline();});
    const objective=node('textarea');objective.rows=2;objective.value=page.objective;objective.setAttribute('aria-label','页面目标');objective.addEventListener('input',()=>{page.objective=objective.value;dirtyOutline();});
    const bullets=node('textarea');bullets.rows=Math.max(3,page.bullets.length);bullets.value=page.bullets.join('\n');bullets.setAttribute('aria-label','逐行编辑要点');bullets.addEventListener('input',()=>{page.bullets=bullets.value.split('\n').map(s=>s.trim()).filter(Boolean);dirtyOutline();});
    const layout=node('div',undefined,'outline-layout');layout.hidden=true;
    layout.dataset.slideId=page.slideId;layout.dataset.page=String(index+1);
    card.append(heading,title,layout,labeled('页面目标',objective),labeled('内容要点（每行一条）',bullets));
    const detail=node('details'),summary=node('summary','视觉建议与讲稿');detail.append(summary);
    for(const [field,label]of [['visualSuggestion','视觉建议'],['notes','本页讲稿']]){const input=node('textarea');input.rows=3;input.value=page[field];input.addEventListener('input',()=>{page[field]=input.value;dirtyOutline();});detail.append(labeled(label,input));}card.append(detail);
    if(page.sourceIds.length)card.append(node('p','资料：'+page.sourceIds.join('、'),'muted'));
    target.append(card);
  }
  refreshOutlineLayouts({redraw:true});
  el('outline-messages').replaceChildren(...outlineDraft.messages.map(message=>{
    const entry=node('div',undefined,'outline-message '+message.role);entry.append(node('strong',message.role==='user'?'你':'AI'),node('p',message.content));return entry;
  }));
  el('outline-skills').textContent='本阶段方法：'+(outlineDraft.skillTitles||[]).join(' · ');
  el('outline-status').textContent=outlineDirty?'有未保存的修改。':outlineDraft.sourcesChanged?'资料已更新，可让AI结合新资料调整大纲。':'大纲已保存，可继续讨论或制作PPT。';
  outlineControls();
}

async function saveOutlineEdits() {
  if(!outlineDirty)return;
  const body={outlineRevision:outlineDraft.revision,outline:outlineDraft.outline};
  outlineDirty=false;const done=await submit('outline-save',JSON.stringify(body));
  if(done?.status!=='completed'){outlineDirty=true;outlineControls();throw Error(done?.message||'大纲未保存，请检查内容或刷新重试。');}
  await loadOutlineView();
}

async function createOutlineFromForm() {
  if(!state.model.ready){openSettings('main');return;}
  const previous=await json(prefix+'/api/outline');
  const body={brief:{purpose:el('topic').value,audience:el('audience').value,durationMinutes:el('duration').valueAsNumber,scene:el('scene').value},
    instruction:el('generation-instruction').value,pageCount:el('outline-page-count').valueAsNumber,outlineRevision:previous.draft?.revision||0};
  el('generate-dialog').close();outlineDirty=false;activateView('outline');el('outline-status').textContent='正在理解资料与规划逐页内容…';
  const done=await submit('outline-create',JSON.stringify(body));
  if(done?.status!=='completed')el('outline-status').textContent=done?.message||'大纲未生成，请检查模型连接。';
}

el('new-outline').addEventListener('click',()=>el('open-generate').click());
el('save-outline').addEventListener('click',()=>saveOutlineEdits().catch(error=>{el('outline-status').textContent=error.message;}));
el('outline-add-page').addEventListener('click',()=>{outlineDraft.outline.pages.push({slideId:'slide_'+crypto.randomUUID().slice(0,10),title:'新页面',objective:'说明本页重点',bullets:['待完善的内容'],visualSuggestion:'',notes:'',sourceIds:[]});dirtyOutline();renderOutlineView();});
el('outline-chat').addEventListener('submit',async event=>{
  event.preventDefault();if(busy)return;
  if(!state.model.ready){openSettings('main');return;}
  const message=el('outline-message').value.trim();if(!message)return;
  try {
    if(!outlineDraft){
      el('outline-status').textContent='正在理解需求与资料，整理大纲…';
      const done=await submit('outline-create',JSON.stringify({brief:{scene:'report',purpose:message.slice(0,160),audience:'相关听众',durationMinutes:5},instruction:message,pageCount:null,outlineRevision:0}));
      if(done?.status==='completed'){el('outline-message').value='';await loadOutlineView();}else el('outline-status').textContent=done?.message||'暂未生成大纲，请检查模型连接。';return;
    }
    await saveOutlineEdits();el('outline-status').textContent='AI 正在调整当前大纲…';
    const done=await submit('outline-chat',JSON.stringify({outlineRevision:outlineDraft.revision,message}));
    if(done?.status==='completed'){el('outline-message').value='';await loadOutlineView();el('outline-messages').scrollTop=el('outline-messages').scrollHeight;}
    else el('outline-status').textContent=done?.message||'本次修改未完成。';
  }catch(error){el('outline-status').textContent=error.message;}
});
el('compose-outline').addEventListener('click',async()=>{
  if(busy||!outlineDraft)return;if(!state.model.ready){openSettings('main');return;}
  try {
    await getTemplateCatalog().catch(error=>{el('template-status').textContent=error.message;});
    await saveOutlineEdits();
    const body={goal:'严格按照当前保存的大纲和所选路线制作PPT。保留顺序、标题含义、事实和原讲稿。按原版空间提炼短标题时将完整标题保留在讲稿。出处、署名、提示、警告及免责声明只写入对应页讲稿。自动模式优先复用原版，尊重逐页版式选择。原版页按冻结适配规则处理对象，自由构图页使用 SVG。交付实际PPTX和页图；发现问题明确记录，不自动再次生成、重试或扩展范围，不重新规划内容。',mode:'create',route:el('creation-route').value,automatic:true,firstDraftOnly:true,workflowRef:state.workflowRef,brief:outlineDraft.outline.brief,outlineRevision:outlineDraft.revision};
    if(['presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72'].includes(body.workflowRef)){
      body.titlePolicy=titlePolicyPicker.value;
      body.goal=body.goal.replace('按原版空间提炼短标题时将完整标题保留在讲稿。',body.titlePolicy==='semantic'?'允许按原意提炼上屏标题，原题留在讲稿。':'逐字保留原标题。');
    }
    if(body.route==='hybrid')body.goal=body.goal.replace('自动模式优先复用原版，尊重逐页版式选择。原版页按冻结适配规则处理对象，自由构图页使用 SVG。','保留蓝金原生背景，使用透明 SVG 自由排版前景。');
    body.templateId=body.route==='hybrid'?'blue-gold-sail':body.route==='svg-native'?'auto':currentTemplate();body.compositionStyle=currentComposition();
    if(outlineLayouts?.overrides.size&&outlineLayouts.body===layoutRequestBody()){
      body.layoutFamily=outlineLayouts.familyId;
      body.layoutOverrides=Object.fromEntries(outlineLayouts.overrides);
    }
    activateView('tasks');await submit('agent',JSON.stringify(body));
  }catch(error){el('outline-status').textContent=error.message;}
});
