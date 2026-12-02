const fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const cfg=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const {chromium}=cfg.nodeModules?require(path.join(cfg.nodeModules,'playwright')):require('playwright');
(async()=>{const browser=await chromium.launch({executablePath:cfg.edge,headless:true});try{
 const page=await browser.newPage({viewport:{width:1660,height:1100}});await page.goto(pathToFileURL(cfg.input).href);await page.evaluate(()=>document.fonts.ready);await page.locator('.stage').first().waitFor();fs.mkdirSync(cfg.output,{recursive:true});
 for(let i=0;i<await page.locator('.stage').count();i++)await page.locator('.stage').nth(i).screenshot({path:path.join(cfg.output,`slide-${String(i+1).padStart(3,'0')}.png`)});
}finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});
