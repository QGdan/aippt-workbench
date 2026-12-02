'use strict';
const payload=JSON.parse(document.querySelector('#payload').textContent);
const {spec,assets,modules,provenance}=payload,{deck,theme}=spec;
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const color=k=>'#'+(theme.colors[k]||k),datasets=Object.fromEntries(spec.datasets.map(d=>[d.datasetId,d]));
const main=document.querySelector('main'),select=document.querySelector('#pages');
const boxStyle=b=>`left:${b.x}px;top:${b.y}px;width:${b.w}px;height:${b.h}px;`;
const styleText=s=>`font-family:${JSON.stringify(s.fontFamily||theme.fontFamily)};font-size:${s.fontSize}px;color:${color(s.color)};font-weight:${s.bold?700:400};font-style:${s.italic?'italic':'normal'};text-decoration:${s.underline?'underline':'none'};text-align:${s.align};`;
const chartText=(x,y,text,opts='')=>`<text x="${x}" y="${y}" font-size="12" fill="${color('muted')}" ${opts}>${esc(text)}</text>`;

function chart(e) {
  const data=datasets[e.dataRef],w=e.boxPt.w,h=e.boxPt.h;
  const all=data.series.flatMap(s=>s.values),min=Math.min(0,...all),max=Math.max(0,...all);
  const span=max-min||1,lo=min<0?min-span*.14:0,hi=max+span*.18;
  const left=42,right=w-12,top=16,bottom=h-72,ph=bottom-top;
  const y=v=>bottom-(v-lo)/(hi-lo)*ph;
  let svg='';
  for(let i=0;i<=4;i++){
    const v=lo+(hi-lo)*i/4;
    svg+=`<line x1="${left}" x2="${right}" y1="${y(v)}" y2="${y(v)}" stroke="${color('line')}" stroke-width=".5"/>`;
    svg+=chartText(left-7,y(v)+4,Number(v.toFixed(1)),'text-anchor="end" font-size="11"');
  }
  const step=(right-left)/data.categories.length;
  data.categories.forEach((t,i)=>{svg+=chartText(left+step*(i+.5),bottom+22,t,'text-anchor="middle"');});
  data.series.forEach((series,j)=>{
    const c=color(j%2?'gold':'accent');let points=[];
    series.values.forEach((v,i)=>{
      const cx=left+step*(i+.5),barw=Math.min(34,step*.72/data.series.length),x=cx+(j-(data.series.length-1)/2)*barw;
      if(e.chartType==='bar') svg+=`<rect x="${x-barw/2}" y="${Math.min(y(v),y(0))}" width="${barw-2}" height="${Math.abs(y(v)-y(0))}" fill="${c}"/>`;
      else {points.push(`${cx},${y(v)}`);svg+=`<circle cx="${cx}" cy="${y(v)}" r="3" fill="${c}"/>`;}
      svg+=chartText(e.chartType==='bar'?x:cx,y(v)+(v<0?16:-8),v,'text-anchor="middle"');
    });
    if(points.length)svg+=`<polyline points="${points.join(' ')}" fill="none" stroke="${c}" stroke-width="2"/>`;
  });
  const legends=data.series.map(s=>s.name.length*12+35),total=legends.reduce((a,b)=>a+b,0);let lx=(w-total)/2;
  data.series.forEach((s,j)=>{svg+=`<rect x="${lx}" y="${h-24}" width="12" height="8" fill="${color(j%2?'gold':'accent')}"/>`+chartText(lx+18,h-16,s.name);lx+=legends[j];});
  return `<svg class="object chart-object" style="${boxStyle(e.boxPt)}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(data.unit)}，浏览器数据示意图" xmlns="http://www.w3.org/2000/svg">${svg}</svg>`;
}

