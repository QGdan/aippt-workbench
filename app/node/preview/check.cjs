// Exercise the delivered offline page using the project's pinned Playwright + Edge runtime.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict'),{pathToFileURL}=require('node:url'),{createHash}=require('node:crypto');
const cfg=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const {chromium}=cfg.nodeModules?require(path.join(cfg.nodeModules,'playwright')):require('playwright');
(async()=>{
  const browser=await chromium.launch({executablePath:cfg.edge,headless:true});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:1000}}),errors=[],requests=[];
    const settled=()=>page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
    page.on('pageerror',e=>errors.push(e.message));
    page.on('request',r=>{if(!r.url().startsWith('file:')&&!r.url().startsWith('data:'))requests.push(r.url());});
    await page.goto(pathToFileURL(cfg.html).href);await page.waitForFunction(()=>window.previewReady===true);
    await page.evaluate(()=>window.measurePreview());
    const desktop=await page.evaluate(()=>window.previewMeasurements);
    const broken=await page.locator('img').evaluateAll(items=>items.filter(i=>!i.complete||!i.naturalWidth).map(i=>i.alt));
    assert.deepEqual(broken,[],'Broken preview images');
    const expected=JSON.parse(fs.readFileSync(cfg.spec,'utf8'));
    const actual=await page.locator('.sheet').evaluateAll(items=>items.map(s=>({slideId:s.dataset.slide,elements:[...s.querySelectorAll('[data-element]')].map(e=>({id:e.dataset.element,type:e.dataset.type}))})));
    assert.deepEqual(actual,expected.deck.slides.map(s=>({slideId:s.slideId,elements:s.elements.map(e=>({id:e.id,type:e.type}))})),'Preview objects differ from frozen DeckSpec');
    const geometry=await page.locator('.sheet').evaluateAll(items=>items.map(sheet=>({slideId:sheet.dataset.slide,objects:[...sheet.querySelectorAll('[data-element]')].map(e=>({id:e.dataset.element,box:{x:parseFloat(e.style.left),y:parseFloat(e.style.top),w:parseFloat(e.style.width),h:parseFloat(e.style.height)}}))})));
    for(const slide of expected.deck.slides)for(const e of slide.elements){if(!e.boxPt)continue;const found=geometry.find(s=>s.slideId===slide.slideId).objects.find(o=>o.id===e.id);for(const k of ['x','y','w','h'])assert(Math.abs(found.box[k]-e.boxPt[k])<.001,`${slide.slideId}/${e.id}: ${k} differs from DeckSpec`);}
    fs.mkdirSync(cfg.output,{recursive:true});
    for(let i=0;i<actual.length;i++)await page.locator('.stage').nth(i).screenshot({path:path.join(cfg.output,`browser-${String(i+1).padStart(3,'0')}.png`)});
    if(actual.length>2){
      await page.locator('#pages').selectOption('1');await page.locator('#pages').blur();
      await page.keyboard.press('ArrowRight');await settled();assert.equal(await page.locator('#pages').inputValue(),'2');
      await page.locator('#prev').click();await settled();assert.equal(await page.locator('#pages').inputValue(),'1');
    }
    await page.setViewportSize({width:390,height:844});
    await page.waitForFunction(()=>Math.abs(document.querySelector('.stage').getBoundingClientRect().height/document.querySelector('.stage').getBoundingClientRect().width-540/960)<.001);
    const mobile=await page.evaluate(()=>({measurements:window.measurePreview(),width:innerWidth,scrollWidth:document.documentElement.scrollWidth}));
    assert(mobile.scrollWidth<=mobile.width,'Mobile document scrolls horizontally');
    await page.locator('#pages').selectOption(String(actual.length-1));await settled();assert.equal(await page.locator('#pages').inputValue(),String(actual.length-1));
    await page.locator('#pages').selectOption('0');await settled();assert.equal(await page.locator('#pages').inputValue(),'0');
    await page.screenshot({path:path.join(cfg.output,'browser-mobile.png')});
    assert.deepEqual(errors,[]);assert.deepEqual(requests,[],'Offline preview requested network content');
    const digest=p=>createHash('sha256').update(fs.readFileSync(p)).digest('hex');
    const report={status:'passed',htmlSha256:digest(cfg.html),specSha256:digest(cfg.spec),checkerSha256:digest(__filename),browser:await browser.version(),slides:actual.length,desktop,mobile,brokenImages:broken,pageErrors:errors,networkRequests:requests,checks:['frozen object IDs, coordinates and order','images decoded','keyboard, selector and button navigation','mobile aspect ratio and horizontal bounds']};
    const overflow=[...desktop,...mobile.measurements].filter(t=>t.overflow);
    if(overflow.length)report.status='needs_layout_fix';
    fs.writeFileSync(path.join(cfg.output,'browser-check.json'),JSON.stringify(report,null,2));
    console.log(JSON.stringify({status:report.status,slides:actual.length,textMeasurements:desktop.length,overflow}));
    if(overflow.length)process.exitCode=1;
  }finally{await browser.close();}
})().catch(e=>{console.error(e.stack);process.exitCode=1;});
