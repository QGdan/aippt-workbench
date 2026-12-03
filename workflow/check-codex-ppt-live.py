"""Reuse the eight-page case; actual Codex calls go through workbench memory connections."""
import argparse,json,time,urllib.request,urllib.parse,sys
from datetime import datetime,timezone
from pathlib import Path
from hashlib import sha256
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app/src'))
from pptflow.runtime import write_json,read_json
from pptflow.planning.draft import source_fingerprint
from pptflow.planning.draft_models import OutlineSnapshot


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--template',default='editorial-story');p.add_argument('--goal-file');p.add_argument('--review-slides',nargs='+');p.add_argument('--phase',choices=('create','refine'),default='create');p.add_argument('--resume',action='store_true');p.add_argument('--directory',default='experiments/appointments-current');args=p.parse_args()
    if args.phase=='refine' and (not args.goal_file or not args.review_slides):p.error('refine needs --goal-file and --review-slides')
    root=Path(__file__).resolve().parents[1];folder=root/args.directory;folder.mkdir(parents=True,exist_ok=True)
    file=folder/'journal.json';journal=read_json(file) if file.is_file() else dict(credentialFilesRead=False)
    if args.phase=='refine' and not journal.get('create'):p.error('refine needs an existing create journal')
    def req(path,body=None,headers=None):
        data=body if isinstance(body,bytes) else json.dumps(body,ensure_ascii=False).encode() if body is not None else None
        r=urllib.request.Request('http://127.0.0.1:8080'+path,data=data,headers={'X-Pptflow':'workbench','Content-Type':'application/json',**(headers or {})})
        with urllib.request.urlopen(r,timeout=60) as response:return json.load(response)
    settings=req('/api/settings');assert settings['mainModel']['ready'] and settings['imageModel']['ready']
    def save():write_json(file,journal)
    if 'url' not in journal:journal.update(url=req('/api/new-project',{'title':'Codex MCP · 青岚八页对照'})['url'],models={k:settings[k]['model'] for k in ('mainModel','imageModel')});save()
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
        fixture=root/'workflow/fixtures/appointments-demo';case=read_json(fixture/'case.json')
        for source in case['sources']:
            data=(fixture/source['file']).read_bytes();assert sha256(data).hexdigest()==source['sha256']
            action('upload_'+source['sourceId'],'upload',data,{'Content-Type':'application/octet-stream','X-Filename':urllib.parse.quote(source['file']),'X-Source-ID':source['sourceId'],'X-Source-Origin':urllib.parse.quote(source['origin'])})
            assert any(v['sourceId']==source['sourceId'] and sha256((project/v['path']).read_bytes()).hexdigest()==source['sha256'] for v in read_json(project/'project.json')['sources'])
        if not journal.get('outlineSeeded'):
            # Frozen input reuse, not a model fixture: all authoring uses the real configured model.
            outline=OutlineSnapshot(revision=1,sourceFingerprint=source_fingerprint(read_json(project/'project.json')),outline=case['outline'],updatedAt=datetime.now(timezone.utc).isoformat(),runId='reused-business-input',skills=['ppt-content-plan@1']).model_dump(mode='json')
            write_json(project/'outlines/current.json',outline);write_json(folder/'outline.json',outline)
            journal.update(outlineSeeded=True,outlineHash=sha256(json.dumps(outline['outline'],sort_keys=True,ensure_ascii=False).encode()).hexdigest());save()
        outline=read_json(project/'outlines/current.json')
        goal=('按已保存的青岚八页大纲和上传的合成业务资料制作完整演示。结合所选模板设计整稿；包含原生图表、复杂关系图和配图，文字、数据和关系保持可编辑。'
              '保护原模板关键设计，业务限定进入正文，来源证据进入备注。用已有工具检查，查看实际Office页图，必要时仅修目标页，交付同版PPTX/PDF。')
        if args.goal_file:goal=Path(args.goal_file).read_text(encoding='utf-8')
        job=action('create','agent',dict(goal=goal,driver='codex',mode='create',automatic=True,workflowRef='presentation@14',templateId=args.template,outlineRevision=outline['revision'],
            output='pptx_pdf',maxModelRequests=64,maxActiveSeconds=5400))
    else:
        if not args.goal_file or not args.review_slides:p.error('refine needs --goal-file and --review-slides')
        job=action('refine','agent',dict(goal=Path(args.goal_file).read_text(encoding='utf8'),driver='codex',mode='improve',reviewSlides=args.review_slides,output='pptx_pdf',maxModelRequests=32,maxActiveSeconds=1800))
    trace=req(prefix+'api/agent/runs/'+job['id']+'/trace');write_json(folder/(args.phase+'-trace.json'),trace)
    journal[args.phase+'BuildId']=job['result']['buildId'];journal[args.phase+'Complete']=True
    journal.update(mainModel=journal['models']['mainModel'],imageModel=journal['models']['imageModel'],currentRun=job['id'])
    if args.phase=='create':journal['compose']=job['id']
    save()
    print(json.dumps(dict(phase=args.phase,buildId=job['result']['buildId'],requests=trace['usage']['requests'],usage=trace['usage']['returnedUsage'],activeSeconds=trace.get('activeSeconds')),ensure_ascii=False),flush=True)


if __name__=='__main__':main()
