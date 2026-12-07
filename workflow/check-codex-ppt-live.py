"""Preview one-page validation; --run explicitly uses the workbench memory connection."""
import argparse,json,time,urllib.request,urllib.parse,sys
from copy import deepcopy
from datetime import datetime,timezone
from pathlib import Path
from hashlib import sha256
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app/src'))
from pptflow.runtime import write_json,read_json
from pptflow.planning.draft import source_fingerprint
from pptflow.planning.draft_models import OutlineSnapshot


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--template',default='auto');p.add_argument('--workflow',help='Explicit workflow override; otherwise use the running workbench default');p.add_argument('--goal-file');p.add_argument('--review-slides',nargs='+');p.add_argument('--phase',choices=('create','refine'),default='create');p.add_argument('--resume',action='store_true');p.add_argument('--directory',default='experiments/single-page');p.add_argument('--slide',default='P03');p.add_argument('--run',action='store_true',help='Start an authorized paid-model single-page validation; omitted means preview only');args=p.parse_args()
    if args.phase=='refine' and (not args.goal_file or not args.review_slides):p.error('refine needs --goal-file and --review-slides')
    if args.review_slides and len(args.review_slides)!=1:p.error('研发验证仅允许一页，不运行整稿压测')
    root=Path(__file__).resolve().parents[1];fixture=root/'workflow/fixtures/appointments-demo';case=read_json(fixture/'case.json')
    selected=next((v for v in case['outline']['pages'] if v['slideId']==args.slide),None)
    if selected is None:p.error('Unknown fixture slide; choose an existing slideId')
    if not args.run:
        workflow=args.workflow or read_json(root/'workflow/development-workflow.json')['defaultWorkflow']
        print(json.dumps(dict(status='preview_only',slideId=args.slide,pageCount=1,template=args.template,workflow=workflow,workflowSource='explicit' if args.workflow else 'development-workflow.json (preview; execution uses /api/state)',modelCalls=0),ensure_ascii=False));return
    if args.resume:p.error('不自动继续付费测试；先核对已保存结果，新增调用需当前用户授权')
    folder=root/args.directory;folder.mkdir(parents=True,exist_ok=True)
    file=folder/'journal.json';journal=read_json(file) if file.is_file() else dict(credentialFilesRead=False)
    if args.phase=='refine' and not journal.get('create'):p.error('refine needs an existing create journal')
    def req(path,body=None,headers=None):
        data=body if isinstance(body,bytes) else json.dumps(body,ensure_ascii=False).encode() if body is not None else None
        r=urllib.request.Request('http://127.0.0.1:8080'+path,data=data,headers={'X-Pptflow':'workbench','Content-Type':'application/json',**(headers or {})})
        with urllib.request.urlopen(r,timeout=60) as response:return json.load(response)
    settings=req('/api/settings');assert settings['mainModel']['ready']
    if not args.workflow:args.workflow=req('/api/state')['workflowRef']
    def save():write_json(file,journal)
    if 'url' not in journal:journal.update(url=req('/api/new-project',{'title':'单页最小验证 · '+args.slide})['url'],slideId=args.slide,models={k:settings[k]['model'] for k in ('mainModel','imageModel')});save()
    if journal.get('slideId')!=args.slide:p.error('验证目录属于其他页面；不可复用历史整稿压测')
    prefix=journal['url'];project=root/'aippt-projects'/prefix.strip('/').split('/')[-1]
    def action(name,route,body,headers=None):
        if name not in journal:
            journal[name]=req(prefix+'api/'+route,body,{'X-Project-Token':req(prefix+'api/state')['token'],**(headers or {})})['id'];save()
        path=prefix+'api/agent/runs/'+journal[name];job=req(path)
        if args.resume and job['status'] in ('failed','interrupted','attention','paused','waiting_environment','waiting_credentials'):
            req(path+'/control',dict(action='resume',revision=job['revision']))
        previous=None
        while True:
            job=req(path);marker=(job['status'],job.get('stage'),job.get('message'))
            if marker!=previous:print(json.dumps(dict(action=name,status=marker[0],stage=marker[1],message=marker[2]),ensure_ascii=False),flush=True);previous=marker
            if job['status']!='running':break
            time.sleep(3)
        write_json(folder/(name+'-task.json'),job)
        if job['status']=='attention':write_json(folder/(name+'-trace.json'),req(path+'/trace'))
        assert job['status']=='completed',(job['status'],job.get('message'),job.get('error'))
        return job
    if args.phase=='create':
        for source in case['sources']:
            if source['sourceId'] not in selected['sourceIds']:continue
            data=(fixture/source['file']).read_bytes();assert sha256(data).hexdigest()==source['sha256']
            action('upload_'+source['sourceId'],'upload',data,{'Content-Type':'application/octet-stream','X-Filename':urllib.parse.quote(source['file']),'X-Source-ID':source['sourceId'],'X-Source-Origin':urllib.parse.quote(source['origin'])})
            assert any(v['sourceId']==source['sourceId'] and sha256((project/v['path']).read_bytes()).hexdigest()==source['sha256'] for v in read_json(project/'project.json')['sources'])
        if not journal.get('outlineSeeded'):
            # Frozen input reuse, not a model fixture: all authoring uses the real configured model.
            content=deepcopy(case['outline']);content['pages']=[deepcopy(selected)];content['title']+=' · 单页验证';content['narrative']='仅验证当前一页的内容、版式和编辑性，不生成整套演示。'
            outline=OutlineSnapshot(revision=1,sourceFingerprint=source_fingerprint(read_json(project/'project.json')),outline=content,updatedAt=datetime.now(timezone.utc).isoformat(),runId='reused-business-input',skills=['ppt-content-plan@1']).model_dump(mode='json')
            write_json(project/'outlines/current.json',outline);write_json(folder/'outline.json',outline)
            journal.update(outlineSeeded=True,outlineHash=sha256(json.dumps(outline['outline'],sort_keys=True,ensure_ascii=False).encode()).hexdigest());save()
        outline=read_json(project/'outlines/current.json')
        goal='仅制作已保存大纲中的当前一页，验证这一页的实际视觉和编辑性，保留数据与原版设计。'
        if args.goal_file:goal=Path(args.goal_file).read_text(encoding='utf-8')
        goal+=' 本次仅验证一页，不扩为整稿、不额外生图；同一任务内允许针对实际问题定向修复、重新发布和检查；不得重发未知结果的付费请求，无法完成时报告原因。'
        job=action('create','agent',dict(goal=goal,driver='codex',mode='create',automatic=True,workflowRef=args.workflow,templateId=args.template,outlineRevision=outline['revision'],
            output='pptx_pdf'))
    else:
        if not args.goal_file or not args.review_slides:p.error('refine needs --goal-file and --review-slides')
        job=action('refine','agent',dict(goal=Path(args.goal_file).read_text(encoding='utf8'),driver='codex',mode='improve',reviewSlides=args.review_slides,output='pptx_pdf'))
    trace=req(prefix+'api/agent/runs/'+job['id']+'/trace');write_json(folder/(args.phase+'-trace.json'),trace)
    journal[args.phase+'BuildId']=job['result']['buildId'];journal[args.phase+'Complete']=True
    journal.update(mainModel=journal['models']['mainModel'],imageModel=journal['models']['imageModel'],currentRun=job['id'])
    if args.phase=='create':journal['compose']=job['id']
    save()
    print(json.dumps(dict(phase=args.phase,buildId=job['result']['buildId'],requests=trace['usage']['requests'],usage=trace['usage']['returnedUsage'],activeSeconds=trace.get('activeSeconds')),ensure_ascii=False),flush=True)


if __name__=='__main__':main()
