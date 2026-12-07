"use strict";
let templateCatalog=[],templatePreview=null,templatePage=0,templateOverview=false,templateLoading=false;
const templateNames={auto:'自动 · 按内容配色与自由构图'};
function templateCanUse(template){return (template.sourceKind==='native-adapted'||template.mode==='native-pptx'||template.templateMode==='native-pptx')&&template.productionReady===true&&template.supportedDrivers?.includes('codex')===true;}
function templateChoiceLabel(template){return templateCanUse(template)?'使用此模板':'外部参考 · 尚未适配制作';}
const templateSourceNames={'native-adapted':'原生模板 · 可用于制作','native-legacy':'外部参考 · 尚未适配',reference:'外部参考','external-reference':'外部参考'};
let templateCatalogRequest;
function getTemplateCatalog(){
  if(!templateCatalogRequest)templateCatalogRequest=json(prefix+'/api/template-library').then(value=>{
    templateCatalog=value.templates.filter(template=>templateCanUse(template)||['native-legacy','reference','external-reference'].includes(template.sourceKind));for(const template of templateCatalog)templateNames[template.id]=template.title;
    if(currentTemplate()!=='auto'&&!templateCatalog.some(template=>template.id===currentTemplate()&&templateCanUse(template))){localStorage.removeItem('ppt-template:'+prefix);localStorage.removeItem('ppt-route:'+prefix);el('creation-route').value='auto';}
    drawTemplatePreference();return value;
  }).catch(error=>{templateCatalogRequest=null;throw error;});
  return templateCatalogRequest;
}

function drawTemplatePreference(){
  const routeSelect=el('creation-route');
  if(state?.creationRoutes&&routeSelect){
    const chosen=routeSelect.value==='auto'?(localStorage.getItem('ppt-route:'+prefix)||'auto'):routeSelect.value;
    routeSelect.replaceChildren(...state.creationRoutes.map(route=>{const title=route.id==='auto'?(currentTemplate()==='auto'?'按内容配色与自由构图':'按所选原生模板匹配'):route.title;const option=node('option',title+(route.available?'':' · 尚未接入'));option.value=route.id;option.disabled=!route.available;return option;}));
    routeSelect.value=state.creationRoutes.some(r=>r.id===chosen&&r.available)?chosen:'auto';
    if(routeSelect.value==='auto')localStorage.removeItem('ppt-route:'+prefix);
  }
  const id=currentTemplate(),name=templateNames[id]||templateNames.auto;
  el('template-preference').textContent='下次制作：'+name;
  el('outline-template-name').textContent=name;
  el('creation-route-note').textContent=id==='auto'?'自动按内容选择配色与自由构图；也可手选原生模板。':'所选原生模板保留原版配色与版式，构图偏好用于新增自由对象。';
  for(const button of document.querySelectorAll('[data-template-id]')){
    const selected=button.dataset.templateId===id;
    const template=templateCatalog.find(t=>t.id===button.dataset.templateId);
    const choice=template?templateChoiceLabel(template):'使用此模板';button.disabled=!!template&&!templateCanUse(template);button.textContent=button.disabled?choice:selected?'已选择':choice;button.setAttribute('aria-pressed',String(selected));
    button.closest('.template-entry')?.classList.toggle('is-selected',selected);
  }
  if(templatePreview){el('template-preview-use').textContent=templateChoiceLabel(templatePreview);el('template-preview-use').disabled=!templateCanUse(templatePreview);}
}

function chooseTemplate(id){
  const template=templateCatalog.find(t=>t.id===id);
  if(id!=='auto'&&(!template||!templateCanUse(template)))return false;
  if(id==='auto'){localStorage.removeItem('ppt-template:'+prefix);localStorage.removeItem('ppt-route:'+prefix);el('creation-route').value='auto';}
  else localStorage.setItem('ppt-template:'+prefix,id);
  drawTemplatePreference();
  return true;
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
  el('template-preview-download').hidden=!template.download;
  if(template.download)el('template-preview-download').href=prefix+template.download;
  el('template-preview-pages').replaceChildren(...template.slides.map((slide,index)=>{
    const button=node('button',String(index+1).padStart(2,'0')+' '+slide.title);button.type='button';button.dataset.page=index;
    button.addEventListener('click',()=>{templatePage=index;templateOverview=false;drawTemplatePage();});return button;
  }));
  drawTemplatePage();drawTemplatePreference();el('template-preview-dialog').showModal();
}

