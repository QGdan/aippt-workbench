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
