// Real validation uses only the running workbench and its in-memory connections.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
(async()=>{
 const origin='http://127.0.0.1:8080',out=path.resolve('experiments/themed-studio-20261201');fs.mkdirSync(out,{recursive:true});
 const journal=path.join(out,'journal.json'),j=fs.existsSync(journal)?JSON.parse(fs.readFileSync(journal)):{};const save=()=>fs.writeFileSync(journal,JSON.stringify(j,null,2));
 const get=async url=>{const r=await fetch(url);assert.ok(r.ok,await r.clone().text());return r.json();};
 const post=async(url,body,token,headers={})=>{const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json','X-Pptflow':'workbench',...(token?{'X-Project-Token':token}:{}),...headers},body:Buffer.isBuffer(body)?body:JSON.stringify(body)});assert.ok(r.ok,await r.clone().text());return r.json();};
 const wait=async id=>{for(let i=0;i<7200;i++){const task=await get(j.url+'api/agent/runs/'+id);if(task.status!=='running'){assert.equal(task.status,'completed',JSON.stringify({status:task.status,message:task.message,stage:task.stage}));return task;}await new Promise(r=>setTimeout(r,1000));}throw Error('Task remains saved and running');};
 const action=async(key,route,body,headers={})=>{if(!j[key]){const s=await get(j.url+'api/state');j[key]=(await post(j.url+'api/'+route,body,s.token,headers)).id;save();console.log(JSON.stringify({stage:key,jobId:j[key]}));}return wait(j[key]);};
 const settings=await get(origin+'/api/settings');assert.ok(settings.mainModel.ready&&settings.imageModel.ready,'Configure both models in the workbench');
 if(!j.url){j.url=origin+(await post(origin+'/api/new-project',{title:'研究答辩模板主题链路验证'})).url;save();}
 const csv='季度,收入(万元),目标(万元),报告期\nQ1,32,40,2026\nQ2,51,50,2026\nQ3,68,65,2026\nQ4,87,80,2026\n';
 await action('upload','upload',Buffer.from(csv),{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent('合成主题验证.csv'),'X-Source-ID':'theme_demo','X-Source-Origin':encodeURIComponent('合成演示数据，仅验证主题与工具链，不代表真实经营或研究结果')});
 const brief={scene:'research',audience:'项目评审团队',durationMinutes:3,language:'zh-CN',targetSoftware:'PowerPoint',purpose:'阅读路径研究方案（演示）'};
 await action('outline','outline-create',{brief,pageCount:4,outlineRevision:0,instruction:'严格四页：1.阅读路径研究方案（演示封面）；2.研究设计与解释边界（区分材料、任务与观察，尚无真实实验结论）；3.季度示例数据对比（上传CSV的原生图表）；4.示例数据与口径（原生表格）。CSV仅作为数据工具演示，与研究结论无因果联系。保留合成数据限定、单位、报告期和讲稿。'});
 const draft=(await get(j.url+'api/outline')).draft;
 await action('composeNative','agent',{goal:'按已保存四页大纲制作，使用research-defense设计包并继承其母版、墨绿/琥珀主题与标题/正文字体。封面选cover；第二页使用该包blank布局，自由编排研究设计：当前项目已有真实生图模型生成的阅读路径概念图，请复用已登记的这张无文字插图，不重新生成同类图片，配合原生文字和图形解释材料、任务、观察之间的关系，不把插图当实验事实；第三页选chart并调用绑定CSV的原生柱形图；第四页选table并调用绑定CSV的原生表格。实际标题以大纲为准，保持所有数量、单位、报告期、合成演示限定与讲稿。查看整稿和实际页图，针对性精修后复查。',mode:'create',automatic:true,workflowRef:'presentation@14',templateId:'research-defense',outlineRevision:draft.revision,brief,maxTurns:12,maxModelRequests:32});
 const initialState=await get(j.url+'api/state'),initialTrace=await get(j.url+'api/agent/runs/'+j.composeNative+'/trace');
 assert.equal(initialTrace.polish.templatePackage.id,'research-defense');
 const projectRoot=path.resolve('aippt-projects',new URL(j.url).pathname.split('/')[2]);
 const mainProject=path.join(projectRoot,'ai-runs',j.composeNative,'upstream-studio');
 const mainReport=JSON.parse(fs.readFileSync(path.join(mainProject,'quality/polish-report.json')));
 const revised=fs.readdirSync(mainProject).filter(n=>/^round-/.test(n)&&fs.existsSync(path.join(mainProject,n,'revised/svg_output'))).sort();
 const sourceBefore={project:path.relative(projectRoot,revised.length?path.join(mainProject,revised.at(-1),'revised'):path.join(mainProject,'initial')),templatePack:mainReport.templatePackage};
 const mainSpec=JSON.parse(fs.readFileSync(path.join(projectRoot,'builds',mainReport.buildId,'project.json')));
 const crypto=require('node:crypto'),fileHash=file=>crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
 const untouched=[1,3,4].map(i=>[i,fileHash(path.join(projectRoot,sourceBefore.project,'svg_output',String(i).padStart(3,'0')+'.svg'))]);
 await action('refineNative','agent',{goal:'仅检查并精修第2页，使用build_preview读取当前冻结的research-defense模板包，查看实际页图，核对标题为SimSun、正文为DengXian，以及插图和原生说明的阅读层级。如果已经符合，不作无必要修改。其他页、事实、讲稿和数据保持。不要重复生成图片。',mode:'improve',automatic:true,workflowRef:'presentation@14',reviewSlides:['slide-02'],maxTurns:8,maxModelRequests:16});
 const state=await get(j.url+'api/state'),trace=await get(j.url+'api/agent/runs/'+j.refineNative+'/trace');
 const sourceAfter=JSON.parse(fs.readFileSync(path.join(projectRoot,'upstream-authoring/current.json')));
 assert.equal(sourceAfter.templatePack.resourceHash,sourceBefore.templatePack.resourceHash);
 for(const [i,hash]of untouched)assert.equal(fileHash(path.join(projectRoot,sourceAfter.project,'svg_output',String(i).padStart(3,'0')+'.svg')),hash);
 assert.deepEqual(state.deck.slides.map(p=>p.notes),mainSpec.deck.slides.map(p=>p.notes));
 assert.ok(state.build.current);assert.equal(state.deck.slides.length,4);assert.equal(trace.polish.templatePackage.id,'research-defense');assert.equal(trace.polish.renderer,'Microsoft PowerPoint');
 for(const ext of ['pptx','pdf']){const r=await fetch(j.url+'artifacts/'+state.build.id+'/deck.'+ext);assert.ok(r.ok);fs.writeFileSync(path.join(out,'final.'+ext),Buffer.from(await r.arrayBuffer()));}
 const result={status:'passed',version:'1.7.0',url:j.url,workflow:state.workflowRef,model:state.model.model,imageModel:state.imageModel.model,realConfiguredModels:true,syntheticBusinessData:true,pages:4,renderer:trace.polish.renderer,templatePackage:trace.polish.templatePackage,wholeDeckReviewedPages:initialTrace.polish.reviewedPages,finalScopeReviewedPages:trace.polish.reviewedPages,nonTargetSourcePagesUnchanged:true,notesUnchanged:true,templateResourceReused:true,initialAttempt:j.compose,compositionAttempt:j.composeNative,priorComposition:j.composeFinal,priorRefinement:j.refine,repairedPages:trace.polishTotals.repairedPages,remainingIssues:trace.polish.remainingIssues.length,buildId:state.build.id};
 fs.writeFileSync(path.join(out,'result.json'),JSON.stringify(result,null,2));console.log(JSON.stringify(result));
})().catch(error=>{console.error(error);process.exit(1)});
