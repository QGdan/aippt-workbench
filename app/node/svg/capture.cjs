const fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url');
const cfg=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const {chromium}=cfg.nodeModules?require(path.join(cfg.nodeModules,'playwright')):require('playwright');
(async()=>{const b=await chromium.launch({executablePath:cfg.edge,headless:true});try{
const p=await b.newPage({viewport:{width:1280,height:720},deviceScaleFactor:1,javaScriptEnabled:false});
await p.route('**/*',route=>route.request().url()===pathToFileURL(cfg.source).href||route.request().url().startsWith('data:')?route.continue():route.abort());
await p.goto(pathToFileURL(cfg.source).href);await p.evaluate(()=>document.fonts.ready);
await p.screenshot({path:cfg.destination});
}finally{await b.close()}})().catch(e=>{console.error(e);process.exitCode=1;});
