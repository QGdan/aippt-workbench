"use strict";
let externalTemplatePage=0,externalTemplateRequest=0;
let externalTemplatePending=[];
async function loadTemplateIndex(){
  const sequence=++externalTemplateRequest,status=el('external-template-status');
  try{
    const value=await json(prefix+'/api/template-index?q='+encodeURIComponent(el('external-template-search').value)+'&offset='+externalTemplatePage);
    if(sequence!==externalTemplateRequest)return;
    externalTemplatePending=value.items.filter(item=>item.status==='pending').map(item=>item.id);
    el('external-template-label-page').disabled=busy||!externalTemplatePending.length;
    el('external-template-count').textContent=value.stats.total+' 份资源 · '+value.stats.tagged+' 份已标注 · '+value.stats.uniquePreviews+' 张独立预览';
    const list=el('external-template-list');list.replaceChildren();
    if(!value.items.length)list.append(node('p',value.stats.total?'没有匹配结果，试试用空格分开的场景、风格或配色。':'导入云端处理节点生成的索引清单后，可在这里检索模板预览。PPT原件保留在外部资源库。','muted'));
    for(const item of value.items){
      const card=node('article',undefined,'external-template-entry');
      if(item.preview){const open=node('button',undefined,'external-template-open');open.type='button';open.setAttribute('aria-label','放大查看'+item.title);const image=node('img');image.src=prefix+item.preview;image.alt=item.title+'模板预览';image.loading='lazy';open.append(image);open.addEventListener('click',()=>{el('external-template-preview-title').textContent=item.title;el('external-template-preview-image').src=prefix+item.preview;el('external-template-preview-image').alt=item.title;el('external-template-preview-dialog').showModal();});card.append(open);}
      const body=node('div'),heading=node('div',undefined,'external-template-heading');heading.append(node('h3',item.title),node('span',({tagged:'已标注',pending:'待标注',preview_missing:'待获取预览'})[item.status],'template-kind'));body.append(heading);
      if(item.labels){
        body.append(node('p',item.labels.description,'external-template-description'));
        const all=[...new Set([...item.labels.scenes,...item.labels.styles,...item.labels.colors,...item.labels.layouts,item.labels.density])];
        const primary=[...new Set([...item.labels.scenes.slice(0,2),...item.labels.styles.slice(0,2),...item.labels.colors.slice(0,2),...item.labels.layouts.slice(0,2)])];
        const tags=labels=>{const target=node('div',undefined,'external-template-tags');for(const label of labels){const button=node('button',label,'quiet-button');button.type='button';button.addEventListener('click',()=>{el('external-template-search').value=label;externalTemplatePage=0;loadTemplateIndex();});target.append(button);}return target;};
        body.append(tags(primary));const more=node('details',undefined,'external-template-details');more.append(node('summary','全部 '+all.length+' 个标签与判断依据 · '+item.labels.density),node('p',item.labels.description),tags(all));if(item.labels.limitations.length)more.append(node('p',item.labels.limitations.join('；'),'muted'));body.append(more);
      }
      body.append(node('p',(item.matchStatus==='matched'?'已关联PPT':'PPT关联待核对')+' · '+(item.adapted?(templateCanUse(item)?'已适配 Codex 制作：':'仅供预览：')+item.templateTitle:'外部引用 · 视觉参考，尚未适配制作'),'muted'));
      if(item.adapted){const use=node('button',templateChoiceLabel(item),'secondary');use.type='button';use.disabled=!templateCanUse(item);use.addEventListener('click',async()=>{await getTemplateCatalog();if(chooseTemplate(item.templatePackId))activateView('outline');});body.append(use);}
      if(item.status==='pending'){const analyze=node('button','AI标注这张预览','secondary');analyze.type='button';analyze.disabled=busy;analyze.addEventListener('click',async()=>{if(!state.model.ready){openSettings('main');return;}analyze.disabled=true;try{const result=await submit('template-analyze',JSON.stringify({ids:[item.id]}));if(result?.status==='completed')await loadTemplateIndex();else status.textContent=result?.message||'标注尚未完成，可在生成记录中继续。';}catch(error){status.textContent=error.message;}finally{analyze.disabled=busy;}});body.append(analyze);}
      card.append(body);list.append(card);
    }
    el('external-template-previous').disabled=externalTemplatePage===0;el('external-template-next').disabled=externalTemplatePage+value.items.length>=value.total;
    status.textContent=value.total?'当前显示 '+(externalTemplatePage+1)+'–'+(externalTemplatePage+value.items.length)+' / '+value.total+' 份':'';
  }catch(error){status.textContent=error.message;}
}
let externalTemplateSearchTimer;
el('external-template-search').addEventListener('input',()=>{clearTimeout(externalTemplateSearchTimer);externalTemplateSearchTimer=setTimeout(()=>{externalTemplatePage=0;loadTemplateIndex();},250);});
el('external-template-refresh').addEventListener('click',loadTemplateIndex);
el('external-template-preview-close').addEventListener('click',()=>el('external-template-preview-dialog').close());
el('external-template-label-page').addEventListener('click',async()=>{if(!externalTemplatePending.length||busy)return;if(!state.model.ready){openSettings('main');return;}try{const result=await submit('template-analyze',JSON.stringify({ids:externalTemplatePending}));if(result?.status==='completed')await loadTemplateIndex();else el('external-template-status').textContent=result?.message||'标注进度已保存。';}catch(error){el('external-template-status').textContent=error.message;}});
el('external-template-previous').addEventListener('click',()=>{externalTemplatePage=Math.max(0,externalTemplatePage-24);loadTemplateIndex();});
el('external-template-next').addEventListener('click',()=>{externalTemplatePage+=24;loadTemplateIndex();});
el('external-template-import').addEventListener('change',async event=>{
  const file=event.target.files[0];if(!file)return;const status=el('external-template-status');
  try{
    let changed=0,count=0,batch=[];
    const flush=async()=>{if(!batch.length)return;const response=await fetch(prefix+'/api/template-index/import',{method:'POST',headers:{'Content-Type':'application/json','X-Pptflow':'workbench'},body:JSON.stringify({entries:batch})});const result=await response.json();if(!response.ok)throw Error(result.error||'索引导入失败');changed+=result.changed;count+=batch.length;batch=[];status.textContent='已导入 '+count+' 条…';};
    const add=async line=>{if(!line.trim())return;batch.push(JSON.parse(line));if(batch.length===25)await flush();};
    if(file.name.toLowerCase().endsWith('.jsonl')){const reader=file.stream().pipeThrough(new TextDecoderStream()).getReader();let pending='';try{while(true){const {done,value}=await reader.read();if(done)break;pending+=value;let end;while((end=pending.indexOf('\n'))>=0){await add(pending.slice(0,end));pending=pending.slice(end+1);}}await add(pending);}finally{reader.releaseLock();}}
    else{if(file.size>20*1024*1024)throw Error('大索引请使用JSONL格式，以便分批读取。');const data=JSON.parse(await file.text()),entries=Array.isArray(data)?data:data.entries;if(!Array.isArray(entries))throw Error('索引清单应为JSON数组、entries对象或JSONL。');for(const entry of entries){batch.push(entry);if(batch.length===25)await flush();}}
    await flush();externalTemplatePage=0;await loadTemplateIndex();status.textContent='已导入 '+count+' 条索引，更新 '+changed+' 条。';
  }catch(error){status.textContent=error.message;}finally{event.target.value='';}
});
