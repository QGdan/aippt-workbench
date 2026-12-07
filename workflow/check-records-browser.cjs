// Read-only verification of the saved execution canvas; 8080 is the main entry.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../app/node_modules/playwright');
(async()=>{
 const base=(process.argv[2]||'http://127.0.0.1:8080').replace(/\/$/,''),out=path.resolve(process.argv[3]||'tmp/records-console');
 const url=new URL(base);assert.ok(['127.0.0.1','localhost'].includes(url.hostname));fs.mkdirSync(out,{recursive:true});
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});
 const page=await browser.newPage({viewport:{width:1600,height:1100},reducedMotion:'reduce'}),errors=[],writes=[],external=[];
 page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',route=>{const req=route.request(),u=new URL(req.url());if(u.origin!==url.origin){external.push(u.origin);return route.abort();}if(req.method()!=='GET'){writes.push(req.method()+' '+u.pathname);return route.abort();}return route.continue();});
 try{
  await page.goto(base+'/#tasks');
  assert.equal(await page.locator('#agent-engine').textContent(),'制作引擎：Codex · PPT 工具');
  assert.equal(await page.locator('#agent-driver, #design-style, .design-picker').count(),0);
  await page.locator('#record-detail .ops-control-room').waitFor();
  const run=await page.locator('#record-detail').getAttribute('data-run-id');assert.ok(run);
  const get=async p=>{const r=await page.request.get(base+p);assert.ok(r.ok(),p);return r.json()};
  const trace=await get('/api/agent/runs/'+run+'/trace'),graph=await get('/api/agent/runs/'+run+'/graph'),steps=trace.stageTrace.flatMap(s=>s.steps);
  assert.ok(graph?.nodes?.length);assert.equal(await page.locator('#record-detail .ops-graph-node').count(),graph.nodes.length);
  const counts=Object.fromEntries(['source','outline','skill','check','operation'].map(t=>[t,graph.nodes.filter(n=>n.type===t).length]));
  for(const type of ['source','outline','skill','check','operation'])assert.equal(await page.locator('#record-detail .ops-graph-node[data-type='+type+']').count(),counts[type],type+' nodes must match saved graph');
  assert.ok(counts.operation>0,'Select a saved task with operation evidence');
  assert.deepEqual(trace.methodTrace.map(m=>m.ref).sort(),graph.nodes.filter(n=>n.type==='skill'&&(!n.runId||n.runId===run)).map(n=>n.label).sort());
  const relationships={};for(const type of ['explicit_skill','parent_call']){relationships[type]=graph.edges.filter(e=>e.type===type).length;}
  const viewportRoot=page.locator('#record-detail .ops-graph-viewport');
  if(await viewportRoot.evaluate(n=>n.classList.contains('is-collapsed')))await page.getByRole('button',{name:'展开 / 折叠 Skill'}).click();
  if(!await viewportRoot.evaluate(n=>n.classList.contains('show-internal')))await page.getByRole('button',{name:'展开 / 折叠内部步骤'}).click();
  await page.waitForTimeout(300);
  for(const type of ['explicit_skill','parent_call']) if(relationships[type])assert.ok(await page.locator('#record-detail .ops-graph-lines path[data-kind='+type+']').count()>0,type+' must be drawn');
  const geometry=await page.evaluate(()=>{
   const nodes=[...document.querySelectorAll('#record-detail .ops-graph-node')].filter(n=>getComputedStyle(n).display!=='none');
   const rects=nodes.map(n=>({id:n.dataset.graphId,x:n.offsetLeft,y:n.offsetTop,w:n.offsetWidth,h:n.offsetHeight}));let overlaps=0;
   for(let i=0;i<rects.length;i++)for(let j=i+1;j<rects.length;j++){const a=rects[i],b=rects[j];if(a.x<b.x+b.w&&a.x+a.w>b.x&&a.y<b.y+b.h&&a.y+a.h>b.y)overlaps++;}
   const paths=[...document.querySelectorAll('#record-detail .ops-graph-lines path')];return {visibleNodes:rects.length,overlaps,pathCount:paths.length,invalidPaths:paths.filter(p=>!p.getAttribute('d')||/NaN|Infinity/.test(p.getAttribute('d'))).length};
  });assert.equal(geometry.overlaps,0);assert.equal(geometry.invalidPaths,0);assert.ok(geometry.pathCount>0);
  const source=page.locator('#record-detail .ops-graph-node[data-type=source]').first();if(counts.source){await source.evaluate(n=>n.click());assert.ok(await page.locator('#record-detail .ops-graph-card>.ops-inspector h4').count());}
  await page.locator('#record-detail .ops-ledger-disclosure>summary').click();assert.ok(await page.locator('#record-detail .ops-ledger-disclosure').evaluate(n=>n.open));
  assert.equal(await page.locator('#record-detail .ops-call-row').count(),steps.length);
  const simplify=value=>value===null?'未记录':JSON.stringify(value,(key,item)=>(/(sha256|hash)$/i.test(key)||/^(projectToken|inputToken|requestId|stepId|operationId|providerRequestId)$/i.test(key))?undefined:typeof item==='string'?item.replace(/\b(?:[0-9a-f]{32,}|[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\b/gi,'[内部标识已隐藏]'):item,2);
  let chosen=null,missing=null;
  for(const step of steps){const e=await get('/api/agent/runs/'+run+'/step?id='+encodeURIComponent(step.id));if(!chosen&&e.input!==null&&e.result!==null)chosen={step,e};if(!missing&&e.result===null)missing={step,e};if(chosen&&missing)break;}
  assert.ok(chosen,'saved input and output needed');
  async function select(item){await page.locator('#record-detail .ops-call-row').evaluateAll((rows,id)=>rows.find(row=>row.dataset.stepId===id)?.click(),item.step.id);for(const [name,key] of [['输入','input'],['结果','result']]){await page.locator('#record-detail .ops-graph-card>.ops-inspector .ops-inspector-tabs').getByRole('button',{name,exact:true}).click();const box=page.locator('#record-detail .ops-graph-card>.ops-inspector .ops-evidence>.ops-json');await box.waitFor();await page.waitForFunction(expected=>document.querySelector('#record-detail .ops-graph-card>.ops-inspector .ops-evidence>.ops-json')?.textContent===expected,simplify(item.e[key]));}}
  await select(chosen);if(missing)await select(missing);
  const viewport=[];for(const width of [1600,390]){await page.setViewportSize({width,height:1100});await page.waitForTimeout(100);const detail=await page.evaluate(()=>({scrollWidth:document.documentElement.scrollWidth,innerWidth,offenders:[...document.querySelectorAll('body *')].filter(e=>{const r=e.getBoundingClientRect();return r.width&&getComputedStyle(e).position!=='absolute'&&r.right>innerWidth+1&&!e.closest('.ops-graph-world')}).map(e=>({tag:e.tagName,id:e.id,cls:String(e.className).slice(0,120),right:Math.round(e.getBoundingClientRect().right),width:Math.round(e.getBoundingClientRect().width)})).slice(0,12)}));const overflow=detail.scrollWidth>detail.innerWidth+1;if(overflow)await page.screenshot({path:path.join(out,'overflow-390.png')});viewport.push({width,overflow,detail,inspectorVisible:await page.locator('#record-detail .ops-graph-card>.ops-inspector').isVisible()});}
  assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);assert.deepEqual(external,[]);
  const report={status:viewport.some(v=>v.overflow)?'attention':'passed',entry:base,acceptance:url.port==='8080'?'main_workbench':'preview_only',runId:run,counts,relationships,geometry,viewport,coverage:{sourceNodes:counts.source?'matched saved graph':'not_present',outlineNodes:counts.outline?'matched saved graph':'not_present',explicitSkill:relationships.explicit_skill?'matched saved graph':'not_present',parentCalls:relationships.parent_call?'matched saved graph':'not_present',exactSavedInputOutput:'verified',missingOutput:missing?'verified as 未记录':'not present in selected task',checkNode:counts.check?'present':'not present in selected task',skillRefs:'matched saved methods',ledger:'opened and matched saved steps'},browserErrors:errors,writeRequests:writes,externalRequests:external,modelCalls:0,officeCalls:0};
  fs.writeFileSync(path.join(out,'browser-check.json'),JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
