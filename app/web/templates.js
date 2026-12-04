"use strict";
let templateCatalog=[],templatePreview=null,templatePage=0,templateOverview=false,templateLoading=false;
const templateNames={auto:'自动选择内置设计',presentation_core:'通用演示',editorial_bleed:'图文叙事'};
function templateChoiceLabel(template){return template.supportedDrivers?.length===1&&template.supportedDrivers[0]!==el('agent-driver').value?'切换兼容驱动并使用':'使用此模板';}
let templateCatalogRequest;
function getTemplateCatalog(){
  if(!templateCatalogRequest)templateCatalogRequest=json(prefix+'/api/template-library').then(value=>{
    templateCatalog=value.templates;for(const template of templateCatalog)templateNames[template.id]=template.title;
    drawTemplatePreference();return value;
  }).catch(error=>{templateCatalogRequest=null;throw error;});
  return templateCatalogRequest;
}

function drawTemplatePreference(){
  const routeSelect=el('creation-route');
  if(state?.creationRoutes&&routeSelect){
    const chosen=routeSelect.value==='auto'?(localStorage.getItem('ppt-route:'+prefix)||'auto'):routeSelect.value;
    routeSelect.replaceChildren(...state.creationRoutes.map(route=>{const option=node('option',route.title+(route.available?'':' · 尚未接入'));option.value=route.id;option.disabled=!route.available;return option;}));
    routeSelect.value=state.creationRoutes.some(r=>r.id===chosen&&r.available)?chosen:'auto';
  }
  const id=currentTemplate(),name=templateNames[id]||templateNames.auto;
  el('template-preference').textContent='下次制作：'+name;
  el('outline-template-name').textContent=name;
  document.querySelector('.design-picker').hidden=templateCatalog.some(template=>template.id===id&&template.kind==='design');
  for(const button of document.querySelectorAll('[data-template-id]')){
    const selected=button.dataset.templateId===id;
    const template=templateCatalog.find(t=>t.id===button.dataset.templateId);
    const choice=template?templateChoiceLabel(template):'使用此模板';button.textContent=choice.startsWith('切换')?choice:selected?'已选择':choice;button.setAttribute('aria-pressed',String(selected));
    button.closest('.template-entry')?.classList.toggle('is-selected',selected);
  }
  if(templatePreview)el('template-preview-use').textContent=templateChoiceLabel(templatePreview);
}

function chooseTemplate(id){
  const template=templateCatalog.find(t=>t.id===id);
  if(template?.supportedDrivers?.length===1&&!template.supportedDrivers.includes(el('agent-driver').value)){
    el('agent-driver').value=template.supportedDrivers[0];el('agent-driver').dispatchEvent(new Event('change'));
  }
  if(id==='auto')localStorage.removeItem('ppt-template:'+prefix);
  else localStorage.setItem('ppt-template:'+prefix,id);
  drawTemplatePreference();
}

function drawTemplatePage(){
  const slides=templatePreview.slides||[],page=slides[templatePage],image=el('template-preview-image');
  image.src=prefix+(templateOverview?templatePreview.overview:page.image);
  image.alt=templatePreview.title+' · '+(templateOverview?'整套版式总览':page.title);
  el('template-preview-count').textContent=templateOverview?'整套总览 · '+templatePreview.pages+' 种版式':String(templatePage+1).padStart(2,'0')+' / '+templatePreview.pages+' · '+page.title;
  el('template-preview-overview').setAttribute('aria-pressed',String(templateOverview));
  el('template-preview-single').setAttribute('aria-pressed',String(!templateOverview));
  el('template-preview-previous').disabled=templateOverview||templatePage===0;
  el('template-preview-next').disabled=templateOverview||templatePage===slides.length-1;
  for(const button of el('template-preview-pages').children)button.setAttribute('aria-pressed',String(!templateOverview&&Number(button.dataset.page)===templatePage));
  el('template-preview-surface').classList.toggle('is-overview',templateOverview);
}

function openTemplatePreview(template){
  templatePreview=template;templatePage=0;templateOverview=false;
  el('template-preview-title').textContent=template.title;
  el('template-preview-description').textContent=template.description;
  el('template-preview-download').href=prefix+template.download;
  el('template-preview-pages').replaceChildren(...template.slides.map((slide,index)=>{
    const button=node('button',String(index+1).padStart(2,'0')+' '+slide.title);button.type='button';button.dataset.page=index;
    button.addEventListener('click',()=>{templatePage=index;templateOverview=false;drawTemplatePage();});return button;
  }));
  drawTemplatePage();drawTemplatePreference();el('template-preview-dialog').showModal();
}

