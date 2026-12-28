"use strict";
let qgOffset = 0, qgTimer, qgRequest = 0;
const qgLoading = new Set();

function qgNotice(text) {
  el('qg-notice').hidden = !text;
  el('qg-notice').textContent = text;
}

el('qg-preview-close').addEventListener('click',()=>el('qg-preview-dialog').close());
function qgOpen(src, title) {
  el('qg-preview-title').textContent=title;
  const image=el('qg-preview-image');
  image.src=src;
  image.alt=title;
  el('qg-preview-dialog').showModal();
}

function qgNative(item) {
  const data=item.native, panel=node('details',undefined,'qg-native');
  panel.append(node('summary','原生页与对象 · '+data.inspected.length+' / '+data.pages+' 页'));
  panel.append(node('p',data.title+(data.registered?' · 与本机制作包哈希一致':' · 人工指定副本，已核对名称与大小')));
  for(const page of data.inspected){
    panel.append(node('p',`原第 ${page.page} 页 · ${page.role} · ${page.objects} 个对象 · ${page.slots} 个声明槽位`));
    if(page.slots){
      panel.append(node('small','仅限原套系，未验证跨套复用','muted'));
      const names={'title':'标题','short-label':'短标签','sample-logo':'示例标识','sample-english':'示例英文','sample-source':'示例来源','sample-author-date':'作者与日期','picture':'图片'};
      for(const slot of page.declared||[]){
        const size=slot.box ? ` · ${slot.box[2]} × ${slot.box[3]} 磅` : '';
        panel.append(node('p',`${names[slot.role]||slot.role} · 对象 ${slot.path}${size}`));
      }
    }
  }
  for(const asset of data.assets){
    const text=asset.kind==='powerpoint'?`PowerPoint 第 ${asset.page} 页`:'文件内置图 · 可能过时';
    const button=node('button',undefined,'qg-native-image');
    button.type='button';
    const image=node('img');
    image.src=prefix+'/api/quark-gallery/native/'+asset.hash+'.png';
    image.alt=text;
    image.loading='lazy';
    button.append(image,node('span',`${text} · ${asset.width} × ${asset.height}`));
    button.onclick=()=>qgOpen(image.src,text+' · '+data.title);
    panel.append(button);
  }
  return panel;
}