function connector(e,slide){
  const a=slide.elements.find(x=>x.id===e.sourceElementId).boxPt,b=slide.elements.find(x=>x.id===e.targetElementId).boxPt;
  const dx=b.x+b.w/2-a.x-a.w/2,dy=b.y+b.h/2-a.y-a.h/2;let x1,y1,x2,y2;
  if(Math.abs(dx)>=Math.abs(dy)){x1=a.x+(dx>=0?a.w:0);y1=a.y+a.h/2;x2=b.x+(dx>=0?0:b.w);y2=b.y+b.h/2;}
  else{x1=a.x+a.w/2;y1=a.y+(dy>=0?a.h:0);x2=b.x+b.w/2;y2=b.y+(dy>=0?0:b.h);}
  const marker=`arrow-${slide.slideId}-${e.id}`;
  return `<svg class="object" style="inset:0;width:100%;height:100%;pointer-events:none" viewBox="0 0 ${deck.canvas.widthPt} ${deck.canvas.heightPt}"><defs><marker id="${marker}" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto"><path d="M0,0 L7,3.5 L0,7 Z" fill="${color(e.color)}"/></marker></defs><line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${color(e.color)}" stroke-width="${e.widthPt}" marker-end="url(#${marker})"/></svg>`;
}

function element(e,slide) {
  const attrs=`data-element="${esc(e.id)}" data-type="${e.type}"`,b=e.boxPt;
  if(e.type==='connector')return connector(e,slide).replace('<svg ',`<svg ${attrs} `);
  if(e.type==='chart')return chart(e).replace('<svg ',`<svg ${attrs} `);
  if(e.type==='image'||e.type==='svg'){
    const src=e.type==='svg'?modules[e.conversionRef.sha256.toLowerCase()]:assets[e.assetRef];
    return `<img ${attrs} class="object" src="${esc(src)}" alt="${esc(e.assetRef)}" style="${boxStyle(b)}object-fit:${e.type==='svg'?'contain':e.fit}"/>`;
  }
  if(e.type==='table'){
    const cols=e.rows[0].map((_,i)=>`<col style="width:${e.columnWidths?e.columnWidths[i]/b.w*100:100/e.rows[0].length}%">`).join('');
    const rows=e.rows.map((r,i)=>`<tr style="height:${b.h/e.rows.length}px;background:${color(i===0?'dark':i%2?'white':'soft')};color:${color(i===0?'white':'ink')};font-weight:${i===0?700:400}">${r.map(t=>`<td><span class="cell-text">${esc(t)}</span></td>`).join('')}</tr>`).join('');
    return `<table ${attrs} class="object" style="${boxStyle(b)}font-size:${e.fontSize}px;font-family:${esc(JSON.stringify(theme.fontFamily))}"><colgroup>${cols}</colgroup><tbody>${rows}</tbody></table>`;
  }
  const s=theme.textStyles[e.style],text=e.textFrom==='headline'?slide.headline:e.text||'';
  if(e.type==='shape'&&!text)return `<div ${attrs} class="object shape-object ${e.shape}" style="${boxStyle(b)}background:${color(e.fill)};border-color:${color(e.line||e.fill)}"></div>`;
  const shape=e.type==='shape'?`background:${color(e.fill)};border-color:${color(e.line||e.fill)};padding:8px;`:'';
  return `<div ${attrs} class="object text-object ${e.type==='shape'?'shape-object '+e.shape:''}" style="${boxStyle(b)}${esc(styleText(s))}${shape}"><div class="text-body">${esc(text)}</div></div>`;
}

