"""One real P03 edit with segmented prompts, using the workbench memory connection."""
import argparse,json,time,urllib.request,shutil,zipfile
from pathlib import Path
from datetime import datetime
from PIL import Image,ImageChops
from lxml import etree as E

DEFAULT_TITLE='访谈提示需求线索，不能证明效果'

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origin',default='http://127.0.0.1:8080')
    parser.add_argument('--project',default='/p/ba445cc28f7d4a7fa416b9640c97cd28/')
    parser.add_argument('--parent',default='194941dbadfa45a3b90e2af17b1b4962')
    parser.add_argument('--directory',default='experiments/prefix-cache-20261203/business')
    parser.add_argument('--title',default=DEFAULT_TITLE)
    parser.add_argument('--baseline-directory',default='experiments/studio-optimization-20261202/refined')
    parser.add_argument('--expect-delivery-evidence',action='store_true')
    args=parser.parse_args();root=Path(__file__).resolve().parents[1];dest=root/args.directory;dest.mkdir(parents=True,exist_ok=True)
    journal_file=dest/'journal.json';journal=json.loads(journal_file.read_text(encoding='utf-8')) if journal_file.exists() else dict(credentialFilesRead=False)
    def save():journal_file.write_text(json.dumps(journal,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    def req(path,body=None):
        request=urllib.request.Request(args.origin.rstrip('/')+path,data=json.dumps(body,ensure_ascii=False).encode() if body is not None else None,
            headers={'Content-Type':'application/json','X-Pptflow':'workbench'})
        with urllib.request.urlopen(request,timeout=60) as r:return json.load(r)
    assert req('/api/settings')['mainModel']['ready']
    if 'runId' not in journal:
        parent=req(args.project+'api/agent/runs/'+args.parent)
        job=req(args.project+'api/agent/runs/'+args.parent+'/followups',dict(revision=parent['revision'],
            projectToken=req(args.project+'api/state')['token'],mode='improve',output='pptx_pdf',
            instruction=f'仅修改P03的主结论标题为“{args.title}”。保持本页图形、来源脚注、正文与事实限定，其他页面和备注不变。使用现有设计源做指定页修改，实际PowerPoint导图，只看图复查目标页，导出同版PPTX/PDF。根据已保存的原文回查收据准确说明证据边界。',
            maxTurns=8,maxModelRequests=16,maxActiveSeconds=1800))
        journal.update(runId=job['id'],project=args.project,parent=args.parent,title=args.title);save()
    assert journal['project']==args.project and journal['parent']==args.parent
    assert journal.get('title',DEFAULT_TITLE)==args.title
    previous=None
    while True:
        job=req(args.project+'api/agent/runs/'+journal['runId'])
        marker=(job['status'],job.get('message'))
        if marker!=previous:print(json.dumps(dict(status=marker[0],message=marker[1]),ensure_ascii=False),flush=True);previous=marker
        if job['status']!='running':break
        time.sleep(3)
    assert job['status']=='completed',job
    trace=req(args.project+'api/agent/runs/'+journal['runId']+'/trace')
    (dest/'trace.json').write_text(json.dumps(trace,ensure_ascii=False,indent=2),encoding='utf-8')
    project=root/'aippt-projects'/args.project.strip('/').split('/')[-1];run=project/'ai-runs'/journal['runId'];build=project/'builds'/trace['buildId']
    from sys import path
    path.insert(0,str(root/'app/src'))
    from pptflow.providers.prompts import request_parts,cache_usage
    source=json.loads((run/'upstream-studio/run-source.json').read_text(encoding='utf-8'))['source']
    current=json.loads((project/'upstream-authoring/current.json').read_text(encoding='utf-8'))
    trees=[E.parse(str(project/v['project']/'svg_output/003.svg'),E.XMLParser(remove_blank_text=True)) for v in (source,current)]
    old_nodes=list(trees[0].getroot());new_nodes=list(trees[1].getroot())
    assert [n.get('id') for n in old_nodes]==[n.get('id') for n in new_nodes]
    changed=[a.get('id') for a,b in zip(old_nodes,new_nodes) if E.tostring(a,method='c14n')!=E.tostring(b,method='c14n')]
    assert changed==['p03-title'],changed
    preserved=[]
    for n in (1,2,4):
        assert (project/source['project']/'svg_output'/f'{n:03d}.svg').read_bytes()==(project/current['project']/'svg_output'/f'{n:03d}.svg').read_bytes()
        preserved.append(n)
    scopes=[]
    for file in run.rglob('review-model/request.json'):
        saved=json.loads(file.read_text(encoding='utf-8'));scopes.append(request_parts(saved['payload'],saved['protocol'])[1]['scope'])
    assert scopes and all(scope==['P03'] for scope in scopes),scopes
    metrics={p:json.loads(p.read_text(encoding='utf-8')) for p in run.rglob('prompt-metrics.json')}
    primary=[m for p,m in metrics.items() if 'upstream-studio' in p.parts or p.parent.name=='decision']
    assert primary and all(m['layout']=='segmented' and len(m['messages'])==4 for m in primary)
    layouts={layout:sum(m['layout']==layout for m in metrics.values()) for layout in {m['layout'] for m in metrics.values()}}
    office=build/trace['officeReport']
    baseline=root/args.baseline_directory
    for n in range(1,5):
        image=office.parent/f'slide-{n:03d}.png';shutil.copyfile(image,dest/f'page-{n:02d}.png')
        if n!=3:assert ImageChops.difference(Image.open(baseline/f'page-{n:02d}.png').convert('RGB'),Image.open(image).convert('RGB')).getbbox() is None
    shutil.copyfile(build/'deck.pptx',dest/'deck.pptx')
    with zipfile.ZipFile(baseline/'deck.pptx') as old,zipfile.ZipFile(build/'deck.pptx') as new:
        notes=[name for name in old.namelist() if name.startswith('ppt/notesSlides/notesSlide') and name.endswith('.xml')]
        assert notes and all(old.read(name)==new.read(name) for name in notes),'Speaker notes changed'
    report=json.loads(office.read_text(encoding='utf-8'))
    shutil.copyfile(next(office.parent/a['file'] for a in report['artifacts'] if a['file'].endswith('.pdf')),dest/'deck.pdf')
    caches=[cache_usage(a.get('usage')) for a in trace['usage']['attempts']]
    summary=dict(runId=journal['runId'],buildId=trace['buildId'],requests=trace['usage']['requests'],returnedUsage=trace['usage']['returnedUsage'],
        wallSeconds=round((datetime.fromisoformat(job['updatedAt'])-datetime.fromisoformat(job['createdAt'])).total_seconds(),2),
        cacheFieldsMissing=sum(not c['cacheFieldPresent'] for c in caches),knownCachedInputTokens=sum(c['cachedInputTokens'] or 0 for c in caches),
        allCoreRequestsSegmented=True,promptLayoutCounts=layouts,onlyTitleModuleChanged=True,reviewScopes=scopes,nonTargetSvgPagesPreserved=preserved,nonTargetOfficePixelsIdentical=True,allNotesXmlIdentical=True,
        frozenEvidenceReused=current['evidenceSha256']==source['evidenceSha256'],remainingModelIssues=len(trace['polish']['remainingIssues']),
        visualReviewRounds=sum(r['round']>0 for r in trace['polish']['visualRounds']),
        nativeRedesignCalls=sum(c['kind']=='native-page-redesign' for c in trace['polish']['changes']),
        credentialFilesRead=False,includedInPairedMetrics=False)
    if args.expect_delivery_evidence:
        receipt=trace['polish']['deliveryEvidence']
        assert receipt['export']['sameBuildPptxPdfAndImages'] and receipt['comparison']['outsideScopeSvgUnchanged']
        assert receipt['comparison']['speakerNotes']['allUnchanged']
        summary['hostDeliveryEvidenceVerified']=True
        (dest/'delivery-evidence.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    assert summary['frozenEvidenceReused']
    (dest/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');journal['complete']=True;save()
    print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)


if __name__=='__main__':main()
