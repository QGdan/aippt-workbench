// Read-only UI checks over real saved labels; no credential access or model calls.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{chromium}=require('../app/node_modules/playwright');
(async()=>{
 const out=path.resolve('experiments/iteration-18-20261202');fs.mkdirSync(out,{recursive:true});
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'}),page=await browser.newPage(),errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 try{
  await page.setViewportSize({width:1440,height:1000});await page.goto('http://127.0.0.1:8080/#settings/template-index');
  await page.locator('.external-template-entry').first().waitFor();await page.waitForFunction(()=>[...document.querySelectorAll('.external-template-open img')].every(i=>i.complete&&i.naturalWidth));
  assert.ok(await page.locator('.external-template-entry').count()>=3);await page.screenshot({path:path.join(out,'external-index-desktop.png'),fullPage:true});
  await page.locator('.external-template-open').first().click();await page.waitForFunction(()=>document.querySelector('#external-template-preview-image').naturalWidth>0);assert.equal(await page.locator('#external-template-preview-dialog').evaluate(e=>e.open),true);await page.keyboard.press('Escape');assert.equal(await page.locator('#external-template-preview-dialog').evaluate(e=>e.open),false);
  const tag=await page.locator('.external-template-tags button').first().textContent();await page.locator('#external-template-search').fill(tag);await page.waitForTimeout(500);await page.waitForFunction(()=>document.querySelector('#external-template-status').textContent.includes('/'));
  assert.ok(await page.locator('.external-template-entry').count()>0);await page.locator('#external-template-search').fill('不存在的合成检索词');await page.waitForFunction(()=>document.querySelector('#external-template-list').textContent.includes('没有匹配结果'));
  await page.locator('#external-template-search').fill('');await page.locator('.external-template-entry').first().waitFor();await page.setViewportSize({width:390,height:844});await page.screenshot({path:path.join(out,'external-index-mobile.png'),fullPage:true});
  const noOverflow=await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1);assert.ok(noOverflow);assert.deepEqual(errors,[]);
  const result={status:'passed',desktop:true,mobile:true,searchByVisualLabel:true,emptyState:true,previewDialogKeyboard:true,noHorizontalOverflow:true,modelCalls:false,pageErrors:errors};fs.writeFileSync(path.join(out,'browser-check.json'),JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify(result));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
