// UI validation only: never reads credentials or invokes the production model.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{chromium}=require('../app/node_modules/playwright');
(async()=>{
 const out=path.resolve('experiments/template-gallery-20261201');fs.mkdirSync(out,{recursive:true});
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'}),page=await browser.newPage(),errors=[];
 page.on('pageerror',e=>errors.push(e.message));let original,projectOriginal;
 const loaded=()=>page.waitForFunction(()=>{const i=document.querySelector('#template-preview-image');return i.complete&&i.naturalWidth>0;});
 try{
  await page.goto('http://127.0.0.1:8080/#settings/templates');await page.locator('.template-entry').last().waitFor();original=await page.evaluate(()=>currentTemplate());
  const catalog=await(await page.request.get('http://127.0.0.1:8080/api/template-library')).json();
  assert.equal(await page.locator('.template-entry').count(),catalog.templates.length);
  for(const template of catalog.templates){assert.equal(template.slides.length,template.pages);
   for(const slide of template.slides){const r=await page.request.get('http://127.0.0.1:8080'+slide.image);assert.equal(r.status(),200);assert.ok(r.headers()['content-type'].startsWith('image/jpeg'));assert.ok((await r.body()).length>1000);}
   const download=await page.request.get('http://127.0.0.1:8080'+template.download);assert.equal(download.status(),200);assert.ok(download.headers()['content-disposition'].includes('.pptx'));
  }
  await page.locator('[data-template-filter=design]').click();assert.equal(await page.locator('.template-entry:visible').count(),4);
  await page.locator('#template-search').fill('研究');assert.equal(await page.locator('.template-entry:visible').count(),1);
  await page.locator('.template-entry:visible .template-cover').click();await loaded();assert.match(await page.locator('#template-preview-title').textContent(),/研究答辩/);
  await page.locator('#template-preview-use').click();assert.equal(await page.evaluate(()=>currentTemplate()),'research-defense');
  await page.locator('#template-search').fill('');await page.locator('[data-template-filter=layout]').click();assert.equal(await page.locator('.template-entry:visible').count(),2);
  await page.locator('[data-template-filter=all]').click();
  const checks=[];
  for(const width of [1440,1024,768,390]){
   await page.setViewportSize({width,height:1000});await page.waitForTimeout(250);await page.locator('.template-cover').last().click();await loaded();
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   assert.ok(await page.locator('#template-preview-dialog').evaluate(e=>e.scrollWidth<=e.clientWidth+1));
   await page.locator('#template-preview-next').click();await loaded();assert.match(await page.locator('#template-preview-count').textContent(),/^02/);
   await page.locator('#template-preview-single').focus();await page.keyboard.press('ArrowRight');assert.match(await page.locator('#template-preview-count').textContent(),/^03/);
   await page.locator('#template-preview-overview').click();await loaded();assert.equal(await page.locator('#template-preview-next').isDisabled(),true);
   if(width===1440||width===390)await page.screenshot({path:path.join(out,'template-overview-'+width+'.png')});
   await page.locator('#template-preview-pages button').last().click();await loaded();assert.match(await page.locator('#template-preview-count').textContent(),/^10/);
   if(width===1440||width===390)await page.screenshot({path:path.join(out,'template-page-'+width+'.png')});
   await page.keyboard.press('Escape');assert.equal(await page.locator('#template-preview-dialog').isVisible(),false);
   assert.equal(await page.locator('.template-cover').last().evaluate(e=>e===document.activeElement),true);
   checks.push({width,noOverflow:true,overview:true,pageNavigation:true,escapeReturnsFocus:true});
  }
  await page.locator('.template-cover').last().click();await page.locator('#template-preview-use').click();assert.equal(await page.evaluate(()=>currentTemplate()),'editorial_bleed');
  await page.reload();await page.locator('.template-entry').last().waitFor();assert.match(await page.locator('#template-preference').textContent(),/图文叙事/);
  await page.waitForFunction(()=>[...document.querySelectorAll('.template-cover img')].every(i=>i.complete&&i.naturalWidth));
  await page.setViewportSize({width:1440,height:1000});await page.waitForTimeout(300);await page.screenshot({path:path.join(out,'template-library-desktop.png'),fullPage:true});
  await page.setViewportSize({width:390,height:844});await page.screenshot({path:path.join(out,'template-library-mobile.png'),fullPage:true});
  await page.locator('.template-return').click();assert.match(await page.locator('#outline-template-name').textContent(),/图文叙事/);
  await page.locator('#outline-template-browse').click();await page.locator('#template-auto').click();assert.equal(await page.evaluate(()=>currentTemplate()),'auto');
  await page.evaluate(value=>chooseTemplate(value),original);
  // Inspect the outgoing UI request, then abort it before the workbench receives a job.
  const project='http://127.0.0.1:8080/p/1e7dcab0de8c4f6ebd0953dc72466b96/';
  await page.goto(project+'#outline');await page.locator('#compose-outline:not([disabled])').waitFor();projectOriginal=await page.evaluate(()=>currentTemplate());
  await page.evaluate(()=>chooseTemplate('research-defense'));assert.equal(await page.locator('.design-picker').evaluate(e=>e.hidden),true);let captured;
  await page.route('**/api/agent',route=>{captured=route.request().postDataJSON();return route.abort('aborted');});
  const sent=page.waitForRequest(r=>r.url()===project+'api/agent');await page.locator('#compose-outline').click();await sent;assert.equal(captured.templateId,'research-defense');
  await page.unroute('**/api/agent');await page.evaluate(value=>chooseTemplate(value),projectOriginal);
  assert.deepEqual(errors,[]);
  const result={status:'passed',version:'1.7.0',templates:catalog.templates.length,previewPages:catalog.templates.reduce((n,t)=>n+t.pages,0),checks,allPageImagesServed:true,selectionPersisted:true,downloadsAvailable:true,outlineRequestTemplateId:'research-defense',businessModelInvoked:false,jobSubmissionAbortedBeforeServer:true,browserErrors:errors};
  fs.writeFileSync(path.join(out,'browser-check.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result));
 }finally{
  if(original!==undefined&&page.url().startsWith('http://127.0.0.1:8080/')&&!page.url().includes('/p/'))await page.evaluate(value=>chooseTemplate(value),original).catch(()=>{});
  if(projectOriginal!==undefined&&page.url().includes('/p/'))await page.evaluate(value=>chooseTemplate(value),projectOriginal).catch(()=>{});
  await browser.close();
 }
})().catch(e=>{console.error(e);process.exit(1)});