const qgDecisions={open:'待复核',approved:'人工已确认',rejected:'已排除',deferred:'已暂缓',stale:'来源变化，需重新核对'};
let qgComparison=null;
function qgAsset(hash){return prefix+'/api/quark-gallery/review/'+hash+'.jpg';}
function qgCompare(item){
  const selector=el('qg-candidates');
  qgComparison={item,busy:false};
  selector.replaceChildren();
  for(const [n,c] of item.choices.entries())selector.add(new Option(`候选 ${n+1} · ${qgDecisions[c.decision]}`,String(n)));
  selector.hidden=item.choices.length<2;
  selector.selectedIndex=Math.max(0,item.choices.findIndex(c=>c.decision==='approved'));
  selector.onchange=()=>qgShowComparison();
  el('qg-compare-title').textContent='复核配图 · '+item.title;
  qgShowComparison();
  el('qg-compare').showModal();
}
function qgEvidence(item,c,kind){
  const deck=kind==='deck',path=deck?item.original:c.path,size=deck?item.deckBytes:c.size;
  const native=deck && c.nativeCover;
  const name=deck?(native && native[0]==='powerpoint'?'PowerPoint 第 1 页':'PPTX 内置图'):'候选配图';
  const box=node('section'),media=node('div',undefined,'qg-proof');
  const expected=path.split('/').pop();
  box.append(node('h3',name),node('p',expected),media);
  if(native || c[kind]){
    const open=node('button',undefined,'qg-open'),image=node('img');
    open.type='button';image.alt='放大查看'+name;
    image.src=native?prefix+'/api/quark-gallery/native/'+native[1]+'.png':qgAsset(c[kind]);
    image.onerror=()=>{el('qg-compare-message').textContent='对照图读取失败，请检查本机缓存。';};
    open.append(image);open.onclick=()=>qgOpen(image.src,name+' · '+expected);media.append(open);
  }else{
    media.append(node('strong',deck?'选择原件提取封面':'选择对应的图片'),node('small',deck?'只提取内置图，不保存整份 PPTX':'仅保存本地复核用图','muted'));
  }
  const tools=node('div',undefined,'qg-proof-tools');
  if(!native && c.decision!=='approved'){
    const chooser=node('input');chooser.type='file';chooser.hidden=true;chooser.accept=deck?'.pptx':'.jpg,.jpeg,.png,.webp';
    const button=node('button',c[kind]?'更换'+(deck?'原件':'图片'):(deck?'选择 PPTX':'选择候选图'),'secondary');
    button.type='button';button.onclick=()=>chooser.click();
    chooser.onchange=()=>{if(chooser.files.length)qgSaveReview(kind,chooser.files[0]);};
    tools.append(button,chooser);
  }
  tools.append(node('small',size?size.toLocaleString()+' 字节':'大小未知','muted'));
  box.append(tools,node('p',path,'qg-proof-path'));
  return box;
}
function qgShowComparison(message=''){
  const {item}=qgComparison,c=item.choices[el('qg-candidates').selectedIndex];
  const state=qgDecisions[c.decision];
  el('qg-compare-state').textContent=state+' · '+(item.review.suggestions.length?'套系内同名线索':'原目录候选');
  el('qg-compare-images').replaceChildren(qgEvidence(item,c,'deck'),qgEvidence(item,c,'picture'));
  const canConfirm=Boolean(c.picture&&(c.deck||c.nativeCover)&&!c.conflict);
  for(const button of document.querySelectorAll('[data-review]')){
    const action=button.dataset.review;
    button.disabled=action==='undo'?['open','stale'].includes(c.decision):action===c.decision||(action==='approved'&&!canConfirm);
    button.onclick=()=>qgSaveReview(action);
  }
  el('qg-compare-message').textContent=message||(c.conflict?'此图已有其他配对，请核对原件。':canConfirm?'对照封面标题、图形与版式，确认两侧来自同一份文稿。':'确认前需要两侧图片。材料不足时可以暂缓。');
}
async function qgSaveReview(action,file){
  const context=qgComparison;
  if(!context||context.busy)return;
  const select=el('qg-candidates'),index=select.selectedIndex,item=context.item,c=item.choices[index];
  const payload={id:item.id,candidate:c.id,version:c.version,event:c.event,deck:c.deck,picture:c.picture,action};
  const headers={'X-Pptflow':'workbench'};
  if(file){headers['X-Filename']=encodeURIComponent(file.name);headers['X-Review']=JSON.stringify(payload);}
  else headers['Content-Type']='application/json';
  context.busy=true;
  for(const control of el('qg-compare').querySelectorAll('button,select'))control.disabled=true;
  el('qg-compare-message').textContent=file?'正在本机读取图片…':'正在保存本地复核记录…';
  let message;
  try{
    const result=await json(prefix+'/api/quark-gallery/'+(file?'material':'review'),{method:'POST',headers,body:file||JSON.stringify(payload)});
    item.choices=result.choices;
    const updated=item.choices[index];
    message=file?'已读取，请核对两侧是否一致。':(action==='undo'?'已撤销，当前状态为':'已保存，当前状态为')+qgDecisions[updated.decision]+'。';
    select.options[index].textContent=`候选 ${index+1} · ${qgDecisions[updated.decision]}`;
    await loadQuarkGallery();
  }catch(error){message=error.message;}
  finally{
    context.busy=false;
    for(const control of el('qg-compare').querySelectorAll('button,select'))control.disabled=false;
    qgShowComparison(message);
  }
}
el('qg-compare-close').onclick=()=>el('qg-compare').close();
el('qg-compare').oncancel=event=>{if(qgComparison?.busy)event.preventDefault();};

function qgReview(review) {
  const panel=node('details',undefined,'qg-review');
  const label=review.suggestions.length?'补图新线索':review.reason;
  panel.append(node('summary','待处理 · '+label));
  const help={
    '需要补图':review.suggestions.length?'同一套系下的文件或目录同名，需对照原件封面。':'先检查原件内置图，缺图时按需导出封面。',
    '配图待核对':'这些图片只作为候选，尚未写入正式配对。',
    '用途待审':'根据配图核对主题和适用场景，暂时保留原名。',
    '配套待核对':'同一目录下发现其他资源，需确认依赖关系后再移动。'
  };
  panel.append(node('p',help[review.reason]));
  for(const name of [...review.candidates,...review.suggestions]) panel.append(node('p','候选图　'+name));
  for(const name of review.attachments)panel.append(node('p','配套线索　'+name));
  return panel;
}

