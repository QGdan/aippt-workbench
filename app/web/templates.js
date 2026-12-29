"use strict";
let templateCatalog=[],templatePreview=null,templatePage=0,templateOverview=false,templateLoading=false;
const templateNames={auto:'自动 · 设计优先'};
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
    routeSelect.replaceChildren(...state.creationRoutes.map(route=>{const title=route.id==='auto'?'设计优先':route.id==='svg-native'?'自由构图（SVG）':route.title;const option=node('option',title+(route.available?'':' · 尚未接入'));option.value=route.id;option.disabled=!route.available;return option;}));
    routeSelect.value=state.creationRoutes.some(r=>r.id===chosen&&r.available)?chosen:'auto';
    if(routeSelect.value==='auto')localStorage.removeItem('ppt-route:'+prefix);
  }
  const hybrid=routeSelect.value==='hybrid',id=hybrid?'blue-gold-sail':currentTemplate(),free=routeSelect.value==='svg-native';
  const name=hybrid?'蓝金原生背景 + SVG 前景':free?'自由构图（SVG）':templateNames[id]||templateNames.auto;
  el('template-preference').textContent='下次制作：'+name;
  el('outline-template-name').textContent=name;
  const donor=el('donor-option');
  donor.hidden=free||!id.startsWith('quark-');
  if(donor.hidden||donor.dataset.family!==id)el('allow-donors').checked=false;
  donor.dataset.family=id;
  el('creation-route-note').textContent=hybrid?'固定蓝金第 9 页原生背景，前景自由排版。':free?'整稿使用自由构图，不套用原版。':id==='auto'?
    '按内容选择自由构图或适配原版。要锁定原版，请手选模板。':'保留所选原版的配色与版式，可在同套内换版或单页自由构图。';
  if(typeof refreshOutlineLayouts==='function')refreshOutlineLayouts();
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
  else {
    localStorage.setItem('ppt-template:'+prefix,id);
    if(id.startsWith('quark-') || ['hybrid','svg-native'].includes(el('creation-route').value)){localStorage.setItem('ppt-route:'+prefix,'template-fill');el('creation-route').value='template-fill';}
  }
  drawTemplatePreference();
  return true;
}

function templatePageTotals(template){
  const preview=template.pages+' 页预览';
  if(template.adaptedPages==null)return preview;
  return template.adaptedPages+' 页可适配 · '+preview+' · '+template.contentBoxPages+' 页已声明新增区';
}

function templatePageStatus(page,compact=false){
  if(page.adapted==null)return page.title;
  if(!page.adapted)return '仅预览';
  if(page.canReplacePicture)return '已适配 · 可换图';
  if(compact)return page.hasContentBox?'已适配 · 有新增区':'已适配';
  return page.hasContentBox?'已适配 · 已声明新增区':'已适配 · 未声明新增区';
}

function templatePageLabel(page){
  if(page.adapted==null)return page.title;
  const number='包内第 '+page.sourceSlide+' 页';
  const location=page.sourceOriginalSlide?number+'（原版第 '+page.sourceOriginalSlide+' 页）':number;
  return location+' · '+page.title+' · '+templatePageStatus(page);
}

function drawTemplatePage(){
  const slides=templatePreview.slides||[],page=slides[templatePage],image=el('template-preview-image');
  image.src=prefix+(templateOverview?templatePreview.overview:page.image);
  image.alt=templatePreview.title+' · '+(templateOverview?'整套版式总览':page.title);
  el('template-preview-count').textContent=templateOverview?'整套总览 · '+templatePageTotals(templatePreview):
    (templatePage+1)+' / '+slides.length+' · '+templatePageLabel(page);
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
    const status=templatePageStatus(slide,true);
    const button=node('button',String(index+1).padStart(2,'0')+' '+status);button.type='button';button.dataset.page=index;
    button.title=slide.title;button.setAttribute('aria-label',templatePageLabel(slide));
    button.addEventListener('click',()=>{templatePage=index;templateOverview=false;drawTemplatePage();});return button;
  }));
  drawTemplatePage();drawTemplatePreference();el('template-preview-dialog').showModal();
}

async function loadTemplateLibrary(){
  drawTemplatePreference();const target=el('template-library');if(target.childElementCount||templateLoading)return;
  templateLoading=true;try{
    await getTemplateCatalog();
    el('template-library-count').textContent=templateCatalog.filter(templateCanUse).length+' 个原生制作包可选。按整套内容找版本、替换页和素材，请打开 PPT 资源库。';
    for(const template of templateCatalog){
      const row=node('article',undefined,'template-entry'),heading=node('div',undefined,'template-heading'),title=node('div');
      const source=templateCanUse(template)?templateSourceNames['native-adapted']:templateSourceNames[template.sourceKind];
      row.dataset.kind=template.kind;row.dataset.sourceKind=template.sourceKind;row.dataset.productionReady=String(templateCanUse(template));row.dataset.search=[template.title,template.description,source,...(template.categories||[])].join(' ').toLowerCase();
      title.append(node('span',source+' · '+(template.categories||[]).join(' / ')+' · 16:9','template-kind'),node('h3',template.title),node('p',templatePageTotals(template)));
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
    drawTemplatePreference();filterTemplateLibrary();el('template-status').textContent='默认设计优先。手选模板后在同套内推荐版式，未适配的外部参考仅供浏览。';
  }catch(error){el('template-status').textContent=error.message;}finally{templateLoading=false;}
}
el('creation-route').addEventListener('change',event=>{
  localStorage.setItem('ppt-route:'+prefix,event.target.value);
  drawTemplatePreference();
});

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


