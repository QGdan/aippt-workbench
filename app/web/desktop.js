"use strict";
let desktopCopy=sessionStorage.getItem('desktop-copy:'+prefix)||'';
function desktopControls(){
  if(!state)return;const build=currentBuild();
  el('edit-undo').disabled=busy||!state.editorHistory?.canUndo;el('edit-redo').disabled=busy||!state.editorHistory?.canRedo;
  for(const id of ['desktop-open','desktop-render'])el(id).disabled=busy||!build;
  el('desktop-import').disabled=busy;el('desktop-sync').disabled=busy||!desktopCopy;
}
function drawDesktop(){
  el('desktop-tools').hidden=mode!=='office';const build=currentBuild();
  el('desktop-download').hidden=!build;if(build)el('desktop-download').href=prefix+'/artifacts/'+build.id+'/deck.pptx';
  if(!el('desktop-status').dataset.message)el('desktop-status').textContent=state.officeSource?'已载入「'+state.officeSource.filename+'」。浏览器为内容预览，PowerPoint 实景以原文件为准。':'也可下载文件，在其他设备修改后导入 .pptx。';
  desktopControls();
}
function desktopMessage(message){el('desktop-status').dataset.message='true';el('desktop-status').textContent=message;}
for(const [id,action]of [['edit-undo','editor-undo'],['edit-redo','editor-redo']])el(id).addEventListener('click',()=>submit(action));
el('desktop-open').addEventListener('click',async()=>{
  if(busy||!currentBuild())return;
  try{const result=await json(prefix+'/api/office-open',{method:'POST',headers:{'X-Pptflow':'workbench'},body:JSON.stringify({buildId:currentBuild().id,application:el('desktop-app').value})});desktopCopy=result.buildId;sessionStorage.setItem('desktop-copy:'+prefix,desktopCopy);desktopMessage(result.message);desktopControls();}catch(error){desktopMessage(error.message);}
});
el('desktop-import').addEventListener('click',()=>el('desktop-file').click());
el('desktop-file').addEventListener('change',async event=>{
  const file=event.target.files[0];if(!file||busy)return;
  desktopMessage('正在导入修改稿，保留桌面排版…');
  const result=await submit('office-import',file,{'X-Filename':encodeURIComponent(file.name)});
  if(result?.status==='completed'){desktopCopy='';sessionStorage.removeItem('desktop-copy:'+prefix);mode='office';desktopMessage('已导入「'+file.name+'」，可以选择区域让 AI 继续修改，或刷新实景预览。');drawPage();}
  else desktopMessage(result?.message||'导入未完成，当前稿已保留。');
  event.target.value='';desktopControls();
});
el('desktop-sync').addEventListener('click',async()=>{
  if(busy||!desktopCopy)return;
  desktopMessage('正在读取桌面已保存的修改…');
  const result=await submit('office-sync',JSON.stringify({buildId:desktopCopy}));
  if(result?.status==='completed'){desktopCopy='';sessionStorage.removeItem('desktop-copy:'+prefix);mode='office';desktopMessage('桌面修改已同步，可以继续用 AI 修改。');drawPage();}
  else desktopMessage(result?.message||'同步未完成，请先在桌面应用保存文件。');desktopControls();
});
el('desktop-render').addEventListener('click',async()=>{if(currentBuild()){const result=await submit('render',JSON.stringify({buildId:currentBuild().id}));desktopMessage(result?.status==='completed'?'实景预览已更新。':result?.message||'暂时无法导图；请保存并关闭桌面文件后重试。');}});

