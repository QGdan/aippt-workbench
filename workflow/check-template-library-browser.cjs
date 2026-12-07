// Default: read-only 8080 checks. --local: isolated synthetic API data, no workbench or model calls.
const fs=require('node:fs'),path=require('node:path'),http=require('node:http'),assert=require('node:assert/strict');
const {chromium}=require('../app/node_modules/playwright');

async function localPreview(){
 const {defaultWorkflow}=require('./development-workflow.json');
 const root=path.resolve(__dirname,'../app/web'),pixel=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=','base64');
 const template=(id,sourceKind,ready)=>({id,title:id,description:'原生模板或外部参考',kind:'design',mode:sourceKind.startsWith('native')?'native-pptx':'design',sourceKind,productionReady:ready,supportedDrivers:ready?['codex']:[],pages:1,categories:['研究'],cover:'/fixture.png',overview:'/fixture.png',download:'/fixture.pptx',slides:[{title:'封面',image:'/fixture.png'}]});
 const data={
  '/api/state':{token:'local-check',brief:{purpose:'前端检查',audience:'相关听众',durationMinutes:5,scene:'report'},model:{ready:false,protocol:'responses',model:'local-check',endpoint:'https://example.invalid/v1',host:'example.invalid'},imageModel:{enabled:false},appearance:{theme:'light',accent:'blue'},deck:{revision:1,canvas:{widthPt:960,heightPt:540},slides:[{slideId:'check-page',headline:'前端检查',elements:[],notes:''}]},sources:[],workflowRef:defaultWorkflow,creationRoutes:[{id:'auto',title:'按所选模板匹配',available:true},{id:'template-fill',title:'原生模板内容适配',available:true},{id:'svg-native',title:'SVG 原生制作',available:true},{id:'image-slide',title:'整页图像',available:false}]},
  '/api/projects':[{url:'/',name:'本地检查'}],'/api/outline':{draft:null},'/api/agent/runs':[],
  '/api/template-library':{templates:[template('native-check','native-adapted',true),template('reference-check','native-legacy',false),template('retired-svg','builtin-svg',true),{...template('legacy-layout','legacy-layout',false),kind:'layout'}]},
  '/api/design-library':{paletteProfiles:[{id:'content-blue',title:'内容蓝',guidance:'适合研究与技术汇报，以蓝色强调本页结论。',roles:{paper:'#F7F8FA',ink:'#17212F',muted:'#526173',accent:'#245D99',onAccent:'#FFFFFF'}},{id:'warm-paper',title:'暖纸',guidance:['适合人文叙事','用暖纸底承载深色正文'],roles:{paper:'#FAF6F0',ink:'#302925',accent:'#A13E2B'}}],compositionStyles:['auto','template','editorial','swiss'].map((id,i)=>({id,title:['自动','模板原色','编辑叙事','瑞士网格'][i],description:'根据内容组织信息。',rules:['根据内容与素材选择布局。']}))},
  '/api/agent/workflows':{workflows:[{ref:defaultWorkflow,title:'当前制作流程',stages:[]}]},
  '/api/template-index':{items:[],total:0,stats:{total:0,tagged:0,uniquePreviews:0}}
 };
 const server=http.createServer((req,res)=>{
  const name=new URL(req.url,'http://localhost').pathname;
  if(req.method!=='GET'){res.writeHead(405);return res.end();}
  if(Object.hasOwn(data,name)){res.setHeader('Content-Type','application/json');return res.end(JSON.stringify(data[name]));}
  if(name==='/fixture.png'){res.setHeader('Content-Type','image/png');return res.end(pixel);}
  const file=path.resolve(root,'.'+(name==='/'?'/index.html':name));
  if(!file.startsWith(root+path.sep)||!fs.existsSync(file)||!fs.statSync(file).isFile()){res.writeHead(404);return res.end();}
  res.setHeader('Content-Type',({'.html':'text/html; charset=utf-8','.js':'text/javascript; charset=utf-8','.css':'text/css; charset=utf-8'})[path.extname(file)]||'application/octet-stream');res.end(fs.readFileSync(file));
 });
 await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
 return {server,base:'http://127.0.0.1:'+server.address().port,data};
}

