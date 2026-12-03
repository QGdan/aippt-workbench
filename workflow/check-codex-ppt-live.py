"""Reuse the eight-page case; actual Codex calls go through workbench memory connections."""
import argparse,json,time,urllib.request,urllib.parse,sys
from pathlib import Path
from hashlib import sha256
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app/src'))
from pptflow.runtime import write_json,read_json
from pptflow.planning.draft import source_fingerprint


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--template',default='editorial-story');p.add_argument('--goal-file');p.add_argument('--review-slides',nargs='+');p.add_argument('--phase',choices=('create','polish','refine','repair'),default='create');p.add_argument('--resume',action='store_true');p.add_argument('--directory',default='experiments/codex-ppt-20261203');args=p.parse_args()
    root=Path(__file__).resolve().parents[1];folder=root/args.directory;folder.mkdir(parents=True,exist_ok=True)
    file=folder/'journal.json';journal=read_json(file) if file.is_file() else dict(credentialFilesRead=False)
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
        baseline=root/'aippt-projects/62dc2e5f2e054c0096b2deafad91c8f7';old=read_json(baseline/'project.json')
        for s in old['sources']:
            if s['sourceId'] not in ('brief','appointments','delays','budget'):continue
            data=(baseline/s['path']).read_bytes()
            action('upload_'+s['sourceId'],'upload',data,{'Content-Type':'application/octet-stream','X-Filename':urllib.parse.quote(Path(s['path']).name),'X-Source-ID':s['sourceId'],'X-Source-Origin':urllib.parse.quote(s['origin'])})
            assert any(v['sourceId']==s['sourceId'] and sha256((project/v['path']).read_bytes()).hexdigest()==sha256(data).hexdigest() for v in read_json(project/'project.json')['sources'])
        if not journal.get('outlineSeeded'):
            # Frozen input reuse, not a model fixture: all authoring uses the real configured model.
            outline=read_json(baseline/'outlines/current.json');outline['sourceFingerprint']=source_fingerprint(read_json(project/'project.json'))
            write_json(project/'outlines/current.json',outline);write_json(folder/'outline.json',outline)
            journal.update(outlineSeeded=True,outlineHash=sha256(json.dumps(outline['outline'],sort_keys=True,ensure_ascii=False).encode()).hexdigest());save()
        outline=read_json(project/'outlines/current.json')
        goal=('按当前冻结的青岚8页大纲制作完整业务演示。使用editorial-story主题，原生标题/文字/图形保持可编辑，资料数字、备注与合成/抽样/拟议限定保持。'
            'P01右半幅服务环境配图、左原生标题；P02使用另一张资料交接场景图，两张都通过ppt_generate_image实际生成并放入SVG，标注AI场景示意。'
            'P03六个月原生双折线图，showValues=false避免标签穿过另一曲线；P04原生柱图41/27/19/13，68件仅为100件样本。'
            'P05六角色原生复杂泳道，完整体现资料补件回受理、候补确认新时段回调度、主管复核回调度、记录复盘更新规则反馈调度；回流避开文字，跳线区分交叉。'
            'P06原生预算表合计36万元，可用tableTotal=true及tableHeaders；P07十二周计划和拟议指标；P08三项待决。不得整页图片或每页堆卡片。'
            '调用PPT工具完成数据映射、设计蓝图、逐页制作和实际PowerPoint导图，利用脚本检查，再查看实际页图做需要的定向修复；不调用额外审核智能体，不反复审查未改页。交付同版PPTX/PDF。')
        if args.goal_file:goal=Path(args.goal_file).read_text(encoding='utf-8')
        job=action('create','agent',dict(goal=goal,driver='codex',mode='create',automatic=True,workflowRef='presentation@14',templateId=args.template,outlineRevision=outline['revision'],
            output='pptx_pdf',maxModelRequests=64,maxActiveSeconds=5400))
    elif args.phase=='polish':
        if not args.goal_file or not args.review_slides:p.error('polish needs --goal-file and --review-slides')
        job=action('polish','agent',dict(goal=Path(args.goal_file).read_text(encoding='utf8'),driver='codex',mode='improve',reviewSlides=args.review_slides,output='pptx_pdf',maxModelRequests=min(128,16*len(args.review_slides)),maxActiveSeconds=1800))
    elif args.phase=='refine':
        parent=req(prefix+'api/agent/runs/'+journal.get('polish',journal['create']));state=req(prefix+'api/state');page=state['deck']['slides'][2]
        journal.setdefault('beforeRefineBuildId',parent['result']['buildId']);save()
        job=action('refine','agent',dict(goal='只修改第3页标题为“9月履约率约87.0%，仍低于拟议目标”。读取实际对象，用ppt_patch修改原生标题；其他内容、图表数据、图片、备注及其余7页保持。发布当前修改稿并查看P03实际页图，简短描述折线图与87.0%数字区的相对位置、标题及曲线有无重叠；如果图像不可见如实说明。不重绘整稿、不再生图。',
            driver='codex',mode='improve',reviewSlides=[page['slideId']],output='pptx_pdf',maxModelRequests=16,maxActiveSeconds=1800))
    else:
        state=req(prefix+'api/state');page=state['deck']['slides'][2]
        job=action('repair','agent',dict(goal='延续上轮P03标题改稿的待处理项，仅修复标题原生对象headline的文本框过窄。标题保持“9月履约率约87.0%，仍低于拟议目标”。明确允许只扩大该标题框，保持原字体、字号及左上角位置；在页面上方空白标题区内适配，避免侵入图表区。页面是960×540pt，原标题框约x43.8/y52.25/w400.56/h46.2pt，可向右扩宽。用ppt_patch的setBox操作；其他对象、图表、图片、备注及其余7页保持。发布、只看P03实际图并记录refinement第2轮和delivery审核。不得重绘、生图或重做数据。',
            driver='codex',mode='improve',reviewSlides=[page['slideId']],output='pptx_pdf',maxModelRequests=12,maxActiveSeconds=1200))
    trace=req(prefix+'api/agent/runs/'+job['id']+'/trace');write_json(folder/(args.phase+'-trace.json'),trace)
    journal[args.phase+'BuildId']=job['result']['buildId'];journal[args.phase+'Complete']=True
    journal.update(mainModel=journal['models']['mainModel'],imageModel=journal['models']['imageModel'],currentRun=job['id'])
    if args.phase=='create':journal['compose']=job['id']
    save()
    print(json.dumps(dict(phase=args.phase,buildId=job['result']['buildId'],requests=trace['usage']['requests'],usage=trace['usage']['returnedUsage'],activeSeconds=trace.get('activeSeconds')),ensure_ascii=False),flush=True)


if __name__=='__main__':main()
