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
  el('desktop-download').hidden=!build;if(build){el('desktop-download').href=prefix+'/artifacts/'+build.id+'/deck.pptx';el('desktop-download').textContent='下载当前编辑候选';}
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
        detail.append(summary,node('code',skill.ref),node('p',skill.description));
        if(skill.boundary){
          for(const [key,label] of Object.entries({useWhen:'适用',avoidWhen:'不适用',requires:'准备',returns:'交付'}))detail.append(node('p',label+'：'+skill.boundary[key]));
          detail.append(node('p','声明工具（以工单授权为准）：'+skill.mcpTools.join('、'),'muted'));
        }else detail.append(node('p','可用工具：'+skill.tools.map(t=>t.title).join('、'),'muted'));
        detail.append(body);
        let loaded=false;detail.addEventListener('toggle',async()=>{if(!detail.open||loaded)return;loaded=true;body.textContent='正在读取本阶段方法原文…';try{const value=await json(prefix+'/api/agent/skills/'+encodeURI(skill.ref));body.replaceChildren(methodContent(value));}catch(error){body.textContent=error.message;loaded=false;}});section.append(detail);
      }return section;
    }));el('skills-status').textContent='阶段按任务需要调用，可跳过或返回；这里展示当前方法，不要求逐项执行。';
  }catch(error){el('skills-status').textContent=error.message;}
}
function drawCompositionPreference(){
  const value=currentComposition(),selected=document.querySelector('[name="composition-style"][value="'+value+'"]');
  if(value==='auto')localStorage.removeItem('ppt-composition:'+prefix);
  for(const input of document.querySelectorAll('[name="composition-style"]'))input.checked=input.value===value;
  el('outline-composition').textContent='构图偏好 · '+(selected?.dataset.title||{auto:'按内容自由构图',template:'模板原色',editorial:'编辑叙事',swiss:'瑞士网格'}[value]);
}
let designLibraryLoading=false;
async function loadDesignLibrary(){
  const target=el('design-library');if(target.childElementCount||designLibraryLoading)return;
  designLibraryLoading=true;
  try{
    const response=await json(prefix+'/api/design-library');
    if(!response.compositionStyles)throw new Error('当前服务尚未载入构图偏好，请在服务更新后重新打开此面板。');
    const field=node('fieldset',undefined,'composition-picker'),choices=node('div',undefined,'composition-options');
    field.append(node('legend','下一次新建任务的构图'));
    for(const style of response.compositionStyles){
      const label=node('label',undefined,'composition-option'),input=node('input'),sketch=node('span',undefined,'composition-sketch');
      const title=style.id==='auto'?'自动 · 按内容自由构图':style.title;
      input.type='radio';input.name='composition-style';input.value=style.id;input.dataset.title=title;
      sketch.dataset.composition=style.id;sketch.setAttribute('aria-hidden','true');
      for(let i=0;i<5;i++)sketch.append(node('i'));
      label.append(input,node('strong',title),sketch,node('span',style.id==='auto'?'按内容、素材与信息关系选择构图，并匹配合适配色。':style.description,'composition-description'));
      input.addEventListener('change',()=>{if(!input.checked)return;if(input.value==='auto')localStorage.removeItem('ppt-composition:'+prefix);else localStorage.setItem('ppt-composition:'+prefix,input.value);drawCompositionPreference();refreshOutlineLayouts();});
      choices.append(label);
    }
    field.append(choices,node('p','自动模式结合构图偏好、信息关系和原生能力选版。手选原版时保留原件授权边界。','muted'));
    const principles=node('section',undefined,'composition-principles'),list=node('ul');
    principles.append(node('h3','自动如何判断'));
    for(const rule of response.compositionStyles.find(style=>style.id==='auto')?.rules||[])list.append(node('li',rule));
    principles.append(list);
    const palettes=node('section',undefined,'palette-library'),grid=node('div',undefined,'palette-grid');
    palettes.append(node('h3','按内容选择配色'),node('p','以下色板说明各颜色的用途，供自动配色参考。手选原生模板时沿用其原版配色。','muted'),grid);
    const roleNames={paper:'页面底色',surface:'内容底色',ink:'正文与标题',muted:'次级说明',accent:'局部强调',secondary:'辅助强调',tertiary:'补充强调',line:'分隔线',soft:'浅色衬底',dark:'深色背景',inverse:'反白文字',success:'成功状态',warning:'提醒状态',danger:'风险状态',info:'信息状态',onPaper:'页面底色上的文字',onSurface:'内容底色上的文字',onSoft:'浅色衬底上的文字',onDark:'深色背景上的文字',onAccent:'强调底色上的文字'};
    for(const profile of response.paletteProfiles||[]){
      const card=node('article',undefined,'palette-profile'),roles=node('dl',undefined,'palette-roles');card.dataset.paletteId=profile.id;
      card.append(node('h4',profile.title),node('p',Array.isArray(profile.guidance)?profile.guidance.join('；'):profile.guidance,'palette-guidance'));
      for(const [role,color]of Object.entries(profile.roles||{})){
        if(typeof color!=='string'||!/^#?[0-9a-f]{6}$/i.test(color))continue;
        const hex=(color.startsWith('#')?color:'#'+color).toUpperCase(),item=node('div',undefined,'palette-role'),swatch=node('span',undefined,'palette-swatch');
        swatch.style.backgroundColor=hex;swatch.setAttribute('aria-hidden','true');
        const name=node('dt',roleNames[role]||role);name.append(node('span',role,'palette-role-token'));
        item.append(swatch,name,node('dd',hex));roles.append(item);
      }
      card.append(roles);grid.append(card);
    }
    if(!grid.childElementCount)grid.append(node('p','当前服务暂无色板；新任务仍按内容自动配色。','muted'));
    target.replaceChildren(field,principles,palettes);drawCompositionPreference();
  }catch(error){const message=node('p',error.message,'muted'),retry=node('button','重新读取');retry.type='button';retry.addEventListener('click',()=>{target.replaceChildren();loadDesignLibrary();});target.replaceChildren(message,retry);}
  finally{designLibraryLoading=false;}
}
el('outline-composition').addEventListener('click',()=>openSettings('design'));
drawCompositionPreference();
el('polish-deck').addEventListener('click',async()=>{if(busy)return;if(!state.model.ready){openSettings('main');return;}activateView('tasks');await submit('agent',JSON.stringify({goal:'对当前PPT整稿进行实际看图诊断、针对性精修、返修复查。保留标题、事实、数据、讲稿和页序；先通过 ppt_view 查看已有 Office 页图，确无可用页图时才用 ppt_publish 导出，再按实际情况修改并使用 ppt_check 检查。',mode:'improve',automatic:true,workflowRef:state.workflowRef}));});
el('polish-page').addEventListener('click',async()=>{if(busy||!selectedPage)return;if(!state.model.ready){openSettings('main');return;}const id=selectedPage,index=state.deck.slides.findIndex(p=>p.slideId===id);activateView('tasks');await submit('agent',JSON.stringify({goal:'只对当前第'+(index+1)+'页进行实际看图精修，突出本页主张和关键数据，整理重复页脚与阅读层级。保留标题、原始事实、数量、来源、限定和讲稿。其他页面保持不变；先用 ppt_view 查看已有页图，确无可用页图时才用 ppt_publish 导出，再按实际情况修改并使用 ppt_check 检查。',mode:'improve',automatic:true,workflowRef:state.workflowRef,reviewSlides:[id]}));});