function overviewUrl(sheet){return prefix+'/api/quark-gallery/overview/'+sheet.hash+'.jpg';}
function qgShowOverview(item){
  const dialog=el('qg-overview'),data=item.overview,body=el('qg-overview-body');
  const prev=el('qg-back'),next=el('qg-forward'),zoom=el('qg-detail'),where=el('qg-where');
  let page=0,sequence=0;
  el('qg-overview-title').textContent=(item.native?.title||item.title)+' · PowerPoint 总览';
  const images=data.sheets.map(sheet=>{const image=node('img');image.src=overviewUrl(sheet);image.alt='第 '+sheet.first+' 页起的总览';return image;});
  async function display(n,hd=false){
    page=n;const ticket=++sequence;
    prev.disabled=n<=1;next.disabled=n===data.count;
    const asset=item.native?.assets.find(a=>a.kind==='powerpoint'&&a.page===n);
    zoom.hidden=!asset;zoom.textContent=hd?'返回总览裁片':'高清原页';zoom.onclick=()=>display(n,!hd);
    body.replaceChildren();
    if(n===0){
      where.textContent=`共 ${data.count} 页 · 点击任一页放大`;
      data.sheets.forEach((sheet,k)=>{
        const part=node('div',undefined,'qg-sheet'),image=images[k];
        image.width=sheet.width;image.height=sheet.height;part.append(image);
        sheet.boxes.forEach(([x,y,w,h],i)=>{
          const button=node('button');button.type='button';button.title='第 '+(sheet.first+i)+' 页';
          button.setAttribute('aria-label',button.title);
          Object.assign(button.style,{left:100*x/sheet.width+'%',top:100*y/sheet.height+'%',width:100*w/sheet.width+'%',height:100*h/sheet.height+'%'});
          button.onclick=()=>display(sheet.first+i);part.append(button);
        });body.append(part);
      });
    }else if(hd&&asset){
      const image=node('img');image.alt='高清原页';image.src=prefix+'/api/quark-gallery/native/'+asset.hash+'.png';body.append(image);
      where.textContent=`第 ${n} / ${data.count} 页 · 高清 ${asset.width} × ${asset.height}`;
    }else{
      const k=data.sheets.findIndex(s=>s.first<=n&&s.first+s.boxes.length>n),sheet=data.sheets[k];
      const [x,y,w,h]=sheet.boxes[n-sheet.first],image=images[k];
      where.textContent=`第 ${n} / ${data.count} 页 · 总览裁片 ${w} × ${h}`;
      try{await image.decode();if(ticket!==sequence)return;
        const canvas=node('canvas');canvas.width=w;canvas.height=h;canvas.setAttribute('aria-label','总览第 '+n+' 页');
        canvas.getContext('2d').drawImage(image,x,y,w,h,0,0,w,h);body.append(canvas);
      }catch{if(ticket===sequence)where.textContent='总览无法读取，请刷新图库。';}
    }
    body.scrollTop=0;
  }
  prev.onclick=()=>display(page-1);next.onclick=()=>display(page+1);el('qg-grid-view').onclick=()=>display(0);
  dialog.onkeydown=e=>{if(e.key==='ArrowRight'&&page<data.count)display(page+1);if(e.key==='ArrowLeft'&&page>0)display(page-1);};
  dialog.onclose=()=>{sequence++;body.replaceChildren();dialog.onkeydown=null;prev.onclick=next.onclick=zoom.onclick=el('qg-grid-view').onclick=null;};
  display(0);dialog.showModal();
}
el('qg-overview-close').onclick=()=>el('qg-overview').close();

