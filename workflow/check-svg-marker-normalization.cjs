// Compare the actual SVG before/after host normalization; no model or Office call.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{chromium}=require('../app/node_modules/playwright');
(async()=>{
 const folder=path.resolve(process.argv[2]||'experiments/marker-normalization-20261203');
 const browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{
  const page=await browser.newPage({viewport:{width:1280,height:720},deviceScaleFactor:1}),images=[];
  for(const name of ['before','after']){
   await page.setContent(fs.readFileSync(path.join(folder,name+'.svg'),'utf8'));await page.evaluate(()=>document.fonts.ready);
   images.push(await page.locator('svg').first().screenshot({path:path.join(folder,name+'.png')}));
  }
  assert.ok(images[0].equals(images[1]),'Normalization changed actual browser pixels');
  const result={status:'passed',sameActualSvgPixels:true,modelCalls:0,officeCalls:0};fs.writeFileSync(path.join(folder,'pixel-check.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result));
 }finally{await browser.close();}
})().catch(e=>{console.error(e.stack);process.exitCode=1;});