(async()=>{
 const local=process.argv.includes('--local')?await localPreview():null;
 const args=process.argv.slice(2).filter(arg=>arg!=='--local'),base=(local?.base||args[0]||'http://127.0.0.1:8080').replace(/\/$/,'');
 const url=new URL(base);assert.ok(['localhost','127.0.0.1'].includes(url.hostname));
 let browser;
 try{browser=await chromium.launch({executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',headless:true});}
 catch(error){if(local)await new Promise(resolve=>local.server.close(resolve));throw error;}
 const page=await browser.newPage({viewport:{width:1440,height:1000},reducedMotion:'reduce'}),errors=[],writes=[],external=[];
 page.on('pageerror',error=>errors.push(error.message));
 await page.route('**/*',route=>{const request=route.request(),target=new URL(request.url());if(target.origin!==url.origin){external.push(target.origin);return route.abort();}if(request.method()!=='GET'){writes.push(request.method()+' '+target.pathname);return route.abort();}return route.continue();});
 await page.addInitScript(()=>{if(!sessionStorage.getItem('palette-check-seeded')){localStorage.setItem('ppt-template:'+location.pathname.replace(/\/$/,''),'retired-svg');localStorage.setItem('ppt-composition:'+location.pathname.replace(/\/$/,''),'obsolete');localStorage.setItem('ppt-route:'+location.pathname.replace(/\/$/,''),'template-fill');localStorage.setItem('unrelated-preference','keep');sessionStorage.setItem('palette-check-seeded','true');}});
 try{
  await page.goto(base+'/#settings/design');
  await page.locator('.palette-profile').first().waitFor();
  await page.waitForFunction(()=>document.querySelector('#template-preference').textContent.includes('按内容配色与自由构图'));
  const design=await page.request.get(base+'/api/design-library');assert.ok(design.ok());const api=await design.json();assert.ok(api.paletteProfiles.length);
  assert.equal(await page.locator('.palette-profile').count(),api.paletteProfiles.length);
  for(const profile of api.paletteProfiles){
   const card=page.locator('.palette-profile').filter({has:page.getByRole('heading',{name:profile.title,exact:true})});
   assert.equal(await card.count(),1);assert.ok((await card.locator('.palette-guidance').textContent()).length>0);
   const colors=Object.values(profile.roles).filter(value=>typeof value==='string'&&/^#?[0-9a-f]{6}$/i.test(value));
   assert.equal(await card.locator('.palette-role').count(),colors.length);
   for(const role of ['paper','ink','muted','accent'].filter(role=>profile.roles[role]))assert.ok((await card.textContent()).includes({paper:'页面底色',ink:'正文与标题',muted:'次级说明',accent:'局部强调'}[role]));
   assert.ok(await card.locator('.palette-swatch').first().evaluate(node=>getComputedStyle(node).backgroundColor!=='rgba(0, 0, 0, 0)'));
  }
  assert.equal(await page.locator('#design-library a, #design-library img, .design-samples, .design-resource').count(),0);
  assert.deepEqual(await page.locator('[name="composition-style"]').evaluateAll(nodes=>nodes.map(node=>node.value)),['auto','template','editorial','swiss']);
  assert.deepEqual(await page.evaluate(()=>({template:currentTemplate(),composition:currentComposition(),templateCache:localStorage.getItem('ppt-template:'+prefix),compositionCache:localStorage.getItem('ppt-composition:'+prefix),routeCache:localStorage.getItem('ppt-route:'+prefix),other:localStorage.getItem('unrelated-preference')})),{template:'auto',composition:'auto',templateCache:null,compositionCache:null,routeCache:null,other:'keep'});
  for(const id of ['template','editorial','swiss','auto']){await page.locator('[name="composition-style"][value="'+id+'"]').check();assert.equal(await page.evaluate(()=>currentComposition()),id);}
  await page.locator('[name="composition-style"][value="swiss"]').check();await page.reload();await page.locator('[name="composition-style"][value="swiss"]:checked').waitFor();
  await page.locator('[name="composition-style"][value="auto"]').check();
  await page.locator('[data-setting="templates"]').click();await page.waitForFunction(()=>document.querySelector('#template-status').textContent.includes('自由构图'));
  assert.equal(await page.locator('[data-template-filter="builtin-svg"], .template-entry[data-source-kind="builtin-svg"], .template-entry[data-source-kind="legacy-layout"]').count(),0);
  const select=page.locator('.template-entry[data-production-ready="true"] [data-template-id]').first(),hasNative=await select.count();
  if(hasNative){await select.click();assert.notEqual(await page.evaluate(()=>currentTemplate()),'auto');await page.reload();await page.waitForFunction(()=>currentTemplate()!=='auto');await page.locator('#template-auto').click();}
  await page.locator('[data-template-filter="reference"]').click();assert.equal(await page.locator('.template-entry[data-production-ready="true"]:visible').count(),0);
  await page.locator('[data-template-filter="all"]').click();await page.locator('#template-search').fill('不存在的模板检索词');assert.equal(await page.locator('.template-entry:visible').count(),0);await page.locator('#template-search').fill('');
  if(local){
   await select.click();local.data['/api/template-library'].templates=[];await page.locator('#template-refresh').click();await page.waitForFunction(()=>currentTemplate()==='auto');
   assert.equal(await page.locator('#creation-route').inputValue(),'auto');
   // Only the synthetic server receives this fault; the UI must recover without losing composition choices.
   local.data['/api/design-library']={compositionStyles:api.compositionStyles};await page.locator('[data-setting="design"]').click();await page.reload();await page.locator('.palette-library').waitFor();assert.ok((await page.locator('.palette-library').textContent()).includes('暂无色板'));
   local.data['/api/design-library']=api;
  }
  for(const setting of ['main','image','appearance','skills','template-index','design']){await page.locator('[data-setting="'+setting+'"]').click();assert.ok(await page.locator('[data-settings-panel="'+setting+'"]').isVisible());}
  assert.equal(await page.locator('#model-key').getAttribute('type'),'password');assert.equal(await page.locator('#image-key').getAttribute('type'),'password');assert.ok(await page.locator('#ui-theme').isEnabled());assert.ok(await page.locator('#model-protocol').isEnabled());
  const viewport=[];
  for(const width of [1440,390]){await page.setViewportSize({width,height:1000});await page.locator('[data-setting="design"]').click();const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1);assert.equal(overflow,false);viewport.push({width,noHorizontalOverflow:true});}
  // Capture one page's creation parameters in the browser; submit is replaced before any request can leave.
  await page.evaluate(()=>{
   window.paletteCheckSubmissions=[];submit=async(action,body)=>{window.paletteCheckSubmissions.push({action,body:JSON.parse(body)});return null;};
   state.model.ready=true;outlineDraft={revision:1,outline:{brief:state.brief,pages:[{slideId:'check-page',title:'前端检查'}]}};outlineDirty=false;
   activateView('outline');outlineControls();
  });
  // loadOutlineView is asynchronous on activation; seed after its read completes.
  await page.waitForLoadState('networkidle');
  await page.evaluate(()=>{outlineDraft={revision:1,outline:{brief:state.brief,pages:[{slideId:'check-page',title:'前端检查'}]}};outlineDirty=false;outlineControls();});
  await page.locator('#compose-outline').click();await page.waitForFunction(()=>window.paletteCheckSubmissions.length===1);
  const submitted=await page.evaluate(()=>window.paletteCheckSubmissions[0]);assert.equal(submitted.action,'agent');assert.equal(submitted.body.templateId,'auto');assert.equal(submitted.body.compositionStyle,'auto');assert.equal(submitted.body.route,'auto');assert.ok(submitted.body.goal.includes('按内容配色与自由构图'));
  assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);assert.deepEqual(external,[]);
  console.log(JSON.stringify({status:'passed',entry:base,acceptance:local?'synthetic_local_preview':url.port==='8080'?'main_workbench':'preview_only',paletteProfiles:api.paletteProfiles.length,compositionChoices:4,obsoletePreferences:'cleared to auto',nativeSelection:hasNative?'verified with reload':'not present',settingsPanels:7,creationParameters:'captured without submission',viewport,browserErrors:errors,writeRequests:writes,externalRequests:external,modelCalls:0}));
 }finally{await browser.close();if(local)await new Promise(resolve=>local.server.close(resolve));}
})().catch(error=>{console.error(error);process.exitCode=1;});
