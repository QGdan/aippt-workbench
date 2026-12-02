"use strict";
let outlineDraft=null,outlineDirty=false;

function outlineControls() {
  el('save-outline').disabled=busy||!outlineDraft||!outlineDirty;
  el('compose-outline').disabled=busy||!outlineDraft;
  el('outline-add-page').hidden=!outlineDraft;
  el('outline-add-page').disabled=busy;
  el('outline-chat').querySelector('button').disabled=busy;
  el('outline-chat').querySelector('button').textContent=outlineDraft?'修改大纲':'生成大纲';
  for(const input of document.querySelectorAll('#outline-pages input,#outline-pages textarea,#outline-pages button,#outline-summary input,#outline-summary textarea'))input.disabled=busy||input.dataset.boundary==='true';
}

function dirtyOutline(){outlineDirty=true;el('outline-status').textContent='有未保存的修改；发送聊天或制作PPT时会先保存。';outlineControls();}

async function loadOutlineView() {
  const result=await json(prefix+'/api/outline');
  if(outlineDirty&&outlineDraft){outlineControls();return;}
  outlineDraft=result.draft;renderOutlineView();
}

function renderOutlineView() {
  const target=el('outline-pages');target.replaceChildren();el('outline-summary').replaceChildren();
  if(!outlineDraft){const welcome=node('div',undefined,'planning-welcome');welcome.append(node('span','01','welcome-index'),node('h2','先说说你想讲什么'),node('p','主题、听众、使用场景，或任何还没想清楚的想法。'),node('p','右侧可添加资料；没有资料也能从主题开始。','muted'));target.append(welcome);outlineControls();return;}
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
    card.append(heading,title,labeled('页面目标',objective),labeled('内容要点（每行一条）',bullets));
    const detail=node('details'),summary=node('summary','视觉建议与讲稿');detail.append(summary);
    for(const [field,label]of [['visualSuggestion','视觉建议'],['notes','本页讲稿']]){const input=node('textarea');input.rows=3;input.value=page[field];input.addEventListener('input',()=>{page[field]=input.value;dirtyOutline();});detail.append(labeled(label,input));}card.append(detail);
    if(page.sourceIds.length)card.append(node('p','资料：'+page.sourceIds.join('、'),'muted'));
    target.append(card);
  }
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
    await saveOutlineEdits();
    const body={goal:'严格按照当前保存的大纲制作可编辑PPT。保留逐页顺序、标题、重点和讲稿，根据所选风格与已上传资料设计配色、字体层级和逐页构图，制作后自动看图精修、返修复查，再交付PPTX和预览，不重新规划内容。',mode:'create',automatic:true,workflowRef:state.workflowRef,designStyle:document.querySelector('.design-picker').hidden?'auto':el('design-style').value,brief:outlineDraft.outline.brief,outlineRevision:outlineDraft.revision,maxTurns:12,maxModelRequests:Math.min(128,16+outlineDraft.outline.pages.length*4)};
    body.templateId=currentTemplate();activateView('tasks');await submit('agent',JSON.stringify(body));
  }catch(error){el('outline-status').textContent=error.message;}
});
