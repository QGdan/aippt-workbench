"use strict";

const selectedObjects=()=>objects().filter(o=>matches.length>1?matches.includes(o.id):o.id===selectedObject);
function selectionBounds(){
  const boxes=selectedObjects().filter(o=>o.boxPt).map(o=>o.boxPt);if(!boxes.length)return null;
  const x=Math.min(...boxes.map(b=>b.x)),y=Math.min(...boxes.map(b=>b.y));
  return {x,y,w:Math.max(...boxes.map(b=>b.x+b.w))-x,h:Math.max(...boxes.map(b=>b.y+b.h))-y};
}
function groupDelta(event){const p=point(event),b=gesture.bounds,c=state.deck.canvas;return {x:Math.max(-b.x,Math.min(c.widthPt-b.x-b.w,p.x-gesture.start.x)),y:Math.max(-b.y,Math.min(c.heightPt-b.y-b.h,p.y-gesture.start.y))};}
function editorControls(){
  if(!state)return;
  el('edit-undo').disabled=busy||!state.editorHistory?.canUndo;el('edit-redo').disabled=busy||!state.editorHistory?.canRedo;
  const selected=selectedObjects(),text=selected.filter(o=>['text','shape'].includes(o.type)),index=state.deck.slides.indexOf(slide());
  for(const id of ['page-add','page-copy'])el(id).disabled=busy;
  el('page-delete').disabled=busy||state.deck.slides.length===1;el('page-up').disabled=busy||index===0;el('page-down').disabled=busy||index===state.deck.slides.length-1;
  el('align-objects').disabled=busy||!selected.length;
  el('edit-selection-count').textContent=selected.length?'已选择 '+selected.length+' 个对象':'点击或 Shift 多选对象';
  for(const id of ['ribbon-font','ribbon-size','ribbon-color','ribbon-bold','ribbon-italic','ribbon-underline'])el(id).disabled=busy||!text.length;
  for(const id of ['insert-table','insert-chart'])el(id).disabled=busy;
  if(text.length){
    const style=state.theme.textStyles[text[0].style],font=style.fontFamily||state.theme.fontFamily;
    if(![...el('ribbon-font').options].some(o=>o.value===font))el('ribbon-font').append(option(font,font));
    el('ribbon-font').value=font;el('ribbon-size').value=style.fontSize;el('ribbon-color').value='#'+(state.theme.colors[style.color]||style.color);
    for(const key of ['bold','italic','underline'])el('ribbon-'+key).setAttribute('aria-pressed',String(Boolean(style[key])));
  }
  for(const id of ['duplicate-object','delete-object'])el(id).disabled=busy||!selected.length;
}

