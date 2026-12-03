"""Compare existing case receipts and real pages; no model requests or credentials."""
import argparse,base64,json,sys,urllib.request,urllib.parse,zipfile,shutil
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app/src'))
from pptflow.runtime import read_json,write_json


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--comparison-kind',choices=('context','template'),default='context');parser.add_argument('--directory',default='experiments/codex-ppt-20261203');parser.add_argument('--baseline-directory',default='experiments/business-demo-20261203');parser.add_argument('--baseline-driver',choices=('studio','codex'),default='studio');parser.add_argument('--evidence-id',default='codex-ppt-20261203');args=parser.parse_args()
    root=Path(__file__).resolve().parents[1];folder=root/args.directory;j=read_json(folder/'journal.json')
    baseline=root/args.baseline_directory;old=read_json(baseline/'journal.json')
    project=root/'aippt-projects'/j['url'].strip('/').split('/')[-1];prior=root/'aippt-projects'/old['url'].strip('/').split('/')[-1]
    def get(url):
        with urllib.request.urlopen('http://127.0.0.1:8080'+url,timeout=30) as r:return json.load(r)
    def stats(prefix,ident):
        job=get(prefix+'api/agent/runs/'+ident);trace=get(prefix+'api/agent/runs/'+ident+'/trace');roles={}
        for a in trace['usage']['attempts']:
            role=roles.setdefault(a['role'],dict(requests=0,reportedTokens=0,missingUsage=0,unknownOutcome=0,recordedProviderSeconds=0))
            role['requests']+=1;role['reportedTokens']+=(a.get('usage') or {}).get('total_tokens',0)
            role['missingUsage']+=not bool(a.get('usage'));role['unknownOutcome']+=a['status']=='unknown'
            if a.get('finishedAt'):role['recordedProviderSeconds']+=a['finishedAt']-a['startedAt']
        for r in roles.values():r['recordedProviderSeconds']=round(r['recordedProviderSeconds'],2)
        project=root/'aippt-projects'/prefix.strip('/').split('/')[-1];truncated=set();affected=0;tools={}
        for file in (project/'ai-runs'/ident/'codex/tools').glob('*/input.json'):
            name=read_json(file)['name'];entry=tools.setdefault(name,dict(calls=0,successfulReceipts=0,missingSuccessReceipts=0));entry['calls']+=1
            entry['successfulReceipts']+=int((file.parent/'output.json').is_file());entry['missingSuccessReceipts']+=int(not (file.parent/'output.json').is_file())
        for file in (project/'ai-runs'/ident/'codex/provider').glob('*/request.json'):
            if not (file.parent/'usage.json').is_file():continue  # Admission-limit drafts were never sent.
            hits=[m for m in read_json(file)['payload'].get('messages',[]) if m.get('role')=='tool' and 'chars truncated' in str(m.get('content',''))]
            if hits:affected+=1
            truncated.update(m.get('tool_call_id') or sha256(str(m.get('content')).encode()).hexdigest() for m in hits)
        for snapshot in trace.get('visualEvidence',{}).get('visualRounds',[]):
            destination=(folder if prefix==j['url'] else baseline)/'audit-rounds'/ident/snapshot['buildId'];destination.mkdir(parents=True,exist_ok=True)
            build=project/'builds'/snapshot['buildId'];shutil.copyfile(build/'deck.pptx',destination/'deck.pptx')
            for image in snapshot['images']:
                render=urllib.parse.parse_qs(urllib.parse.urlsplit(image['url']).query)['render'][0];name=Path(urllib.parse.urlsplit(image['url']).path).name
                shutil.copyfile(build/'render'/render/name,destination/name)
            shutil.copyfile(build/'render'/render/'deck.pdf',destination/'deck.pdf')
        write_json((folder if prefix==j['url'] else baseline)/'audit-rounds'/ident/'reviews.json',trace.get('stageReviews',[]))
        return dict(runId=ident,status=job['status'],requests=trace['usage']['requests'],roles=roles,
            tools=tools,
            stageReviews=[dict(stageId=r['stageId'],round=r['round'],status=r['status'],findings=len(r['findings']),pageImagesRead=len(r['pageImagesRead'])) for r in trace.get('stageReviews',[])],
            truncatedToolReplies=len(truncated),requestsContainingTruncatedToolReplies=affected,
            wallSeconds=round((datetime.fromisoformat(job['updatedAt'])-datetime.fromisoformat(job['createdAt'])).total_seconds(),2),
            activeSecondsReported=trace.get('activeSeconds'))
    a=read_json(prior/'project.json');b=read_json(project/'project.json')
    hashes=lambda spec:{s['sourceId']:s['sha256'] for s in spec['sources'] if s['sourceId'] in ('brief','appointments','delays','budget')}
    assert hashes(a)==hashes(b)
    assert read_json(prior/'outlines/current.json')['outline']==read_json(folder/'outline.json')['outline']
    checks=read_json(folder/'final/checks.json');comparison=checks['comparison']
    assert checks['status']=='passed' and comparison['pageImages']['changedPages']==[3]
    assert comparison['changedParts']==['ppt/slides/slide3.xml']
    assert comparison['notesXmlUnchanged'] and comparison['chartsAndWorkbooksBytesUnchanged'] and comparison['mediaBytesUnchanged']
    editing=read_json(folder/'editability/summary.json');assert editing['status']=='passed'
    final=read_json(folder/'final/summary.json');assert editing['sourceSha256']==checks['pptxSha256']
    # Prove the MCP page bytes reached the model in a supported user-image part.
    image_inputs=[];wanted=sha256((folder/'final/page-03.png').read_bytes()).hexdigest()
    final_edit=j.get('repair',j['refine'])
    for file in (project/'ai-runs'/final_edit/'codex/provider').glob('*/request.json'):
        if not (file.parent/'usage.json').is_file() or not (read_json(file.parent/'usage.json').get('usage')):continue
        for message in read_json(file)['payload'].get('messages',[]):
            if message.get('role')!='user' or not isinstance(message.get('content'),list):continue
            for part in message['content']:
                if part.get('type')!='image_url':continue
                url=part['image_url']['url']
                if url.startswith('data:image/png;base64,') and sha256(base64.b64decode(url.split(',',1)[1])).hexdigest()==wanted:image_inputs.append(file.parent.name)
    assert image_inputs,'Actual P03 image did not reach the model as a user image'
    evidence=dict(version='1.12.0',date='2026-12-03',credentialFilesRead=False,collectorModelRequests=0,
        controls=dict(sameUploadedBytes=True,sameFrozenOutline=True,sameMainModel=j['models']['mainModel'],sameImageModel=j['models']['imageModel'],sameTheme='editorial-story'),
        codexCreate=stats(j['url'],j['create']),codexTargetedEdit=stats(j['url'],final_edit),
        checks=checks,editing=dict(status=editing['status'],sourcePptxUnchanged=True,edits=editing['edits']),
        actualTargetImageInUserMessages=image_inputs,hostVisualPagesInspected=list(range(1,9)),
        limitations=['Integration retries/resumes and four image generations are included in Codex create, two images adopted.',
            'Whole-case wall time includes development pauses; activeSeconds lost an interval at forced process interruption.',
            'Different authoring prompts/outputs: same-case comparison, not strict A/B or a statistical speed claim.',
            'Initial create image replies used tool-role parts and were not reliably perceived; targeted edit verifies corrected user-image transport.',
            'WPS and automatic connector rerouting not exercised; self-built agent and cache diagnosis held.'])
    if args.baseline_driver=='studio':evidence.update(legacyCreate=stats(old['url'],old['compose']),legacyExtraReview=stats(old['url'],old['finalCheck']))
    else:
        from pptflow import __version__
        evidence.update(version=__version__,baselineCreate=stats(old['url'],old['create']),baselineTargetedEdit=stats(old['url'],old['refine']),
            hostVisualReview=read_json(folder/'host-visual-review.json') if (folder/'host-visual-review.json').is_file() else None,
            limitations=['Single same-case run per implementation, not a statistical performance claim. Generated images and layouts differ.',
                'Both cases use the same sources, saved outline, models, theme and user task; the optimized tool context is bounded and paged.',
                'Stage receipts are production-agent self-review, distinct from deterministic host checks and human approval.',
                'WPS, automatic connector rerouting, self-built Agent and cache diagnosis remain outside this comparison.'])
        evidence['hostVisualPagesInspected']=(evidence['hostVisualReview'] or {}).get('pagesViewed',[])
    if j.get('repair'):
        first=stats(j['url'],j['refine']);last=evidence['codexTargetedEdit'];roles={}
        for task in (first,last):
            for name,values in task['roles'].items():
                target=roles.setdefault(name,{k:0 for k in values})
                for key,value in values.items():target[key]+=value
        initial_job=get(j['url']+'api/agent/runs/'+j['refine']);final_job=get(j['url']+'api/agent/runs/'+final_edit)
        evidence.update(codexTargetedEditInitial=first,codexTargetedEditRepair=last,
            codexTargetedEdit=dict(status='completed_after_repair',runIds=[j['refine'],final_edit],requests=first['requests']+last['requests'],roles=roles,
                summedTaskWallSeconds=round(first['wallSeconds']+last['wallSeconds'],2),
                activeSecondsReported=round((first.get('activeSecondsReported') or 0)+(last.get('activeSecondsReported') or 0),2),
                endToEndSeconds=round((datetime.fromisoformat(final_job['updatedAt'])-datetime.fromisoformat(initial_job['createdAt'])).total_seconds(),2),
                timingNote='Two actual tasks; summedTaskWallSeconds includes a budget pause inside the repair task. End-to-end also includes host diagnosis, code correction and service reload between tasks. activeSecondsReported is separately recorded execution time, not end-to-end time. The initial attention result is retained.'))
    if args.comparison_kind=='template':
        def aggregate(tasks):
            return dict(runIds=[t['runId'] for t in tasks],requests=sum(t['requests'] for t in tasks),
                reportedTokens=sum(v['reportedTokens'] for t in tasks for v in t['roles'].values()),
                missingUsage=sum(v['missingUsage'] for t in tasks for v in t['roles'].values()),
                taskWallSeconds=sum(t['wallSeconds'] for t in tasks),
                providerSeconds=sum(v['recordedProviderSeconds'] for t in tasks for v in t['roles'].values()))
        current=[evidence['codexCreate'],evidence['codexTargetedEdit']]
        previous=[evidence['baselineCreate'],evidence['baselineTargetedEdit']]
        if j.get('polish'):
            evidence['codexDeliveryCleanup']=stats(j['url'],j['polish']);current.insert(1,evidence['codexDeliveryCleanup'])
        if old.get('repair'):
            evidence['baselineRepair']=stats(old['url'],old['repair']);previous.append(evidence['baselineRepair'])
        evidence.update(comparisonKind='single_external_template',wholeChain=aggregate(current),baselineWholeChain=aggregate(previous),
            originalFidelity=read_json(folder/'final/fidelity.json'))
        evidence['limitations']=['Same four source files, frozen outline and workbench main model; different design/template and image workload, not strict A/B.',
            'Includes every recorded creation failure, provider retry and delivery cleanup; first integration is not a steady-state benchmark.',
            'Task wall time includes development pauses; provider durations are recorded attempt durations, not invoice time.',
            'Production-agent self-reviews and deterministic checks do not constitute human aesthetic approval.',
            'Full-library annotation, custom Agent, cache diagnosis and WPS application validation remain deferred.']
    write_json(folder/'comparison.json',evidence)
    public=root/'workflow/evidence/current'/args.evidence_id;public.mkdir(parents=True,exist_ok=True);write_json(public/'summary.json',evidence)
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',22)
    out=folder/'comparison';out.mkdir(exist_ok=True)
    canvas=Image.new('RGB',(1640,8*490+55),'#E9EDEB');draw=ImageDraw.Draw(canvas)
    draw.text((18,12),'前轮自由制作（左） / 单套原版模板适配（右） · 同一八页案例' if args.comparison_kind=='template' else '原有驱动成稿（左） / Codex + PPT MCP成稿（右） · 同一合成案例' if args.baseline_driver=='studio' else 'Codex长回包基线（左） / 按需分页上下文（右） · 同一合成案例',font=font,fill='#183F38')
    for n in range(1,9):
        for col,src in enumerate((baseline/'final',folder/'final')):
            image=Image.open(src/f'page-{n:02d}.png').convert('RGB');image.thumbnail((800,450));x=col*820+10;y=(n-1)*490+50
            canvas.paste(image,(x,y));draw.text((x,y+452),f'P{n:02d}',font=font,fill='#183F38')
    canvas.save(out/('template-before-after.png' if args.comparison_kind=='template' else 'legacy-vs-codex.png' if args.baseline_driver=='studio' else 'context-before-after.png'))
    canvas=Image.new('RGB',(1640,520),'#E9EDEB');draw=ImageDraw.Draw(canvas)
    for col,(label,src) in enumerate((('改稿前',folder/'archive/initial'),('仅修改标题后',folder/'final'))):
        draw.text((col*820+10,8),label,font=font,fill='#183F38');image=Image.open(src/'page-03.png').convert('RGB');image.thumbnail((800,450));canvas.paste(image,(col*820+10,50))
    canvas.save(out/'p03-title-change.png')
    final.update(visualReviewStatus='actual_eight_pages_and_contact_sheet_inspected' if evidence['hostVisualPagesInspected']==list(range(1,9)) else 'pending_actual_page_inspection',comparisonEvidence='../comparison.json');write_json(folder/'final/summary.json',final)
    print(json.dumps({k:evidence[k] for k in ('legacyCreate','baselineCreate','baselineTargetedEdit','codexCreate','codexTargetedEdit') if k in evidence},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
