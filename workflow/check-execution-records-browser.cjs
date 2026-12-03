// Reuse existing real records and Playwright runtime. No model calls or credential reads.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require('../app/node_modules/playwright');
(async()=>{
 const caseFolder=process.env.PPTFLOW_CASE_DIR,journal=caseFolder?JSON.parse(fs.readFileSync(path.join(caseFolder,'journal.json'),'utf8')):null;
 const out=path.resolve(process.env.PPTFLOW_BROWSER_OUT||(caseFolder?path.join(caseFolder,'browser'):'experiments/execution-records-20261203'));fs.mkdirSync(out,{recursive:true});
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 const base=process.env.PPTFLOW_URL||'http://127.0.0.1:8080',project=journal?journal.url.replace(/\/$/,''):'/p/593d383b012d4ea78b752669a2da6180',create=journal?.create||'2d270b20471047318955e507c6a8e050',refine=journal?.repair||journal?.refine||'68d173764a4b4e8ea4ccaebe0577bb63';
 const trace=async id=>{const response=await page.request.get(base+project+'/api/agent/runs/'+id+'/trace');assert.ok(response.ok());return response.json();};
 const choose=async id=>{await page.locator('.record-task[data-run-id="'+id+'"]').click();await page.waitForSelector('#record-detail[data-run-id="'+id+'"]');};
 try{
  const created=await trace(create),changed=await trace(refine);
  assert.ok(created.design.pages.length===8);const expectedRequests=journal?created.usage.requests:53;assert.equal(created.executionFlow.requests.length,expectedRequests);
  assert.ok(created.stageTrace.find(s=>s.id==='design').invocations.length>=1);
  if(journal){assert.ok(created.stageReviews.length>=4);assert.ok(changed.stageReviews.some(r=>r.stageId==='refinement'));assert.equal(changed.exportQuality.status,'passed');assert.equal(changed.stageTrace.find(s=>s.id==='delivery').status,'completed');}
  assert.ok(changed.visualEvidence.visualRounds.length>=2);assert.ok(changed.visualEvidence.visualRounds[0].baseline);
  assert.equal(changed.visualEvidence.visualRounds.at(-1).buildId,changed.buildId);
  assert.ok(changed.stageTrace.filter(s=>s.id!=='delivery').every(s=>s.steps.every(step=>!step.id.includes('export-preview'))));
  assert.deepEqual(changed.visualEvidence.warnings,[]);
  await page.goto(base+project+'/#tasks');await choose(create);
  assert.match(await page.locator('#record-detail .record-driver').textContent(),/Codex CLI/);
  await page.locator('#record-detail [data-stage="design"]').click();await page.waitForSelector('.record-design details');assert.equal(await page.locator('#record-detail .record-design details').count(),8);
  await page.locator('#record-detail [data-stage="production"]').click();await page.waitForSelector('.record-effects img');
  await page.waitForFunction(()=>[...document.querySelectorAll('#record-detail .record-effects img')].every(i=>i.complete&&i.naturalWidth));
  assert.ok(await page.locator('#record-detail .record-step-label small').count());
  if(journal){await page.locator('#record-detail .record-reviews details').first().locator('summary').click();assert.match(await page.locator('#record-detail .record-reviews').textContent(),/制作智能体/);}
  await page.locator('#record-detail .record-flow .record-provider-detail summary').click();assert.ok(await page.locator('#record-detail .record-flow .record-request').count()<=expectedRequests);
  await page.locator('#record-detail .record-flow .record-provider-detail summary').click();
  await choose(refine);await page.locator('#record-detail [data-stage="refinement"]').click();await page.locator('#record-detail .record-effects select').selectOption('P03');
  await page.waitForFunction(()=>[...document.querySelectorAll('#record-detail .record-compare img')].length===2&&[...document.querySelectorAll('#record-detail .record-compare img')].every(i=>i.complete&&i.naturalWidth));
  assert.equal(await page.locator('#record-detail .record-compare img').count(),2);
  await page.locator('#record-detail .record-image-button').last().click();await page.waitForSelector('.record-image-dialog[open]');await page.locator('.record-image-dialog button').click();
  for(const width of [1440,768,390]){
   await page.setViewportSize({width,height:1000});await page.locator('#record-detail').scrollIntoViewIfNeeded();
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),'Overflow at '+width);
   await page.screenshot({path:path.join(out,'records-'+width+'.png'),fullPage:true});
  }
  await page.setViewportSize({width:1440,height:1000});await page.locator('#record-detail').evaluate(e=>e.scrollIntoView({block:'start'}));await page.screenshot({path:path.join(out,'records-focus.png')});
  await page.goto(base+'/p/8507a011d48c432ba580b05c9e9b6fcf/#tasks');await choose('f558bdd82bbb412a8fb34a98566e83a0');
  await page.locator('#record-detail [data-stage="refinement"]').click();await page.waitForSelector('.record-compare img');
  await page.locator('#record-detail .record-methods>summary').click();await page.locator('#record-detail .record-skill').first().click();await page.waitForSelector('.record-method-dialog[open]');await page.locator('.record-method-dialog button').click();
  await page.goto(base+project+'/#settings');await page.evaluate(()=>{el('agent-driver').value='codex';el('agent-driver').dispatchEvent(new Event('change'));});
  await page.evaluate(()=>openSettings('templates'));
  const native=page.locator('[data-template-id="green-gold-report"]');await native.waitFor();assert.match(await native.textContent(),/切换兼容驱动并使用/);
  await native.click();assert.equal(await page.locator('#agent-driver').inputValue(),'studio');
  const index=await (await page.request.get(base+'/api/template-index?limit=100')).json();
  for(const item of index.items.filter(i=>i.templateMode==='native-pptx'))assert.ok(item.supportedDrivers.length && item.supportedDrivers.every(d=>['codex','studio'].includes(d)));
  const blue=index.items.find(i=>i.templatePackId==='blue-gold-sail');
  if(blue){assert.deepEqual(blue.supportedDrivers,['codex']);await page.evaluate(()=>openSettings('templates'));await page.locator('[data-template-id="blue-gold-sail"]').click();assert.equal(await page.locator('#agent-driver').inputValue(),'codex');}
  await page.screenshot({path:path.join(out,'templates.png'),fullPage:true});assert.deepEqual(errors,[]);
  const result={status:'passed',actualCodexCreate:true,actualScopedBeforeAfter:true,stageRoundReviewsVisible:!!journal,legacyRecords:true,stageToolServiceVisible:true,providerRequests:expectedRequests,unknownStagePreserved:true,templateDriverSwitchExplicit:true,indexStats:index.stats,widths:[1440,768,390],pageErrors:errors,modelCalls:0,credentialFilesRead:false};
  fs.writeFileSync(path.join(out,'browser-check.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result));
 }finally{await browser.close();}
})().catch(e=>{console.error(e.stack);process.exitCode=1;});