async function loadTemplateLibrary(){
  drawTemplatePreference();const target=el('template-library');if(target.childElementCount||templateLoading)return;
  templateLoading=true;try{
    await getTemplateCatalog();const designs=templateCatalog.filter(t=>t.kind==='design').length;
    el('template-library-count').textContent=designs+' 套设计模板 · '+(templateCatalog.length-designs)+' 套结构版式';
    for(const template of templateCatalog){
      const row=node('article',undefined,'template-entry'),heading=node('div',undefined,'template-heading'),title=node('div');
      row.dataset.kind=template.kind;row.dataset.search=[template.title,template.description,...(template.categories||[])].join(' ').toLowerCase();
      title.append(node('span',(template.kind==='design'?(template.categories||[]).join(' / '):'结构版式')+' · 16:9','template-kind'),node('h3',template.title),node('p',template.pages+(template.kind==='design'?' 页完整样稿':' 种布局')+' · 原生可编辑'+(template.mode==='native-pptx'?(template.supportedDrivers?.includes('codex')?' · 支持手选原版内容适配':' · 当前 Codex 驱动不可用'):'')));
      heading.append(title);const preview=node('button',undefined,'template-cover');preview.type='button';
      preview.setAttribute('aria-label','预览'+template.title+'的封面和全部版式');
      const image=node('img');image.src=prefix+template.cover;image.alt=template.title+'的 PowerPoint 实际封面';image.loading='lazy';
      preview.append(image,node('span','查看封面与内页','template-cover-action'));preview.addEventListener('click',()=>openTemplatePreview(template));
      const actions=node('div',undefined,'template-actions'),choose=node('button','使用这套版式','secondary');choose.type='button';choose.dataset.templateId=template.id;
      choose.addEventListener('click',()=>chooseTemplate(template.id));
      const download=node('a','下载 PPTX','text-link');download.href=prefix+template.download;
      actions.append(choose,download);row.append(heading,preview,actions);target.append(row);
    }
    drawTemplatePreference();filterTemplateLibrary();el('template-status').textContent='自动选择仅覆盖内置设计包；受支持的原生 PPTX 模板可手动选择。预览与下载来自同一份 PowerPoint；样稿内容仅作设计演示，当前文稿保持不变。';
  }catch(error){el('template-status').textContent=error.message;}finally{templateLoading=false;}
}
el('agent-driver').addEventListener('change',()=>{drawTemplatePreference();if(el('external-template-list').childElementCount)loadTemplateIndex();});
el('creation-route').addEventListener('change',event=>localStorage.setItem('ppt-route:'+prefix,event.target.value));

function filterTemplateLibrary(){
  const query=el('template-search').value.trim().toLowerCase(),kind=document.querySelector('[data-template-filter][aria-pressed="true"]').dataset.templateFilter;let count=0;
  for(const row of el('template-library').children){row.hidden=!!((kind!=='all'&&row.dataset.kind!==kind)||(query&&!row.dataset.search.includes(query)));if(!row.hidden)count++;}
  el('template-filter-status').textContent=count?'显示 '+count+' 套模板':'没有匹配的模板，可更换关键词。';
}
el('template-search').addEventListener('input',filterTemplateLibrary);
for(const button of document.querySelectorAll('[data-template-filter]'))button.addEventListener('click',()=>{for(const other of document.querySelectorAll('[data-template-filter]'))other.setAttribute('aria-pressed',String(other===button));filterTemplateLibrary();});

el('template-auto').addEventListener('click',()=>chooseTemplate('auto'));
el('outline-template-browse').addEventListener('click',()=>openSettings('templates'));
el('template-preview-close').addEventListener('click',()=>el('template-preview-dialog').close());
el('template-preview-use').addEventListener('click',()=>{chooseTemplate(templatePreview.id);el('template-preview-dialog').close();});
el('template-preview-overview').addEventListener('click',()=>{templateOverview=true;drawTemplatePage();});
el('template-preview-single').addEventListener('click',()=>{templateOverview=false;drawTemplatePage();});
for(const [id,step]of [['template-preview-previous',-1],['template-preview-next',1]])el(id).addEventListener('click',()=>{templatePage+=step;drawTemplatePage();});
el('template-preview-dialog').addEventListener('keydown',event=>{
  if(templateOverview||!['ArrowLeft','ArrowRight'].includes(event.key)||event.target.closest('#template-preview-pages'))return;
  const next=templatePage+(event.key==='ArrowLeft'?-1:1);
  if(next>=0&&next<templatePreview.slides.length){event.preventDefault();templatePage=next;drawTemplatePage();}
});
drawTemplatePreference();
getTemplateCatalog().catch(error=>{el('template-status').textContent=error.message;});
