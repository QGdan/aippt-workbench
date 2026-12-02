"use strict";
let templateCatalog=[],templatePreview=null,templatePage=0,templateOverview=false,templateLoading=false;
const templateNames={auto:'由 AI 选择',presentation_core:'通用演示',editorial_bleed:'图文叙事'};

function drawTemplatePreference(){
  const id=currentTemplate(),name=templateNames[id]||templateNames.auto;
  el('template-preference').textContent='下次制作：'+name;
  el('outline-template-name').textContent=name;
  for(const button of document.querySelectorAll('[data-template-id]')){
    const selected=button.dataset.templateId===id;
    button.textContent=selected?'已选择':'使用这套版式';button.setAttribute('aria-pressed',String(selected));
    button.closest('.template-entry')?.classList.toggle('is-selected',selected);
  }
  if(templatePreview)el('template-preview-use').textContent=id===templatePreview.id?'已选择这套版式':'使用这套版式';
}

function chooseTemplate(id){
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
    const value=await json(prefix+'/api/template-library');templateCatalog=value.templates;
    el('template-library-count').textContent=templateCatalog.length+' 套版式系统 · '+templateCatalog.reduce((n,t)=>n+t.pages,0)+' 种布局';
    for(const template of templateCatalog){
      const row=node('article',undefined,'template-entry'),heading=node('div',undefined,'template-heading'),title=node('div');
      title.append(node('span','结构版式 · 16:9','template-kind'),node('h3',template.title),node('p',template.pages+' 种布局 · 原生可编辑'));
      heading.append(title);const preview=node('button',undefined,'template-cover');preview.type='button';
      preview.setAttribute('aria-label','预览'+template.title+'的封面和全部版式');
      const image=node('img');image.src=prefix+template.cover;image.alt=template.title+'的 PowerPoint 实际封面';image.loading='lazy';
      preview.append(image,node('span','查看封面与内页','template-cover-action'));preview.addEventListener('click',()=>openTemplatePreview(template));
      const actions=node('div',undefined,'template-actions'),choose=node('button','使用这套版式','secondary');choose.type='button';choose.dataset.templateId=template.id;
      choose.addEventListener('click',()=>chooseTemplate(template.id));
      const download=node('a','下载 PPTX','text-link');download.href=prefix+template.download;
      actions.append(choose,download);row.append(heading,preview,actions);target.append(row);
    }
    drawTemplatePreference();el('template-status').textContent='当前收录的是结构版式，成套主题设计仍需补充。预览与下载来自同一份 PowerPoint；选择用于下次制作，当前文稿保持不变。';
  }catch(error){el('template-status').textContent=error.message;}finally{templateLoading=false;}
}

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