for(const [id,action] of [['edit-undo','editor-undo'],['edit-redo','editor-redo']])el(id).addEventListener('click',()=>submit(action));
for(const [id,action] of [['page-add','add'],['page-copy','duplicate'],['page-delete','delete'],['page-up','move'],['page-down','move']])el(id).addEventListener('click',()=>{
  const request={action,slideId:selectedPage};if(action==='move')request.index=state.deck.slides.indexOf(slide())+(id==='page-up'?-1:1);
  matches=[];selectedObject=null;selectedRegion=null;submit('slide-edit',JSON.stringify(request));
});
function applyTextStyle(value){return editObjects(selectedObjects().filter(o=>['text','shape'].includes(o.type)&&Object.entries(value).some(([key,v])=>{const s=state.theme.textStyles[o.style],current=['bold','italic','underline'].includes(key)?Boolean(s[key]):key==='fontFamily'?s[key]||state.theme.fontFamily:s[key];return current!==v;})).map(o=>objectOperation(o.id,'setStyle',value)));}
el('ribbon-font').addEventListener('change',event=>applyTextStyle({fontFamily:event.target.value}));
el('ribbon-size').addEventListener('change',event=>{const n=event.target.valueAsNumber;if(n>0&&n<=400)applyTextStyle({fontSize:n});});
el('ribbon-color').addEventListener('change',event=>applyTextStyle({color:event.target.value.slice(1)}));
for(const key of ['bold','italic','underline'])el('ribbon-'+key).addEventListener('click',()=>applyTextStyle({[key]:el('ribbon-'+key).getAttribute('aria-pressed')!=='true'}));
el('align-objects').addEventListener('change',event=>{
  const alignment=event.target.value;event.target.value='';if(!alignment)return;
  const items=selectedObjects().filter(o=>o.boxPt);if(!items.length)return;
  const b=items.length===1?{x:0,y:0,w:state.deck.canvas.widthPt,h:state.deck.canvas.heightPt}:selectionBounds(),ops=[];
  if(['horizontal','vertical'].includes(alignment)){
    if(items.length<3)return notice('分布操作需要至少选择三个对象。');
    const axis=alignment==='horizontal'?'x':'y',size=axis==='x'?'w':'h';items.sort((a,b)=>a.boxPt[axis]-b.boxPt[axis]);
    const total=items.reduce((sum,o)=>sum+o.boxPt[size],0),gap=(b[size]-total)/(items.length-1);let position=b[axis];
    for(const o of items){if(Math.abs(position-o.boxPt[axis])>.01)ops.push(objectOperation(o.id,'setBox',{[axis]:position}));position+=o.boxPt[size]+gap;}
  }else for(const o of items){
    const p=o.boxPt,changes={};
    if(['left','center','right'].includes(alignment))changes.x=alignment==='left'?b.x:alignment==='right'?b.x+b.w-p.w:b.x+(b.w-p.w)/2;
    else changes.y=alignment==='top'?b.y:alignment==='bottom'?b.y+b.h-p.h:b.y+(b.h-p.h)/2;
    if(Object.keys(changes).some(k=>Math.abs(changes[k]-p[k])>.01))ops.push(objectOperation(o.id,'setBox',changes));
  }
  editObjects(ops);
});

const tools=document.querySelector('.object-tools');
for(const [id,label,type] of [['insert-table','插入表格','table'],['insert-chart','插入图表','chart']]){
  const button=node('button',label);button.id=id;button.type='button';tools.insertBefore(button,el('duplicate-object'));
  button.addEventListener('click',()=>{
    const boxPt={x:100,y:175,w:600,h:220};
    if(type==='table')addCanvasObject({type,rows:[['项目','说明'],['项目一','双击或在右侧修改'],['项目二','填写内容']],fontSize:20,boxPt});
    else addCanvasObject({type,chartType:'bar',dataRef:'new_data',dataset:{datasetId:'data_'+crypto.randomUUID().slice(0,8),categories:['类别一','类别二','类别三'],series:[{name:'示例数据',values:[10,20,15]}],unit:'',synthetic:true,sourceRefs:[]},boxPt});
  });
}

function objectDataEditor(object,form){
  if(!['table','chart'].includes(object.type))return null;
  const chart=object.type==='chart',data=chart?state.datasets.find(d=>d.datasetId===object.dataRef):null;
  const initial=chart?[["类别",...data.series.map(s=>s.name)],...data.categories.map((c,i)=>[c,...data.series.map(s=>s.values[i])])]:object.rows;
  let rows=structuredClone(initial);const wrapper=node('div',undefined,'data-grid-wrap'),grid=node('table',undefined,'data-grid'),actions=node('div',undefined,'object-tools');
  const render=()=>{grid.replaceChildren(...rows.map((row,i)=>{const tr=node('tr');for(const [j,value]of row.entries()){const td=node('td'),input=node('input');input.value=value;input.setAttribute('aria-label','第'+(i+1)+'行第'+(j+1)+'列');if(chart&&i>0&&j>0){input.type='number';input.step='any';}input.addEventListener('input',()=>rows[i][j]=input.value);td.append(input);tr.append(td);}return tr;}));};render();
  for(const [label,run]of [['加一行',()=>rows.push(rows[0].map((_,j)=>chart&&j>0?'0':''))],['加一列',()=>rows.forEach((r,i)=>r.push(chart?(i===0?'新系列':'0'):''))],['删末行',()=>{if(rows.length>2)rows.pop();}],['删末列',()=>{if(rows[0].length>(chart?2:1))rows.forEach(r=>r.pop());}]]){
    const button=node('button',label);button.type='button';button.addEventListener('click',()=>{run();render();});actions.append(button);
  }
  wrapper.append(grid);form.append(node('h3',chart?'图表数据':'表格内容'),wrapper,actions);
  if(chart)form.append(node('p',(data.synthetic?'当前为示例/手动数据。':'数据来自已导入资料。')+'同一数据集关联的图表会同步更新。','muted'));
  return ()=>{
    if(JSON.stringify(initial)===JSON.stringify(rows))return null;
    if(!chart)return {rows};
    const categories=rows.slice(1).map(r=>String(r[0])),series=rows[0].slice(1).map((name,j)=>({name:String(name),values:rows.slice(1).map(r=>{if(String(r[j+1]).trim()===''||!Number.isFinite(Number(r[j+1])))throw Error('图表数值必须是有效数字。');return Number(r[j+1]);})}));
    return {categories,series};
  };
}

