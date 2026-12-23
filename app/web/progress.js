"use strict";
function progressContent(execution,compact=false){
  const box=node('div',undefined,'execution-content'),heading=node('div',undefined,'execution-heading');
  const status={running:'执行中',completed:'已完成',failed:'待继续',interrupted:'已中断，可继续',paused:'已暂停',waiting_credentials:'等待连接',attention:'待处理'}[execution.status]||execution.status;
  heading.append(node('strong',execution.stage),node('span',status,'execution-status'));box.append(heading);
  const info=node('div',undefined,'execution-info');info.append(node('span',execution.cacheMessage));
  if(execution.stream&&execution.status==='running'){
    const stream=execution.stream;info.append(node('span',stream.characters?'已接收 '+stream.characters.toLocaleString()+' 字符 · '+(stream.ageSeconds>30?'等待后续内容':'流式接收中'):'正在等待模型首段响应'));
  }
  box.append(info);
  if(execution.pageCount){const bar=node('progress');bar.max=execution.pageCount;bar.value=execution.cachedPages;bar.setAttribute('aria-label','已缓存的页面');box.append(bar);}
  const skills=execution.current?.skills||[];
  if(execution.current?.reviewedPages!==undefined)box.append(node('p','已看图检查 '+execution.current.reviewedPages+' 页 · 已针对性修改 '+(execution.current.repairedPages||0)+' 页'+(execution.current.round?' · 第 '+execution.current.round+' 轮':''),'execution-methods'));
  if(skills.length)box.append(node('p','当前方法：'+skills.map(s=>s.title+' '+s.ref).join(' · '),'execution-methods'));
  if(!compact){
    const stages=new Map();for(const stage of execution.stages||[])stages.set(stage.stageId,stage);
    const names={planning:'资料与大纲',production:'原生页面制作',refinement:'精修与返修',delivery:'交付与导出',intake:'资料理解',outline:'生成大纲','outline-refine':'讨论与保存大纲',design:'视觉与布局',draft:'页面制作',refine:'页面修改',polish:'看图精修',repair:'针对性返修',review:'返修复查',check:'质量检查',deliver:'编译与导出',office:'桌面编辑往返',visual:'插图'};
    names['template-index']='模板视觉标注';
    const list=node('div',undefined,'execution-stages');for(const stage of stages.values()){const row=node('div');row.append(node('strong',(names[stage.stageId]||stage.stageId)+' · '+({completed:'已完成',running:'执行中',reused:'已复用',error:'需调整',paused:'已暂停',interrupted:'已中断',waiting_credentials:'等待模型连接',waiting_environment:'等待运行环境'}[stage.status]||stage.status)),node('p',stage.message||stage.status),node('small',(stage.skills||[]).map(s=>s.title+' · '+s.ref).join(' / ')));list.append(row);}box.append(list);
    if(execution.pages?.length){const detail=node('details');detail.append(node('summary','查看已保存页面（'+execution.cachedPages+'）'));const pages=node('ol');for(const page of execution.pages)pages.append(node('li',page.index+'. '+page.title+' · 已缓存'));detail.append(pages);box.append(detail);}
    box.append(node('p','页面内容与布局在本机保存；接收片段不等于完整页面。继续时复用完成结果，只处理未完成步骤。','muted'));
  }
  return box;
}

function drawRunProgress(){
  const dock=el('run-progress'),execution=state?.execution;
  const visible=execution&&(execution.status==='running'||execution.canResume);
  dock.hidden=!visible;
  if(!visible){document.documentElement.style.setProperty('--execution-height','0px');return;}
  const content=progressContent(execution,true),actions=node('div',undefined,'execution-actions');
  if(execution.canResume && state.job?.id===execution.runId){
    const job=state.job;
    const kind=job.action==='template-analyze'?'模板标注':job.action==='agent'?'文稿制作与修改':job.stage;
    const date=job.createdAt?new Date(job.createdAt).toLocaleDateString('zh-CN'):'';
    content.prepend(node('span',[state.brief?.purpose,kind,date].filter(Boolean).join(' · '),'muted'));
  }
  const link=node('a','查看阶段记录','text-link');link.href='#tasks';link.addEventListener('click',e=>{e.preventDefault();activateView('tasks');});actions.append(link);
  if(execution.canResume){const button=node('button','从已保存进度继续','primary');button.type='button';button.disabled=busy||controlInFlight;button.addEventListener('click',()=>controlTask('resume'));actions.append(button);}
  dock.replaceChildren(content,actions);requestAnimationFrame(()=>document.documentElement.style.setProperty('--execution-height',dock.offsetHeight+'px'));
}

function methodContent(value){
  const wrapper=node('div',undefined,'method-document');
  wrapper.append(node('p','输入：'+(value.method.inputs||value.title)),node('p','产物：'+(value.method.outputs||'见方法正文')));
  wrapper.append(node('code',value.entry));
  const source=value.provenance;
  if(source.repository)wrapper.append(node('p','来源：'+source.repository+(source.commit?' @'+source.commit.slice(0,12):''),'muted'));
  const body=value.instructions.replace(/^---[\s\S]*?---\s*/,'');
  for(const block of body.split(/\n\s*\n/)){if(!block.trim())continue;const heading=block.match(/^#{1,4}\s+(.+)/);wrapper.append(node(heading?'h4':'p',heading?heading[1]:block));}
  return wrapper;
}
