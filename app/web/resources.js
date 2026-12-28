"use strict";
(() => {
  const $ = name => el('rl-' + name);
  const fmt = n => n.toLocaleString('zh-CN');
  const api = prefix + '/api/resource-library';
  $('csv').href=api+'/duplicates.csv';
  const views = {templates:'模板库',pages:'页替换库',assets:'素材库'};
  const types = {templates:{all:'全部模板',variants:'已合并重复稿',related:'同封面不同内页',ready:'已有制作包',
    adaptable:'可按需适配',unsealed:'待补检索字段'},
    pages:{all:'全部换页候选',original:'原页档案（含非候选）',ready:'同套可替换',component:'指定跨套组件',native:'有原生对象记录',
      visual:'仅有页图',hints:'有素材标记',unsealed:'待补检索字段'},
    assets:{all:'全部素材来源',collections:'专用素材 PPT',collection:'专用 PPT 的组件页',replacement:'模板页标记的元素'}};
  const fields = {topic:'目录用途',scene:'适用场景',audience:'建议受众',style:'视觉风格',color:'实测色系',
    tone:'画面明暗',canvas:'画幅',role:'页面职责',relation:'内容关系',visualFootprint:'版式',
    objects:'可见对象',slots:'内容区域',qualityEvidence:'画面质量',operation:'可执行操作',
    palette:'可见配色',typography:'文字层次',quality:'整体质量',
    nativeObject:'原生对象',minText:'文字槽数量',
    visualGrammar:'视觉特征',backgroundDependency:'背景线索',paletteCompatibility:'颜色线索'};
  const operations = {text:'换字',picture:'换图',contentBox:'局部内容区',clear:'清除样例文字',
    'keep-hide':'保留或隐藏指定图形','chart:line':'原生折线图',table:'原生表格','declared-groups':'指定组件'};
  const actionName = {rewrite:'改写','rewrite-or-clear':'改写或清空',clear:'仅清空',
    picture:'换图',nativeContent:'原生内容'};
  const extra = {canvas:['16:9','4:3','方形','竖版','其他横版'],tone:['偏亮','偏暗','明暗混合']};
  const selectNames={operation:operations,
    nativeObject:{text:'原生文字',picture:'原生图片',chart:'原生图表',table:'原生表格',group:'原生组合'},
    minText:{1:'至少 1 个文字槽',3:'至少 3 个文字槽',5:'至少 5 个文字槽',8:'至少 8 个文字槽',10:'至少 10 个文字槽'}};
  const choices = {templates:['scene','style','color','role','audience','canvas','topic','tone','quality'],
    pages:['role','relation','visualFootprint','operation','nativeObject','minText','objects','slots',
      'qualityEvidence','backgroundDependency','paletteCompatibility','style','color','canvas'],
    assets:['objects','relation','visualFootprint','role','slots','backgroundDependency','paletteCompatibility','qualityEvidence','color','style','canvas','nativeObject']};
  const size = 24;
  let view = 'templates', meta, offset = 0, request = 0, ticket = 0, timer, current, pageCount, loading;
  let scope = '', detailRoute = '';
  const term = v => meta.terms[v] || v;
  const imageUrl = (rid,page=1,large=false) => api+'/page/'+rid+'/'+page+'.jpg'+(large?'?size=original':'');
  function button(title,action,cls='secondary'){
    const b = node('button',title,cls);
    b.type='button'; b.onclick=action;
    return b;
  }
  function picture(url,alt,lazy=true){
    const img=node('img');
    img.alt=alt;img.decoding='async';img.loading=lazy?'lazy':'eager';img.src=url;
    img.onerror=()=>img.replaceWith(node('span','预览读取失败，请检查来源。','rl-missing'));
    return img;
  }
  function notice(text=''){
    $('notice').hidden=!text;
    $('notice').textContent=text;
  }
  function status(item) {
    if (view==='assets') return item.kind==='collection'?'专用素材 PPT':'模板替换页';
    if (item.excluded) return item.assetOnly?'仅作素材':'非换页候选';
    if (view==='templates') return item.pack?'已有制作包':item.adaptable?'可按需适配':'视觉参考';
    return item.component?'指定跨套组件':item.ready?'同套可替换':item.native?'有原生记录':'视觉参考';
  }
  function describe() {
    const c=meta.counts;
    const counts={templates:c.templates,pages:c.replacementPages,assets:c.assetViews};
    for (const b of $('tabs').querySelectorAll('button')) {
      const k=b.dataset.library;
      b.setAttribute('aria-pressed',k===view);
      b.replaceChildren(views[k],node('span',fmt(counts[k])));
    }
    const overview=$('overview');
    const numbers={
      templates:fmt(c.versions)+' 份已发布文稿中，移除 '+fmt(c.duplicates)+' 份重复稿和 '+fmt(c.omitted)+' 份说明、推广稿。保留 '+fmt(c.templates)+' 套模板，另有 '+fmt(c.collections)+' 份专用素材 PPT。',
      pages:fmt(c.templatePages)+' 个模板原页中排除 '+fmt(c.excluded)+' 个非候选页。'+c.readyPages+' 页已有同套替换声明，'+(c.modules.independent||0)+' 个组件可用于指定目标。',
      assets:fmt(c.assetCollections)+' 份专用素材 PPT · '+fmt(c.assetKinds.replacement||0)+' 张模板原页 · 已筛除 '+fmt(c.assetFiltered)+' 张低质量或缺少元素依据的页面。'
    };
    const more=node('details');
    more.append(node('summary',view==='assets'?'来源与用法':'统计范围'));
    const s=c.states;
    const notes = view==='assets' ? [
      '专用素材 PPT 提供 '+fmt(c.assetKinds.collection||0)+' 个组件页。两类合计 '+fmt(c.assets)+' 个原页引用，相同的完整页图默认合并展示。',
      '预览显示完整原页。AI 按需查找元素标记，定位后可从夸克原件核对对象。共 '+fmt(c.elements)+' 条元素标记，按每页每种类型计一次。',
      '已隐藏标有模糊、遮挡、裁切、拉伸、水印或文字难辨等问题的素材页。仍可在原稿中回查。'
    ] : [
      '夸克原目录共 '+fmt(c.sources)+' 条。'+fmt(s.alias||0)+' 个旧编号指向同文件主编号，另有 '+fmt(c.sources-c.versions-(s.alias||0))+' 份未发布文稿。',
      '重复稿中有 '+fmt(meta.exactRemoved)+' 份按原序逐页画面完全相同，另有 '+fmt(meta.exportRemoved)+' 份在页数相同、原序逐页对照后整套相似度达到 99%。每组优先保留标记更完整的一份。',
      fmt(meta.sameLengthCover)+' 组文稿的封面和页数相同，但内页有差异，均已保留。',
      '保留 '+fmt(c.retained)+' 份文稿，包括 '+fmt(c.templates)+' 套模板和 '+fmt(c.collections)+' 份专用素材 PPT。已有 '+fmt(c.sealed)+' 份文稿、'+fmt(c.sealedPages)+' 页的检索标记。'
    ];
    more.append(...notes.map(s=>node('p',s)));
    overview.replaceChildren(node('span',numbers[view]),more);
    $('sync').hidden=!meta.canSync;
  }
  function configure(params={}){
    scope=params.code||'';
    const mode=$('mode');
    mode.replaceChildren(...Object.entries(types[view]).map(([v,t])=>new Option(t,v)));
    mode.value=params.mode||'all';
    $('query').value=params.q||'';
    $('query').placeholder=view==='templates'?'搜索场景、风格、原名或 Q 编号':view==='pages'?'搜索流程、对比、时间轴或 Q 编号':'搜索灯泡图标、甘特图、地图或 Q 编号';
    $('collapse').checked=!scope;
    const filters=$('fields');
    filters.replaceChildren();
    if(scope){
      filters.append(button('仅看 '+scope+' ×',()=>switchTo(view),'rl-scope'));
    }
    const advanced=node('details',undefined,'rl-advanced');
    const rest=node('div',undefined,'rl-more');
    advanced.append(node('summary','更多筛选'),rest);
    choices[view].forEach((field,i)=>{
      const sel=node('select');
      sel.dataset.field=field;
      sel.setAttribute('aria-label',fields[field]);
      const options=selectNames[field]?Object.keys(selectNames[field]):extra[field]||meta.choices[field]||[];
      sel.add(new Option('全部'+fields[field],''));
      for(const v of options){
        if(view==='assets'&&field==='objects'&&['visible-text','other'].includes(v))continue;
        sel.add(new Option(selectNames[field]?.[v]||term(v),v));
      }
      if(field==='role'&&view==='pages')sel.add(new Option('职责待核','unresolved'));
      sel.onchange=()=>{sel.classList.toggle('rl-set',!!sel.value);load(0);};
      (i<4?filters:rest).append(sel);
    });
    if(rest.childElementCount)filters.append(advanced);
    $('grid').dataset.view=view;
    describe();
  }
  function switchTo(next,params={}){
    view=next;
    history.replaceState(null,'','#settings/resources/'+next);
    clearTimeout(timer);
    notice();
    if($('detail').open)$('detail').close();
    configure(params);load(0);
  }
  function elementTags(item){
    const tags=node('span',undefined,'rl-tags');
    for(const key of item.elements)tags.append(node('span',term(key)));
    return tags;
  }
  function materialCard(item){
    const set=$('mode').value==='collections';
    const entry=button('',()=>openDetail({code:item.code,page:item.page}),'rl-card rl-material');
    const media=node('span',undefined,'rl-image');
    media.append(picture(imageUrl(item.rid,item.page),item.reference+' 完整原页'));
    const source=node('span',undefined,'rl-card-row rl-meta');
    source.append(node('span',item.reference),node('span',set?item.pages+' 页':status(item)));
    const evidence=set?item.title:item.elementNote;
    entry.append(media,node('span',evidence||item.filename,'rl-material-note'),source);
    entry.title=[item.filename,item.reference,evidence,...item.elements.map(term)].filter(Boolean).join(' · ');
    return entry;
  }
  function card(item) {
    if(view==='assets')return materialCard(item);
    const isPage=view==='pages';
    const tile=button('',()=>openDetail({code:item.code,page:item.page||1}),'rl-card');
    const media=node('span',undefined,'rl-image');
    const header=node('span',undefined,'rl-card-row');
    const label=status(item);
    const pageName=item.declared?.find(d=>d.module==='declared-slots')?.role||term(item.role);
    const title=isPage?pageName:item.title;
    header.append(node('strong',title));
    const pic=picture(imageUrl(item.rid,item.page||1),title);
    media.append(pic);
    if(isPage)media.append(node('span','P'+item.page,'rl-chip'));
    if(view==='templates'&&item.versions>1)media.append(node('span','已去重 · '+item.versions+' 份','rl-chip'));
    const sub=node('span',undefined,'rl-card-row rl-meta');
    const flag=node('span',label,item.ready||item.pack&&!isPage?'rl-ready':'');
    sub.append(node('span',item.code+(isPage?'':' · '+item.pages+' 页')),flag);
    if(view==='templates'){
      const palette=node('span',undefined,'rl-colors');
      for(const color of item.palette.slice(0,4)){
        const swatch=node('i');swatch.style.background=color.hex;swatch.title=color.name+' '+color.hex;
        palette.append(swatch);
      }
      header.append(palette);
    }
    tile.title=[item.filename,item.code,item.summary].filter(Boolean).join(' · ');
    tile.append(media,header);
    tile.append(sub);
    return tile;
  }
  async function load(start=0,move=false){
    const turn=++request;
    $('toggle').hidden=Boolean(scope)||view==='templates'||$('mode').value==='collections';
    const params=new URLSearchParams({view,offset:start,limit:size,mode:$('mode').value,
      q:$('query').value.trim(),collapse:$('collapse').checked?'1':'0'});
    if(scope) params.set('code',scope);
    for(const sel of $('fields').querySelectorAll('select'))if(sel.value)params.set(sel.dataset.field,sel.value);
    $('found').textContent='正在检索…';
    try{
      const result=await json(api+'?'+params);
      if(turn!==request)return;
      offset=start;
      const total=result.total;
      pageCount=Math.max(1,Math.ceil(total/size));
      const n=1+Math.floor(offset/size);
      $('found').textContent=fmt(total)+' 个结果'+(total?'　'+fmt(start+1)+'–'+fmt(start+result.items.length):'');
      $('grid').replaceChildren(...result.items.map(card));
      if(!total)$('grid').append(node('p','没有匹配的资源，请调整关键词或重置筛选。','rl-empty'));
      $('page').max=String(pageCount);$('page').value=String(n);
      $('pages').textContent='/ '+fmt(pageCount);
      $('prev').disabled=n<=1;$('next').disabled=n>=pageCount;
      $('go').disabled=$('page').disabled=pageCount<=1;
      if(move)$('found').scrollIntoView({block:'start'});
    }catch(e){
      if(turn===request){$('found').textContent=e.message;$('grid').replaceChildren();}
    }
  }

  function disclosure(title,open=false){
    const block=node('details');
    block.open=open;block.append(node('summary',title));
    return block;
  }
  function line(name,value){
    const row=node('div',undefined,'rl-line');
    row.append(node('span',name,'muted'),node('span',value));
    return row;
  }
  function evidence(name,record){
    const list=disclosure(name);
    if(!record){
      list.append(node('p','该版本尚无已封存的检索字段。','muted'));
      return list;
    }
    const status={observed:'可见',inferred:'推断','needs-review':'待核',unobservable:'不可判'};
    for(const [key,value] of Object.entries(record.labels)){
      const entry=line(fields[key]||key,(value.values||[]).map(term).join('、')||'待核');
      const reason=[status[value.status]||value.status,value.reason];
      if(value.pages?.length)reason.push('P'+value.pages.join('、'));
      entry.lastChild.append(node('small',reason.filter(Boolean).join(' · '),'muted'));
      list.append(entry);
    }
    return list;
  }
  function pageLink(code,page,text='P'+page){
    return button(text,()=>openDetail({code,page}),'rl-page-link');
  }
  function adjacentPage(item,direction){
    const page=item.selected.page;
    if(item.assetPages)return item.assetPages[item.assetPages.indexOf(page)+direction];
    const next=page+direction;
    return next>=1&&next<=item.pages?next:undefined;
  }
  function originalView(item,stage){
    const p=item.selected.page;
    const material=view==='assets'||item.kind==='collection';
    const preview=node('div',undefined,'rl-stage');
    preview.append(picture(imageUrl(item.rid,p,true),item.code+' 原版第 '+p+' 页',false));
    const nav=node('div',undefined,'rl-pager');
    const prevPage=adjacentPage(item,-1),nextPage=adjacentPage(item,1);
    const back=pageLink(item.code,prevPage,'上一张'),next=pageLink(item.code,nextPage,'下一张');
    back.disabled=!prevPage;next.disabled=!nextPage;
    const go=node('input');
    go.type='number';go.min='1';go.max=String(item.pages);go.value=String(p);
    go.setAttribute('aria-label','原版页码');
    function jump(){
      const page=Math.min(item.pages,Math.max(1,Math.floor(Number(go.value)||p)));
      if(item.assetPages&&!item.assetPages.includes(page)){
        message.textContent='原第 '+page+' 页未入选素材。请翻到相邻素材页或查看整套总览。';
        go.value=String(p);
        return;
      }
      openDetail({code:item.code,page});
    }
    go.onkeydown=e=>{if(e.key==='Enter')jump();};
    nav.append(back,go,node('span','/ '+item.pages),button('跳转',jump),next);
    const actions=node('div',undefined,'rl-actions');
    const reference=item.code+'#P'+p;
    const copy=button('复制原页引用',async()=>{
      try{await navigator.clipboard.writeText(reference);copy.textContent='已复制 '+reference;}
      catch{copy.replaceWith(line('原页引用',reference));}
    });
    actions.append(button('整套总览',()=>qgShowOverview(item)),copy);
    if(item.kind==='collection'){
      actions.append(button('查看本套组件页',()=>switchTo('assets',{mode:'collection',code:item.code})));
    }else if(item.kind==='template'){
      actions.append(button('仅看本套原页',()=>switchTo('pages',{mode:'original',code:item.code})));
      if(item.selected.marked&&!item.selected.assetIssue&&(!item.selected.excluded||item.selected.assetOnly))actions.append(button('查找本套素材',()=>switchTo('assets',{mode:'replacement',code:item.code})));
    }
    for(const hd of item.selected.previews){
      actions.append(button('高清原页',()=>qgOpen(prefix+'/api/quark-gallery/native/'+hd.digest+'.png',
        hd.code+' · 同源 PowerPoint 导图 · '+hd.width+' × '+hd.height)));
    }
    const message=node('div',undefined,'muted');
    message.setAttribute('role','status');
    if(!material&&item.kind==='template'&&(item.pack||item.adaptable)){
      const use=button(item.pack?'选用这套模板':'读取原件并适配',async()=>{
        use.disabled=true;
        try{
          await qgChooseSource(item.code,item.pack,s=>message.textContent=s);
          $('detail').close();
          if(!item.pack){
            await readInfo();
            describe();await load(offset);
          }
        }catch(e){message.textContent=e.message;}
        finally{use.disabled=false;}
      },'primary');
      use.disabled=busy;actions.append(use);
      if(!item.pack)message.textContent='按需适配会读取选中的原件，成功后可在大纲中选择版式。';
    }
    if(!item.selected.native&&item.adaptable&&item.kind!=='reference'&&
       !item.selected.assetIssue&&(!item.selected.excluded||item.selected.assetOnly)&&material){
      const inspect=button('读取原件核对本页对象',async()=>{
        inspect.disabled=true;
        message.textContent='正在读取这一份夸克 PPTX 并核对本页…';
        const target=ticket;
        try{
          const result=await json(api+'/inspect',{method:'POST',headers:{'Content-Type':'application/json','X-Pptflow':'workbench'},
            body:JSON.stringify({code:item.code,page:p,source:item.source})});
          await readInfo();
          describe();
          if(target===ticket&&$('detail').open){
            await openDetail({code:item.code,page:p});
            if(result.notice)$('body').querySelector('[role=status]').textContent=result.notice;
          }
        }catch(e){message.textContent=e.message;}
        finally{inspect.disabled=false;}
      });
      inspect.disabled=busy;
      actions.append(inspect);
      message.textContent='点击后按需读取这一份夸克原件，只登记本页对象结构。';
    }
    stage.append(preview,nav,actions,message);
    const pageNumbers=item.assetPages||item.readyPages;
    if(pageNumbers.length){
      const row=node('div',undefined,'rl-page-links');
      row.append(node('span',item.assetPages?'同套素材 · '+pageNumbers.length+' 页':'同套可替换','muted'));
      // Large collections can have hundreds of pages. Keep the selected page in view.
      const limit=item.assetPages?20:pageNumbers.length;
      const at=pageNumbers.indexOf(p);
      const start=at<0?0:Math.max(0,Math.min(at-9,pageNumbers.length-limit));
      if(start)row.append(pageLink(item.code,pageNumbers[0],'首张'));
      for(const n of pageNumbers.slice(start,start+limit)){
        const b=pageLink(item.code,n);
        if(n===p)b.setAttribute('aria-current','page');
        row.append(b);
      }
      if(start+limit<pageNumbers.length)row.append(pageLink(item.code,pageNumbers.at(-1),'末张'));
      stage.append(row);
    }
  }
  function matchingCovers(item){
    const list=disclosure('封面相同，内页有差异 · '+item.sameCover.length);
    for(const other of item.sameCover){
      const first=other.different[0]||Math.min(other.pages,item.pages)+1;
      const jump=Math.min(first,other.pages);
      const why=other.different.length?'不同页码 '+other.different.join('、'):'共同范围相同，文稿长度不同';
      list.append(line(other.code,other.pages+' 页 · '+why));
      const links=node('div',undefined,'rl-page-links');
      if(first<=item.pages)links.append(pageLink(item.code,first,'本稿 P'+first));
      links.append(pageLink(other.code,jump,'另一稿 P'+jump));
      list.append(links);
    }
    return list;
  }
  function layoutChoice(module){
    const match=outlineLayouts;
    if(!match?.pages||match.familyId!==module.pack||match.body!==layoutRequestBody())return null;
    const picker=node('select');
    picker.setAttribute('aria-label','选择待换版的大纲页');
    for(const [i,page] of [...match.pages.values()].entries()){
      if(page.options.some(v=>v.sourceSlide===module.packPage)){
        const title=outlineDraft.outline.pages.find(p=>p.slideId===page.slideId)?.title;
        picker.add(new Option('第 '+(i+1)+' 页'+(title?' · '+title:''),page.slideId));
      }
    }
    if(!picker.options.length)return null;
    const box=node('div',undefined,'rl-apply');
    const apply=button('应用到大纲',()=>{
      if(match!==outlineLayouts||busy||match.body!==layoutRequestBody()||
         !match.pages.get(picker.value)?.options.some(v=>v.sourceSlide===module.packPage)){
        box.replaceChildren(node('p','大纲或所选模板已变动，请重新匹配。','muted'));
        return;
      }
      match.overrides.set(picker.value,module.packPage);
      drawOutlineLayouts();
      $('detail').close();
      activateView('outline');
    },'primary');
    apply.disabled=busy;
    box.append(picker,apply);
    return box;
  }
  function editRange(selected){
    const container=node('div',undefined,'rl-abilities');
    if(!selected.modules.length){
      container.append(node('p',selected.native?'已有对象记录。该页尚未声明可替换范围。':'此页用于查看版式。需核对原件对象和槽位后才能替换。','muted'));
    }
    for(const m of selected.modules){
      const section=node('section');
      if(m.target){
        section.append(node('h3','可供指定页面使用的组件'),node('p',m.layout),
          line('目标页',m.target.pack+' · P'+m.target.page+' · '+m.target.groups+' 组并列决策'),
          line('供体组',m.groups.map(g=>g[0]).join('、')+' · 继承目标配色'));
        section.append(pageLink(m.target.source,m.target.page,'查看指定目标页'));
      }else{
        section.append(node('h3',m.role),line('制作包',m.pack+' @'+m.revision+' · 包内 P'+m.packPage),
          line('仅限同套',m.operations.map(v=>operations[v]||v).join('、')));
        if(m.profile.titleGuide)section.append(node('p',m.profile.titleGuide,'muted'));
        if(m.artwork)section.append(line('可选图形',m.artwork.optional.map(o=>o.label).join('、')+' · 可保留或隐藏'));
        if(m.profile.contentBox)section.append(line('内容区',m.profile.contentBox.join(' / ')+' · 制作画布坐标'));
        if(m.profile.narrativeSlot)section.append(line('内容组',m.profile.narrativeSlot.groups.map(g=>g.groupId).join('、')));
        const apply=layoutChoice(m);
        if(apply)section.append(apply);
        const slots=disclosure('已声明的对象与权限 · '+m.slots.length);
        for(const slot of m.slots){
          slots.append(line(actionName[slot.action]||slot.action,
            slot.slotRole+' · 路径 '+slot.path+' · '+slot.boxPt.map(v=>Math.round(v*10)/10).join(' / ')+' pt'));
        }
        if(m.profile.protectedTopLevelShapeIds?.length)slots.append(line('保护对象',m.profile.protectedTopLevelShapeIds.join('、')));
        section.append(slots);
      }
      container.append(section);
    }
    if(selected.structure){
      const src=selected.structure,objects=src.objects||[];
      const block=disclosure('原生对象 · '+objects.length);
      block.append(line('画布',src.canvasPt.join(' × ')+' pt'),
        line('对象路径',src.paths==='shape-id'?'按原生对象 ID':'按对象顺序索引'));
      for(const obj of objects){
        const info=[obj.name,obj.kind,obj.fonts?.join('、'),obj.boxPt?.join(' / ')].filter(Boolean).join(' · ');
        block.append(line(obj.path,info));
      }
      container.append(block);
    }
    return container;
  }

  function deckView(item,stage,side){
    const p=item.selected;
    originalView(item,stage);
    side.append(node('div',[item.code,'原版第 '+p.page+' 页',item.canvas,item.tone].filter(Boolean).join(' · '),'muted'));
    const role=p.role==='unresolved'?'职责待核':term(p.role);
    const title=[role,...(p.facets.relation||[]).map(term),...(p.facets.visualFootprint||[]).map(term)].join(' · ');
    side.append(node('h3',title,'rl-roles'));
    if(p.excluded)side.append(node('p',p.assetOnly?'仅作素材参考，不参与整页替换。':'标记为非候选页，仅保留原页供回查。','rl-caution'));
    if(p.numericCheck)side.append(node('p','页内示例数字待核。只参考版式，制作时请使用自己的数据。','rl-caution'));
    if(item.kind==='collection')side.append(line('专用素材 PPT',item.kindReason));
    else if(view==='assets')side.append(line('素材来源','模板替换页'));
    const summary=view==='assets'||item.kind==='collection'?p.visual?.labels.visualFootprint?.reason:p.summary||item.family?.labels.visualGrammar?.reason;
    if(summary)side.append(node('p',summary));
    if(item.kind==='collection'||view==='assets'){
      if(p.assetIssue)side.append(node('p','本页已从素材检索中排除。'+p.assetIssue+'。','rl-caution'));
      if(p.elementNote){
        if(p.elementNote.trim()!==summary?.trim())side.append(node('p',p.elementNote));
        side.append(elementTags(p));
      }
      side.append(node('p','原页引用 '+item.code+'#P'+p.page+' · 对象与编辑范围按需核对夸克原件。','muted'));
    }else if(p.facets.objects)side.append(line('可见对象',p.facets.objects.map(term).join('、')));
    if(p.facets.slots)side.append(line('内容区域',p.facets.slots.map(term).join('、')));
    const palette=node('div',undefined,'rl-swatches');
    for(const c of item.palette){
      const swatch=node('span',undefined,'rl-swatch');
      const circle=node('i');circle.style.background=c.hex;
      swatch.append(circle,c.name+' '+c.percent+'%');swatch.title=c.hex;
      palette.append(swatch);
    }
    if(palette.childElementCount)side.append(palette);
    if(p.structure||(!p.excluded&&item.kind==='template'))side.append(editRange(p));
    if(!item.assetPages&&item.sameCover.length)side.append(matchingCovers(item));
    if(Object.keys(item.coverage).length){
      const pages=disclosure(item.assetPages?'素材页职责与原页号':'本套页面职责与原页号');
      for(const [k,nums] of Object.entries(item.coverage)){
        const row=node('div',undefined,'rl-page-links');
        row.append(node('span',term(k),'muted'));
        for(const n of nums)if(!item.assetPages||item.assetPages.includes(n))row.append(pageLink(item.code,n));
        if(row.childElementCount>1)pages.append(row);
      }
      if(pages.childElementCount>1)side.append(pages);
    }
    const source=disclosure('夸克来源与旧编号 · '+item.sources.length,Boolean(item.selectionReason));
    if(item.selectionReason)source.append(line('选留依据',item.selectionReason));
    for(const s of item.sources){
      const q=s.assessment;
      const label={alias:'同文件别名',published:'保留原件',duplicate:'已去重'}[s.state];
      source.append(line(label,s.code+' · '+s.filename+' · '+fmt(s.bytes)+' 字节'));
      if(s.state==='duplicate'&&s.basis)source.append(line('核对结果',s.basis));
      if(q.sealed!==undefined)source.append(line('标记依据',q.sealed?'职责明确 '+q.roles+' 页 · 有效字段 '+q.resolved+' 项 · 具体字段 '+q.specific+' 项 · 说明 '+q.varied+' 类 · 引证 '+q.evidence+' 次':'尚未封存'));
    }
    source.append(
      line('原页标识',p.slideId),line('总览分段',p.segment+' · 页框 '+p.box.join(' / ')+' px'),
      line('原件散列',item.source),line('总览散列',p.sheet),line('页图散列',p.pixels),
      line('使用条件','私有原件，授权需另行核对。'));
    side.append(evidence('原页画面依据',p.visual),evidence('整套视觉依据',item.family),source);
  }
  async function openDetail(params){
    const turn=++ticket;
    const dialog=$('detail'),body=$('body');
    if(!dialog.open){
      $('title').textContent='资源详情';
      body.replaceChildren(node('div','正在读取…','muted'));
      dialog.showModal();
    }
    body.setAttribute('aria-busy','true');
    try{
      const item=await json(api+'/detail?'+new URLSearchParams({...params,view}));
      if(turn!==ticket||!dialog.open)return;
      const stage=node('div',undefined,'rl-preview'),side=node('div',undefined,'rl-notes');
      deckView(item,stage,side);
      current=item;
      detailRoute='#settings/resources/'+view+'/'+item.code+'/'+item.selected.page;
      history.replaceState(null,'',detailRoute);
      $('title').textContent=item.title;
      // Replacing a focused pager drops key events on the document body.
      const pagerButtons=[...body.querySelectorAll('.rl-pager button')];
      const activeIndex=pagerButtons.indexOf(document.activeElement);
      const hadFocus=body.contains(document.activeElement);
      body.replaceChildren(stage,side);
      if(hadFocus||!dialog.contains(document.activeElement)){
        const next=stage.querySelectorAll('.rl-pager button')[activeIndex];
        (next&&!next.disabled?next:$('close')).focus({preventScroll:true});
      }
      body.scrollTop=0;
      dialog.scrollTop=0;
    }catch(e){
      if(turn===ticket){current=null;detailRoute=location.hash;body.replaceChildren(node('p',e.message,'muted'));}
    }finally{
      if(turn===ticket)body.removeAttribute('aria-busy');
    }
  }
  function jump(){
    const n=Math.min(pageCount,Math.max(1,Math.floor(Number($('page').value)||1)));
    load((n-1)*size,true);
  }
  for(const b of $('tabs').querySelectorAll('button')){
    b.onclick=()=>{if(meta)switchTo(b.dataset.library);};
  }
  $('mode').onchange=$('collapse').onchange=()=>load(0);
  $('reset').onclick=()=>switchTo(view);
  $('query').oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>load(0),220);};
  $('prev').onclick=()=>load(Math.max(0,offset-size),true);
  $('next').onclick=()=>load(offset+size,true);
  $('go').onclick=jump;
  $('page').onkeydown=e=>{if(e.key==='Enter')jump();};
  $('close').onclick=()=>$('detail').close();
  $('detail').onclose=()=>{
    if($('detail').open)return;
    ticket++;current=null;
    $('body').replaceChildren();
    if(location.hash===detailRoute)history.replaceState(null,'','#settings/resources/'+view);
    detailRoute='';
  };
  $('detail').onkeydown=e=>{
    if(!current?.selected||e.target.closest('input,select')||!['ArrowLeft','ArrowRight'].includes(e.key))return;
    const page=adjacentPage(current,e.key==='ArrowLeft'?-1:1);
    if(page){
      e.preventDefault();
      openDetail({code:current.code,page});
    }
  };
  function readInfo(){
    if(!loading)loading=json(api+'/info').then(info=>{
      meta=info;
      extra.topic=info.topics;extra.color=info.colors;
    }).finally(()=>{loading=null;});
    return loading;
  }
  $('sync').onclick=async()=>{
    $('sync').disabled=true;
    notice('正在核对已封存记录。如重复组有变化，会按标记质量重新选留。');
    try{
      const result=await json(api+'/sync',{method:'POST',headers:{'Content-Type':'application/json','X-Pptflow':'workbench'},body:'{}'});
      await readInfo();
      const values=Object.fromEntries([...$('fields').querySelectorAll('select')].map(s=>[s.dataset.field,s.value]));
      const collapsed=$('collapse').checked;
      configure({q:$('query').value,mode:$('mode').value,code:scope});
      for(const s of $('fields').querySelectorAll('select')){
        s.value=values[s.dataset.field]||'';
        s.classList.toggle('rl-set',!!s.value);
      }
      $('collapse').checked=collapsed;
      await load(0);
      const change=result.rebuilt?'已核对重复组并重新选留。':'已更新 '+fmt(result.updated)+' 份，撤回 '+fmt(result.withdrawn)+' 份。';
      notice(change+'当前共接收 '+fmt(result.sealed)+' 份保留文稿的标记。'+(result.reportNotice||''));
    }catch(e){notice(e.message);}
    finally{$('sync').disabled=false;}
  };
  window.loadResources=async()=>{
    try{
      if(!meta)await readInfo();
      if(currentView!=='settings')return;
      const [,name,tab,code,page]=location.hash.split('/');
      const next=name==='resources'&&Object.hasOwn(views,tab)?tab:'templates';
      if(!pageCount||view!==next||code){
        view=next;configure();
        if(code&&/^Q[0-9a-f]{10}$/i.test(code))openDetail(page?{code,page}:{code});
        await load(0);
      }
    }catch(e){notice(e.message);}
  };
})();