function qgMedia(item, media) {
  media.replaceChildren();
  if(item.overview){
    const button=node('button',undefined,'qg-open qg-overview-open');button.type='button';
    const image=node('img');image.alt='打开 '+item.overview.count+' 页原件总览';image.src=overviewUrl(item.overview.sheets[0]);
    image.loading='lazy';button.append(image);button.onclick=()=>qgShowOverview(item);media.append(button);
  }else if (item.cached || item.confirmed) {
    const open = node('button', undefined, 'qg-open');
    open.type = 'button';
    const image = node('img');
    image.src = item.confirmed ? qgAsset(item.choices.find(c=>c.decision==='approved').picture) : prefix + '/api/template-index/' + item.id + '/preview';
    image.alt = '放大查看 ' + item.title;
    image.loading = 'lazy';
    open.append(image);
    open.onclick = () => qgOpen(image.src, (item.confirmed?'人工确认 · ':'网盘配图 · ')+item.title);
    media.append(open);
  } else if (item.picture) {
    const button = node('button', qgLoading.has(item.id) ? '正在获取…' : '获取预览图', 'secondary');
    button.type = 'button';
    button.disabled = qgLoading.has(item.id);
    button.onclick = async () => {
      if (qgLoading.has(item.id)) return;
      qgLoading.add(item.id);
      button.disabled = true;
      button.textContent = '正在获取…';
      qgNotice('');
      try {
        const result = await json(prefix + '/api/quark-gallery/preview', {
          method:'POST', headers:{'Content-Type':'application/json','X-Pptflow':'workbench'},
          body:JSON.stringify({id:item.id})
        });
        qgNotice(result.notice || '');
        qgLoading.delete(item.id);
        await loadQuarkGallery();
        if (el('qg-mode').value==='cloud') {
          qgNotice([`已缓存 ${item.title}，可在“已缓存”中查看。`,result.notice].filter(Boolean).join('\n'));
        }
      } catch (error) {
        qgNotice(error.message);
        qgLoading.delete(item.id);
        if (!media.isConnected) await loadQuarkGallery();
        button.textContent = '获取预览图';
        button.disabled = false;
      } finally { qgLoading.delete(item.id); }
    };
    media.append(button, node('small', item.imageBytes ? (item.imageBytes/1048576).toFixed(2)+' MB' : '仅下载图片', 'muted'));
  } else {
    media.append(node('span', item.status==='待核对' ? '候选图片尚未确认' : '当前没有关联图片', 'muted'));
  }
}

function qgPalette(profile) {
  const row=node('div',undefined,'qg-palette');
  const selected=el('qg-color').value;
  for(const color of profile.palette) {
    const swatch=node('button',undefined,'qg-swatch');
    swatch.type='button';
    swatch.style.backgroundColor=color.hex;
    swatch.title=`${color.name} · ${color.hex} · ${color.percent}%`;
    swatch.setAttribute('aria-label','筛选'+swatch.title);
    swatch.setAttribute('aria-pressed', String(color.name===selected));
    swatch.onclick=()=>{el('qg-color').value=color.name===selected?'':color.name;qgFirstPage();};
    row.append(swatch);
  }
  row.append(node('small',profile.tone,'muted'));
  return row;
}

async function qgChooseSource(code,templateId,report) {
  if(!templateId) {
    report('正在按需读取并适配此模板…');
    const result=await json(prefix+'/api/quark-gallery/adapt',{method:'POST',
      headers:{'Content-Type':'application/json','X-Pptflow':'workbench'},
      body:JSON.stringify({code,sessionInput:'平台按需读取用户选中的夸克模板并建立临时原版模板包'})});
    templateId=result.templateId;
    if(result.notice)report(result.notice);
  }
  templateCatalogRequest=null;
  await getTemplateCatalog();
  if(!chooseTemplate(templateId))throw new Error('此模板暂时不可用于制作。');
  activateView('outline');
}