async function loadTemplateLibrary(){
  drawTemplatePreference();const target=el('template-library');if(target.childElementCount||templateLoading)return;
  templateLoading=true;try{
    await getTemplateCatalog();
    el('template-library-count').textContent=templateCatalog.filter(templateCanUse).length+' 套原生模板可用于制作；外部资源可在外部模板索引中浏览参考。';
    for(const template of templateCatalog){
      const row=node('article',undefined,'template-entry'),heading=node('div',undefined,'template-heading'),title=node('div');
      const source=templateCanUse(template)?templateSourceNames['native-adapted']:templateSourceNames[template.sourceKind];
      row.dataset.kind=template.kind;row.dataset.sourceKind=template.sourceKind;row.dataset.productionReady=String(templateCanUse(template));row.dataset.search=[template.title,template.description,source,...(template.categories||[])].join(' ').toLowerCase();
      title.append(node('span',source+' · '+(template.categories||[]).join(' / ')+' · 16:9','template-kind'),node('h3',template.title),node('p',template.pages+' 页预览 · '+(templateCanUse(template)?'原生可编辑 · 手选后按声明适配内容':'视觉参考，尚未适配制作')));
      heading.append(title);const preview=node('button',undefined,'template-cover');preview.type='button';
      preview.setAttribute('aria-label','预览'+template.title+'的封面和全部版式');
      const image=node('img');image.src=prefix+template.cover;image.alt=template.title+'的 PowerPoint 实际封面';image.loading='lazy';
      preview.append(image,node('span','查看封面与内页','template-cover-action'));preview.addEventListener('click',()=>openTemplatePreview(template));
      const actions=node('div',undefined,'template-actions'),choose=node('button','使用这套版式','secondary');choose.type='button';choose.dataset.templateId=template.id;
      choose.addEventListener('click',()=>chooseTemplate(template.id));
      actions.append(choose);
      if(template.download){const download=node('a','下载 PPTX','text-link');download.href=prefix+template.download;actions.append(download);}
      row.append(heading,preview,actions);target.append(row);
    }
    drawTemplatePreference();filterTemplateLibrary();el('template-status').textContent='默认按内容配色与自由构图。手选原生模板后保留原版设计并按适配声明制作；外部参考尚未适配时不可直接用于制作。';
  }catch(error){el('template-status').textContent=error.message;}finally{templateLoading=false;}
}
el('creation-route').addEventListener('change',event=>localStorage.setItem('ppt-route:'+prefix,event.target.value));

function filterTemplateLibrary(){
  const query=el('template-search').value.trim().toLowerCase(),kind=document.querySelector('[data-template-filter][aria-pressed="true"]').dataset.templateFilter;let count=0;
  for(const row of el('template-library').children){const matches=kind==='all'||(kind==='reference'?row.dataset.productionReady==='false':row.dataset.productionReady==='true');row.hidden=!matches||!!(query&&!row.dataset.search.includes(query));if(!row.hidden)count++;}
  el('template-filter-status').textContent=count?'显示 '+count+' 套模板':'没有匹配的模板，可更换关键词。';
}
el('template-search').addEventListener('input',filterTemplateLibrary);
for(const button of document.querySelectorAll('[data-template-filter]'))button.addEventListener('click',()=>{for(const other of document.querySelectorAll('[data-template-filter]'))other.setAttribute('aria-pressed',String(other===button));filterTemplateLibrary();});

el('template-auto').addEventListener('click',()=>chooseTemplate('auto'));
el('template-refresh').addEventListener('click',()=>{if(templateLoading)return;templateCatalogRequest=null;el('template-library').replaceChildren();loadTemplateLibrary();});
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