async function loadStageSkills(){
  try{
    const response=await json(prefix+'/api/agent/workflows');const workflow=response.workflows.find(w=>w.ref===state.workflowRef)||response.workflows[0];
    el('skill-workflow').replaceChildren(node('strong',workflow.title),node('span',workflow.ref,'revision'));
    el('stage-skills').replaceChildren(...workflow.stages.map((stage,index)=>{
      const section=node('section',undefined,'skill-stage'),header=node('div',undefined,'skill-stage-heading');header.append(node('span',String(index+1).padStart(2,'0'),'stage-number'),node('h3',stage.goal));section.append(header);
      for(const skill of stage.skills){
        const detail=node('details',undefined,'skill-item'),summary=node('summary',skill.title),body=node('div',undefined,'skill-method-body');
        detail.append(summary,node('code',skill.ref),node('p',skill.description),node('p','可用工具：'+skill.tools.map(t=>t.title).join('、'),'muted'),body);
        let loaded=false;detail.addEventListener('toggle',async()=>{if(!detail.open||loaded)return;loaded=true;body.textContent='正在读取本阶段方法原文…';try{const value=await json(prefix+'/api/agent/skills/'+encodeURI(skill.ref));body.replaceChildren(methodContent(value));}catch(error){body.textContent=error.message;loaded=false;}});section.append(detail);
      }return section;
    }));el('skills-status').textContent='阶段按任务需要调用，可跳过或返回；这里展示当前方法，不要求逐项执行。';
  }catch(error){el('skills-status').textContent=error.message;}
}
async function loadDesignLibrary(){
  const target=el('design-library');if(target.childElementCount)return;
  try{const response=await json(prefix+'/api/design-library');if(response.upstream){
    const library=response.upstream,row=node('article',undefined,'design-style-row'),templates=node('button','打开模板库','secondary');templates.type='button';templates.addEventListener('click',()=>openSettings('templates'));
    row.append(node('h3','视觉风格'),node('p','自动设计可结合 '+library.visualStyles.length+' 种视觉风格，按内容选择图形与配图。下方三套为参考样页，整套版式总览与下载在模板库查看。'),templates);target.append(row);
  }for(const style of response.styles){
    const row=node('article',undefined,'design-style-row'),image=node('img');image.src=prefix+'/design-library/'+style.id+'.png';image.alt=style.title+'的真实 PowerPoint 样页';image.loading='lazy';
    const download=node('a','下载可编辑样页','text-link');download.href=prefix+'/design-library/'+style.id+'.pptx';
    const preview=node('a');preview.href=image.src;preview.target='_blank';preview.rel='noopener';preview.title='查看样页大图';preview.append(image);
    row.append(preview,node('h3',style.title),node('p',style.description),node('small',style.layouts+' 种原生预设与自由编排 · 封面、论证、对比、流程、数据与收束'),download);target.append(row);
  }}catch(error){target.textContent=error.message;}
}
function drawTemplatePreference(){
  const id=currentTemplate();el('template-preference').textContent='下次制作优先：'+({auto:'由 AI 选择',presentation_core:'通用演示',editorial_bleed:'图文叙事'}[id]||'由 AI 选择');
  for(const button of document.querySelectorAll('[data-template-id]')){const selected=button.dataset.templateId===id;button.textContent=selected?'已选择':'设为优先模板';button.setAttribute('aria-pressed',String(selected));}
}
async function loadTemplateLibrary(){
  drawTemplatePreference();const target=el('template-library');if(target.childElementCount)return;
  try{const value=await json(prefix+'/api/template-library');for(const template of value.templates){
    const row=node('article',undefined,'template-entry'),heading=node('div',undefined,'template-heading'),title=node('div'),actions=node('div',undefined,'template-actions');title.append(node('h3',template.title),node('p',template.pages+' 种版式 · 可编辑母版与版式'));
    const choose=node('button','设为优先模板','secondary');choose.type='button';choose.dataset.templateId=template.id;choose.addEventListener('click',()=>{localStorage.setItem('ppt-template:'+prefix,template.id);drawTemplatePreference();});
    const download=node('a','下载 PPTX','text-link');download.href=prefix+template.download;actions.append(choose,download);heading.append(title,actions);
    const preview=node('a',undefined,'template-overview'),image=node('img');preview.href=prefix+template.overview;preview.target='_blank';preview.rel='noopener';preview.setAttribute('aria-label','打开'+template.title+'的版式总览');image.src=preview.href;image.alt=template.title+'：'+template.pages+'页 PowerPoint 实际版式总览';image.loading='lazy';preview.append(image);row.append(heading,preview);target.append(row);
  }drawTemplatePreference();el('template-status').textContent='总览来自 PowerPoint 实际导图，图片为 AI 生成示例，制作时替换为本次素材。选择仅用于下次制作，当前文稿不会改变。';}catch(error){el('template-status').textContent=error.message;}
}
el('template-auto').addEventListener('click',()=>{localStorage.removeItem('ppt-template:'+prefix);drawTemplatePreference();});
el('polish-deck').addEventListener('click',async()=>{if(busy)return;if(!state.model.ready){openSettings('main');return;}activateView('tasks');await submit('agent',JSON.stringify({goal:'对当前PPT整稿进行实际看图诊断、针对性精修、返修复查。保留标题、事实、数据、讲稿和页序；先调用build_preview看图精修，不根据文字概览盲改。',mode:'improve',automatic:true,workflowRef:state.workflowRef,maxTurns:8}));});
el('polish-page').addEventListener('click',async()=>{if(busy||!selectedPage)return;if(!state.model.ready){openSettings('main');return;}const id=selectedPage,index=state.deck.slides.findIndex(p=>p.slideId===id);activateView('tasks');await submit('agent',JSON.stringify({goal:'只对当前第'+(index+1)+'页进行实际看图精修，突出本页主张和关键数据，整理重复页脚与阅读层级。保留标题、原始事实、数量、来源、限定和讲稿。其他页面保持不变，先调用build_preview检查所选页，再针对性修改与复查。',mode:'improve',automatic:true,workflowRef:state.workflowRef,reviewSlides:[id],maxTurns:8}));});