function qgCard(item) {
  const card = node('article', undefined, 'qg-card'), media = node('div', undefined, 'qg-media');
  const shortName = item.title.replace(/_Q[0-9A-F]{10}\.pptx?$/i,'').split('_');
  const title = shortName.slice(1).join(' · ') || shortName[0];
  const code = item.id ? 'Q'+item.id.slice(0,10).toUpperCase() : item.title.match(/Q[0-9A-F]{10}(?=\.pptx?$)/i)?.[0] || '';
  const meta = node('div',undefined,'qg-meta');
  meta.append(node('span',item.topic),node('span',item.published?`网盘已替换${item.overview?' · '+item.overview.count+' 页':''}`:item.overview?`原件重导 · ${item.overview.count} 页`:item.confirmed?'人工已确认':item.cached ? '已缓存' : item.picture ? '网盘配图' : item.status,'qg-badge'));
  card.append(media,meta,node('h3',title));
  qgMedia(item,media);
  if (item.profile) {
    card.append(qgPalette(item.profile));
  }
  const chips = node('div',undefined,'qg-tags');
  const tags = new Set([item.style,...item.tags]);
  tags.delete('风格待审');
  for (const tag of [...tags].slice(0,4)) {
    const button = node('button',tag,'quiet-button');
    button.type='button';
    button.onclick=()=>{el('qg-search').value=tag;qgFirstPage();};
    chips.append(button);
  }
  if(chips.childElementCount) card.append(chips);
  if(item.overview){
    const button=node('button','查看总览与单页','secondary');button.type='button';button.onclick=()=>qgShowOverview(item);card.append(button);
    if(item.published && code && item.resourceKind && item.resourceKind!=='reference') {
      const material=item.resourceKind==='collection';
      const link=node('a',material?'在素材库查看组件 →':'查看原页与去重依据 →','text-link');
      link.href='#settings/resources/'+(material?'assets':'templates')+'/'+code;
      card.append(link);
    }
  }
  if(item.native)card.append(qgNative(item));
  if(item.choices?.length){
    const chosen=item.choices.find(c=>c.decision==='approved')||item.choices[0];
    const action=node('button',chosen.decision==='open'?'复核配图':qgDecisions[chosen.decision]+' · 查看','secondary qg-review-open');
    action.type='button';action.onclick=()=>qgCompare(item);card.append(action);
  }else if(item.review)card.append(qgReview(item.review));
  if (item.visualLabels) {
    const labels=item.visualLabels, visual=node('details');
    visual.append(node('summary',(item.overview&&!item.published?'原配图标注':'视觉标注')+' · 信息密度'+labels.density),node('p',labels.description));
    for(const [name,values] of [['适用场景',labels.scenes],['视觉风格',labels.styles],['配色',labels.colors],['可见版式',labels.layouts],['判断限制',labels.limitations]]){
      if(values?.length)visual.append(node('p',name+'　'+values.join('、')));
    }
    card.append(visual);
  }
  const info = node('details');
  info.append(node('summary',(item.current?'已归档':'原位置')+' · '+code));
  info.append(node('p','文稿　'+(item.current||item.original)));
  if(item.picture) info.append(node('p',(item.published?'网盘总览　':item.overview?'原配图　':'配图　')+item.picture));
  if(item.current) info.append(node('p','原名　'+item.original));
  if (item.profile) {
    const profile=item.profile;
    info.append(node('p',`${item.overview?'原件总览（首段）':item.confirmed?'复核配图':'网盘配图'}　${profile.width} × ${profile.height} 像素 · 仅供初筛`));
    if(profile.light!==null)info.append(node('p',`亮部 ${profile.light}% · 暗部 ${profile.dark}%`));
    const colors=node('div',undefined,'qg-colors');
    for(const color of profile.palette){
      const entry=node('div');
      entry.append(node('span',color.name),node('code',color.hex),node('span',color.percent+'%'));
      colors.append(entry);
    }
    info.append(colors,node('small','色值是该色系的代表色。占比不足 2.5% 的色系未列出。','muted'));
  }
  info.append(node('small',item.tagged?'含已有视觉标签':item.published?'原件重导，沿用模板分类':'依据文件名与目录分类','muted'));
  card.append(info);
  if(item.related.length) {
    const more=node('div','相同预览图 · 原件待核对 ','qg-related');
    for(const code of item.related){
      const button=node('button',code,'quiet-button');
      button.type='button';
      button.onclick=()=>{for(const id of ['qg-topic','qg-style','qg-mode','qg-color','qg-tone'])el(id).value='';el('qg-search').value=code;qgFirstPage();};
      more.append(button);
    }
    card.append(more);
  }
  if(item.packId || (code && item.canAdapt)) {
    const use = node('button','使用此模板','secondary');
    use.type='button';
    use.onclick=async()=>{
      use.disabled=true;
      try {
        await qgChooseSource(code,item.packId,qgNotice);
      } catch(error) {qgNotice(error.message);}
      finally {use.disabled=false;}
    };
    card.append(use);
  }
  return card;
}

