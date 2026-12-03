"""Compare existing case receipts and real pages; no model requests or credentials."""
import base64,json,sys,urllib.request,zipfile
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app/src'))
from pptflow.runtime import read_json,write_json


def main():
    root=Path(__file__).resolve().parents[1];folder=root/'experiments/codex-ppt-20261203';j=read_json(folder/'journal.json')
    baseline=root/'experiments/business-demo-20261203';old=read_json(baseline/'journal.json')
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
        return dict(runId=ident,status=job['status'],requests=trace['usage']['requests'],roles=roles,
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
    for file in (project/'ai-runs'/j['refine']/'codex/provider').glob('*/request.json'):
        for message in read_json(file)['payload'].get('messages',[]):
            if message.get('role')!='user' or not isinstance(message.get('content'),list):continue
            for part in message['content']:
                if part.get('type')!='image_url':continue
                url=part['image_url']['url']
                if url.startswith('data:image/png;base64,') and sha256(base64.b64decode(url.split(',',1)[1])).hexdigest()==wanted:image_inputs.append(file.parent.name)
    assert image_inputs,'Actual P03 image did not reach the model as a user image'
    evidence=dict(version='1.12.0',date='2026-12-03',credentialFilesRead=False,collectorModelRequests=0,
        controls=dict(sameUploadedBytes=True,sameFrozenOutline=True,sameMainModel=j['models']['mainModel'],sameImageModel=j['models']['imageModel'],sameTheme='editorial-story'),
        legacyCreate=stats(old['url'],old['compose']),legacyExtraReview=stats(old['url'],old['finalCheck']),
        codexCreate=stats(j['url'],j['create']),codexTargetedEdit=stats(j['url'],j['refine']),
        checks=checks,editing=dict(status=editing['status'],sourcePptxUnchanged=True,edits=editing['edits']),
        actualTargetImageInUserMessages=image_inputs,hostVisualPagesInspected=list(range(1,9)),
        limitations=['Integration retries/resumes and four image generations are included in Codex create, two images adopted.',
            'Whole-case wall time includes development pauses; activeSeconds lost an interval at forced process interruption.',
            'Different authoring prompts/outputs: same-case comparison, not strict A/B or a statistical speed claim.',
            'Initial create image replies used tool-role parts and were not reliably perceived; targeted edit verifies corrected user-image transport.',
            'WPS and automatic connector rerouting not exercised; self-built agent and cache diagnosis held.'])
    write_json(folder/'comparison.json',evidence)
    public=root/'workflow/evidence/current/codex-ppt-20261203';public.mkdir(parents=True,exist_ok=True);write_json(public/'summary.json',evidence)
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',22)
    out=folder/'comparison';out.mkdir(exist_ok=True)
    canvas=Image.new('RGB',(1640,8*490+55),'#E9EDEB');draw=ImageDraw.Draw(canvas)
    draw.text((18,12),'原有驱动成稿（左） / Codex + PPT MCP成稿（右） · 同一合成案例',font=font,fill='#183F38')
    for n in range(1,9):
        for col,src in enumerate((baseline/'final',folder/'final')):
            image=Image.open(src/f'page-{n:02d}.png').convert('RGB');image.thumbnail((800,450));x=col*820+10;y=(n-1)*490+50
            canvas.paste(image,(x,y));draw.text((x,y+452),f'P{n:02d}',font=font,fill='#183F38')
    canvas.save(out/'legacy-vs-codex.png')
    canvas=Image.new('RGB',(1640,520),'#E9EDEB');draw=ImageDraw.Draw(canvas)
    for col,(label,src) in enumerate((('改稿前',folder/'archive/initial'),('仅修改标题后',folder/'final'))):
        draw.text((col*820+10,8),label,font=font,fill='#183F38');image=Image.open(src/'page-03.png').convert('RGB');image.thumbnail((800,450));canvas.paste(image,(col*820+10,50))
    canvas.save(out/'p03-title-change.png')
    final.update(visualReviewStatus='actual_eight_pages_and_contact_sheet_inspected',comparisonEvidence='../comparison.json');write_json(folder/'final/summary.json',final)
    print(json.dumps({k:evidence[k] for k in ('legacyCreate','codexCreate','codexTargetedEdit')},ensure_ascii=False,indent=2))


if __name__=='__main__':main()
