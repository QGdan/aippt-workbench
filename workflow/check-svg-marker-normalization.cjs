// Render a versioned synthetic SVG and the real host normalization; no model or Office.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{execFileSync}=require('node:child_process'),{chromium}=require('../app/node_modules/playwright');
(async()=>{
 const root=path.resolve(__dirname,'..'),fixture=path.resolve(process.argv[2]||path.join(root,'workflow/fixtures/svg-marker/before.svg'));
 const before=fs.readFileSync(fixture,'utf8');
 const code='import sys;sys.path.insert(0,sys.argv[1]);from pptflow.agent.native_workspace import xml,expand_group_markers;from lxml import etree;r=xml(sys.stdin.read());expand_group_markers(r);sys.stdout.write(etree.tostring(r,encoding="unicode"))';
 const after=execFileSync(process.env.PYTHON||'python',['-B','-X','utf8','-c',code,path.join(root,'app/src')],{input:before,encoding:'utf8'});
 const options=process.env.PPT_BROWSER_PATH?{executablePath:process.env.PPT_BROWSER_PATH}:process.platform==='win32'?{channel:'msedge'}:{};
 const browser=await chromium.launch(options);
 try{const page=await browser.newPage({viewport:{width:640,height:360},deviceScaleFactor:1});const images=[];
  for(const svg of [before,after]){await page.setContent(svg);await page.evaluate(()=>document.fonts.ready);images.push(await page.locator('svg').first().screenshot());}
  assert.ok(images[0].equals(images[1]),'Normalization changed actual browser pixels');console.log(JSON.stringify({status:'passed',sameActualSvgPixels:true,fixture:path.basename(fixture),modelCalls:0,officeCalls:0}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e.stack);process.exitCode=1;});