async function loadQuarkGallery() {
  const seq = ++qgRequest;
  const query = new URLSearchParams({q:el('qg-search').value,topic:el('qg-topic').value,
    style:el('qg-style').value,color:el('qg-color').value,tone:el('qg-tone').value,mode:el('qg-mode').value,offset:qgOffset});
  try {
    const value = await json(prefix+'/api/quark-gallery?'+query);
    if (seq!==qgRequest) return;
    if (!value.total) qgOffset=0;
    if (value.total && qgOffset>=value.total) { qgOffset=Math.floor((value.total-1)/value.limit)*value.limit; return loadQuarkGallery(); }
    for(const [id,options] of [['qg-topic',value.topics],['qg-style',value.styles]]) {
      const select=el(id);
      if (select.options.length===1) for(const opt of options) select.add(new Option(opt,opt));
    }
    const color=el('qg-color'), previous=color.value;
    color.options.length=1;
    for(const name of value.colors)color.add(new Option(name,name));
    if(previous && !value.colors.includes(previous))color.add(new Option(previous,previous));
    color.value=previous;
    el('qg-visual-count').textContent=`已分析 ${value.stats.profiles||0} 张独立配图 · ${value.stats.overviews||0} 份原件总览 · ${value.stats.published||0} 份已同步网盘`;
    el('qg-count').replaceChildren(value.stats.total.toLocaleString()+' 条原件记录 · '+value.stats.paired.toLocaleString()+' 组配图 · ',node('span',String(value.stats.cached)), ' 份已缓存 · '+(value.stats.confirmed||0)+' 组人工确认');
    el('qg-status').textContent=value.total ? `共 ${value.total.toLocaleString()} 份 · 第 ${1+qgOffset/value.limit} / ${Math.ceil(value.total/value.limit)} 页` : '未找到匹配的模板';
    el('qg-page').max=String(Math.max(1,Math.ceil(value.total/value.limit)));
    el('qg-page').value=String(1+qgOffset/value.limit);
    el('qg-page').disabled=el('qg-go').disabled=value.total<=value.limit;
    el('qg-prev').disabled=!qgOffset;
    el('qg-next').disabled=qgOffset+value.limit>=value.total;
    const grid=el('qg-grid');
    grid.replaceChildren(...value.items.map(qgCard));
    if(!value.items.length)grid.append(node('p',value.stats.total?(color.value||el('qg-tone').value?'当前配色筛选仅包含已缓存预览。请调整筛选或先获取配图。':'试试更短的关键词，或重置筛选。'):'本机没有夸克模板清单，请先导入目录快照。','muted'));
  } catch(error) { if(seq===qgRequest) qgNotice(error.message); }
}
function qgFirstPage(){clearTimeout(qgTimer);qgNotice('');qgOffset=0;loadQuarkGallery();}
for(const id of ['qg-topic','qg-style','qg-mode','qg-color','qg-tone'])el(id).onchange=qgFirstPage;
el('qg-search').oninput=()=>{clearTimeout(qgTimer);qgTimer=setTimeout(qgFirstPage,220);};
el('qg-reset').onclick=()=>{for(const id of ['qg-search','qg-topic','qg-style','qg-mode','qg-color','qg-tone'])el(id).value='';qgFirstPage();};
el('qg-prev').onclick=()=>{qgOffset=Math.max(0,qgOffset-24);loadQuarkGallery();};
el('qg-next').onclick=()=>{qgOffset+=24;loadQuarkGallery();};
function qgJump(){
  const field=el('qg-page');
  const page=Math.min(Number(field.max),Math.max(1,Math.floor(Number(field.value)||1)));
  qgOffset=(page-1)*24;
  loadQuarkGallery();
}
el('qg-go').onclick=qgJump;
el('qg-page').onkeydown=event=>{if(event.key==='Enter'){event.preventDefault();qgJump();}};