// Multiple-object commands are one revision, so one undo restores the whole action.
for(const id of ['duplicate-object','delete-object'])el(id).addEventListener('click',()=>{
  if(matches.length<2)return;
  const ops=selectedObjects().map(o=>{
    if(id==='delete-object')return objectOperation(o.id,'removeElement',{});
    const value=structuredClone(o);delete value.id;if(value.boxPt){value.boxPt.x=Math.min(state.deck.canvas.widthPt-value.boxPt.w,value.boxPt.x+12);value.boxPt.y=Math.min(state.deck.canvas.heightPt-value.boxPt.h,value.boxPt.y+12);}
    return objectOperation('object_'+crypto.randomUUID().slice(0,8),'addElement',value);
  });editObjects(ops);
});
document.addEventListener('keydown',event=>{
  if(busy||!state||currentView!=='editor'||['INPUT','TEXTAREA','SELECT'].includes(event.target.tagName)||event.target.isContentEditable)return;
  if(event.ctrlKey||event.metaKey){
    const key=event.key.toLowerCase();
    if(key==='z'||key==='y'){event.preventDefault();const button=el(key==='y'||event.shiftKey?'edit-redo':'edit-undo');if(!button.disabled)button.click();}
    else if(key==='a'){event.preventDefault();matches=objects().filter(o=>o.boxPt).map(o=>o.id);selectedObject=matches.length===1?matches[0]:null;selectedRegion=selectionBounds();drawBoxes();drawInspector();drawAI();controls();}
    else if(key==='d'){event.preventDefault();el('duplicate-object').click();}
    return;
  }
  if((event.key==='Delete'||event.key==='Backspace')&&matches.length>1){event.preventDefault();el('delete-object').click();}
  if(['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(event.key)&&selectedObjects().length){
    event.preventDefault();const step=event.shiftKey?10:1,c=state.deck.canvas;
    editObjects(selectedObjects().filter(o=>o.boxPt).map(o=>{const b=o.boxPt;return objectOperation(o.id,'setBox',{x:Math.max(0,Math.min(c.widthPt-b.w,b.x+(event.key==='ArrowLeft'?-step:event.key==='ArrowRight'?step:0))),y:Math.max(0,Math.min(c.heightPt-b.h,b.y+(event.key==='ArrowUp'?-step:event.key==='ArrowDown'?step:0)))});}));
  }
});

const tabs=node('div',undefined,'inspector-tabs');tabs.setAttribute('role','tablist');
for(const [key,label]of [['ai','AI 改稿'],['object','对象属性']]){
  const button=node('button',label);button.type='button';button.setAttribute('role','tab');button.dataset.tab=key;tabs.append(button);button.addEventListener('click',()=>setInspectorTab(key));
}
document.querySelector('.inspector').prepend(tabs);
function setInspectorTab(tab){
  for(const child of document.querySelector('.inspector').children)if(child!==tabs)child.hidden=tab==='object'?child.id!=='manual':child.id==='manual';
  el('manual').open=tab==='object';for(const button of tabs.children)button.setAttribute('aria-selected',String(button.dataset.tab===tab));
}
setInspectorTab('ai');
el('objects').addEventListener('change',()=>setInspectorTab('object'));
overlay.addEventListener('pointerup',()=>{if(!regionMode&&selectedObjects().length)setInspectorTab('object');});
el('pick-region').addEventListener('click',()=>setInspectorTab('ai'));
el('jump-to-edit').addEventListener('click',()=>setInspectorTab('ai'));