const requestedSlide=new URLSearchParams(location.search).get('slide');
const embedded=window.parent!==window&&deck.slides.some(slide=>slide.slideId===requestedSlide);
if(embedded)document.documentElement.classList.add('embedded');
deck.slides.forEach((slide,i)=>{
  if(embedded&&slide.slideId!==requestedSlide)return;
  const sheet=document.createElement('article');sheet.className='sheet';sheet.dataset.slide=slide.slideId;
  sheet.innerHTML=`<p class="caption">${String(i+1).padStart(2,'0')} / ${deck.slides.length} · ${esc(slide.role)} · ${esc(slide.headline)}</p><div class="stage"><div class="page" style="width:${deck.canvas.widthPt}px;height:${deck.canvas.heightPt}px;background:${color(slide.background)}">${slide.elements.map(e=>element(e,slide)).join('')}</div></div>`;
  main.append(sheet);const option=document.createElement('option');option.value=embedded?0:i;option.textContent=`${i+1}. ${slide.headline}`;select.append(option);
});
const sheets=[...document.querySelectorAll('.sheet')];let current=0;
function navigate(n){current=Math.max(0,Math.min(sheets.length-1,n));select.value=current;sheets[current].scrollIntoView({block:'start'});updateButtons();}
function updateButtons(){document.querySelector('#prev').disabled=current===0;document.querySelector('#next').disabled=current===sheets.length-1;}
document.querySelector('#prev').addEventListener('click',()=>navigate(current-1));
document.querySelector('#next').addEventListener('click',()=>navigate(current+1));
select.addEventListener('change',()=>navigate(Number(select.value)));
document.addEventListener('keydown',e=>{if(['SELECT','INPUT','TEXTAREA'].includes(e.target.tagName)||e.altKey||e.ctrlKey||e.metaKey)return;if(e.key==='ArrowRight'||e.key==='PageDown'){e.preventDefault();navigate(current+1);}if(e.key==='ArrowLeft'||e.key==='PageUp'){e.preventDefault();navigate(current-1);}});
function resize(){for(const stage of document.querySelectorAll('.stage')){const scale=stage.clientWidth/deck.canvas.widthPt;stage.style.height=deck.canvas.heightPt*scale+'px';stage.firstElementChild.style.transform=`scale(${scale})`;}}
new ResizeObserver(resize).observe(main);resize();updateButtons();
const observer=new IntersectionObserver(()=>{
  // Observer entries describe threshold changes, so use live bounds for every page.
  const visible=sheets.map((sheet,index)=>{const b=sheet.getBoundingClientRect();return {index,ratio:Math.max(0,Math.min(b.bottom,innerHeight)-Math.max(b.top,0))/b.height};});
  if(visible[current].ratio>=.5)return;
  visible.sort((a,b)=>b.ratio-a.ratio);
  if(visible[0].ratio>0){current=visible[0].index;select.value=current;updateButtons();}
},{threshold:.5});sheets.forEach(s=>observer.observe(s));
document.querySelector('#provenance').textContent=`构建 ${provenance.buildId} · 规格 ${provenance.specSha256.slice(0,12)}`;

function measure(){
  const measurements=[];
  for(const sheet of sheets)for(const frame of sheet.querySelectorAll('.text-object,td')){
    const body=frame.querySelector('.text-body,.cell-text');if(!body?.textContent)continue;
    const scale=sheet.querySelector('.stage').clientWidth/deck.canvas.widthPt;
    const fr=frame.getBoundingClientRect(),range=document.createRange();range.selectNodeContents(body);const br=range.getBoundingClientRect();
    const overflow=br.left<fr.left-1.5*scale||br.right>fr.right+1.5*scale||br.top<fr.top-1.5*scale||br.bottom>fr.bottom+1.5*scale;
    frame.classList.toggle('overflow',overflow);
    measurements.push({slideId:sheet.dataset.slide,elementId:frame.closest('[data-element]').dataset.element,text:body.textContent,overflow,frame:[fr.width/scale,fr.height/scale],textSize:[br.width/scale,br.height/scale]});
  }
  window.previewMeasurements=measurements;
  const failed=measurements.filter(m=>m.overflow);const status=document.querySelector('#capacity');status.classList.toggle('bad',failed.length>0);status.textContent=failed.length?`${failed.length} 处浏览器文字溢出；请改写或拆页`:`${measurements.length} 处文字测量通过 · Office 效果需另行检查`;
  window.previewReady=true;return measurements;
}
window.measurePreview=measure;
document.fonts.ready.then(async()=>{await Promise.all([...document.images].map(i=>i.decode().catch(()=>{})));measure();});
