"""Collect measured A/B receipts and actual Office pages, without model calls."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import shutil
import statistics
import urllib.request
import zipfile
import csv,io,re
import sys
from xml.etree import ElementTree as ET
from PIL import Image,ImageDraw,ImageFont,ImageChops
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app/src'))
from pptflow.providers.prompts import request_parts


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',default='experiments/studio-optimization-20261202')
    parser.add_argument('--origin',default='http://127.0.0.1:8080')
    args=parser.parse_args();root=Path(__file__).resolve().parents[1];out=root/args.directory
    summary=dict(kind='controlled synthetic business comparison',credentialFilesRead=False,newModelRequests=0,
        controls=['same uploaded bytes','same saved outline','same model','same template pack','same task goal'],
        limits=['single paired run, not a statistical benchmark','model generation is stochastic','no image generation or WPS application validation','planning requests are excluded from compose comparison'],phases={})
    for phase in ('before','after'):
        file=out/(phase+'.json')
        if not file.exists():continue
        journal=json.loads(file.read_text(encoding='utf-8'))
        if not journal.get('complete'):continue
        trace=json.loads((out/(phase+'-trace.json')).read_text(encoding='utf-8'))
        with urllib.request.urlopen(args.origin.rstrip('/')+journal['url']+'api/agent/runs/'+journal['compose'],timeout=30) as response:job=json.load(response)
        project=root/'aippt-projects'/journal['url'].strip('/').split('/')[-1]
        run=project/'ai-runs'/journal['compose'];build=project/'builds'/journal['buildId']
        saved_design_request=json.loads((run/'upstream-studio/design/model/request.json').read_text(encoding='utf-8'))
        design_request=saved_design_request['payload']
        outline=request_parts(design_request,saved_design_request['protocol'])[1]['outline']
        project_spec=json.loads((project/'project.json').read_text(encoding='utf-8'))
        input_hashes={s['sourceId']:s['sha256'] for s in project_spec['sources'] if s['sourceId'] in ('brief','ops')}
        attempts=[json.loads(p.read_text(encoding='utf-8')) for p in run.rglob('attempt.json')]
        sizes=[];method_sizes=[]
        for request in run.rglob('request.json'):
            value=json.loads(request.read_text(encoding='utf-8'));payload=value.get('payload',{})
            if not payload.get('messages'):continue
            texts=[]
            for message in payload['messages'][1:]:
                content=message['content'];texts.append(content if isinstance(content,str) else ''.join(c.get('text','') for c in content if c.get('type')=='text'))
            text=''.join(texts)
            if not text:continue
            context=request_parts(payload,value['protocol'])[1]
            if 'currentPage' in context and 'direction' in context:
                sizes.append(len(text));method_sizes.append(len(json.dumps(context.get('methods',{}),ensure_ascii=False)))
        images=trace['polish']['visualRounds'][-1]['images'];assert len(images)==4
        dest=out/phase;dest.mkdir(exist_ok=True)
        report=build/trace['officeReport'];office=json.loads(report.read_text(encoding='utf-8'))
        for number,image in enumerate(images,1):
            source=report.parent/f'slide-{number:03d}.png'
            assert sha256(source.read_bytes()).hexdigest()==image['sha256']
            shutil.copyfile(source,dest/f'page-{number:02d}.png')
        shutil.copyfile(build/'deck.pptx',dest/'deck.pptx')
        pdf=next((report.parent/item['file'] for item in office['artifacts'] if item['file'].endswith('.pdf')),None)
        assert pdf and pdf.is_file();shutil.copyfile(pdf,dest/'deck.pdf')
        with zipfile.ZipFile(build/'deck.pptx') as package:
            charts=[n for n in package.namelist() if n.startswith('ppt/charts/chart') and n.endswith('.xml')]
            ops=next(s for s in project_spec['sources'] if s['sourceId']=='ops')
            rows=list(csv.reader((project/ops['path']).read_text(encoding='utf-8-sig').splitlines()))
            expected_values=[float(row[1]) for row in rows[1:]]
            chart_values=[]
            ns={'c':'http://schemas.openxmlformats.org/drawingml/2006/chart','a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
            for name in charts:
                xml=ET.fromstring(package.read(name))
                chart_values.extend([[float(v.text) for v in series.findall('.//c:val//c:numCache/c:pt/c:v',ns)] for series in xml.findall('.//c:ser',ns)])
            assert expected_values in chart_values,'Native chart values differ from source CSV.'
            from openpyxl import load_workbook
            workbook_values=[]
            for name in package.namelist():
                if name.startswith('ppt/embeddings/') and name.endswith('.xlsx'):
                    workbook=load_workbook(io.BytesIO(package.read(name)),read_only=True,data_only=True)
                    for sheet in workbook:
                        for column in zip(*list(sheet.iter_rows(min_row=2,max_row=len(expected_values)+1,values_only=True))):
                            if all(isinstance(v,(int,float)) for v in column):workbook_values.append(list(column))
                    workbook.close()
            assert expected_values in workbook_values,'Embedded editable workbook differs from source CSV.'
            for number,page in enumerate(outline['pages'],1):
                notes=ET.fromstring(package.read(f'ppt/notesSlides/notesSlide{number}.xml'))
                saved_text=''.join(v.text or '' for v in notes.findall('.//a:t',ns))
                assert re.sub(r'\s+','',page.get('notes','')) in re.sub(r'\s+','',saved_text),('Outline notes not preserved',page['slideId'])
        usage=trace.get('usage',{})
        cache_details=[]
        for receipt in run.rglob('usage.json'):
            returned=json.loads(receipt.read_text(encoding='utf-8')).get('usage') or {}
            cache_details.append((returned.get('prompt_tokens_details') or returned.get('input_tokens_details') or {}).get('cached_tokens'))
        wall=(datetime.fromisoformat(job['updatedAt'])-datetime.fromisoformat(job['createdAt'])).total_seconds()
        summary['phases'][phase]=dict(projectUrl=args.origin.rstrip('/')+journal['url'],runId=journal['compose'],
            buildId=journal['buildId'],model=journal['model'],pages=4,renderer=trace['polish']['renderer'],
            composeWallSeconds=round(wall,2),providerSeconds=round(sum(a.get('elapsedSeconds',0) for a in attempts),2),
            requests=usage.get('requests'),returnedUsage=usage.get('returnedUsage'),
            authoringPromptMedianCharacters=round(statistics.median(sizes)) if sizes else None,
            authoringMethodsMedianCharacters=round(statistics.median(method_sizes)) if method_sizes else None,
            visualRounds=len(trace['polish']['visualRounds']),repairedPages=trace['polish']['repairedPages'],
            remainingModelIssues=len(trace['polish']['remainingIssues']),nativeChartParts=len(charts),
            chartAndEmbeddedWorkbookMatchSource=True,outlineNotesPreserved=True,
            officeWarnings=sum(i.get('severity')=='warning' for i in trace.get('exportQuality',{}).get('issues',[])),
            originalPassages=sum(v['status']=='found' for reads in trace['polish'].get('sourceLookups',{}).values() for v in reads),
            reportedCachedInputTokens=sum(v for v in cache_details if isinstance(v,(int,float))),
            cacheFieldPresent=sum(v is not None for v in cache_details),cacheFieldMissing=sum(v is None for v in cache_details),
            structuredBlueprintPages=sum(bool(p.get('blueprint')) for p in trace.get('design',{}).get('pages',[])),
            pptxSha256=sha256((dest/'deck.pptx').read_bytes()).hexdigest(),actualOfficePagesVerified=True)
        summary['phases'][phase].update(inputHashes=input_hashes,
            endpointSha256=sha256(saved_design_request['endpoint'].encode()).hexdigest(),
            outlineSha256=sha256(json.dumps(outline,ensure_ascii=False,sort_keys=True).encode()).hexdigest(),
            goalSha256=sha256(trace['goal'].encode()).hexdigest())
    if set(summary['phases'])=={'before','after'}:
        before=summary['phases']['before'];after=summary['phases']['after']
        for key in ('inputHashes','outlineSha256','goalSha256','model','endpointSha256'):
            assert before[key]==after[key],('Comparison input changed',key)
        summary['comparisonInputsVerified']=True
        summary['changePercent']={key:round((after[key]/before[key]-1)*100,2) for key in
            ('composeWallSeconds','providerSeconds','requests','authoringPromptMedianCharacters','authoringMethodsMedianCharacters') if before[key]}
        old_tokens=before['returnedUsage'].get('total_tokens');new_tokens=after['returnedUsage'].get('total_tokens')
        if old_tokens:summary['changePercent']['totalTokens']=round((new_tokens/old_tokens-1)*100,2)
        font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',24)
        canvas=Image.new('RGB',(1640,4*500+60),'#eef0f2');draw=ImageDraw.Draw(canvas)
        for column,phase in enumerate(('before','after')):
            draw.text((column*820+20,12),'优化前' if phase=='before' else '优化后',font=font,fill='#18212b')
            for number in range(1,5):
                image=Image.open(out/phase/f'page-{number:02d}.png').convert('RGB');image.thumbnail((800,450))
                y=60+(number-1)*500;canvas.paste(image,(column*820+10,y));draw.text((column*820+20,y+455),f'P{number:02d}',font=font,fill='#18212b')
        canvas.save(out/'comparison.png')
    refine_file=out/'after-refine-trace.json'
    if refine_file.exists():
        trace=json.loads(refine_file.read_text(encoding='utf-8'))
        journal=json.loads((out/'after.json').read_text(encoding='utf-8'))
        project=root/'aippt-projects'/journal['url'].strip('/').split('/')[-1]
        child_run=project/'ai-runs'/journal['refine'];build=project/'builds'/trace['buildId']
        current=json.loads((project/'upstream-authoring/current.json').read_text(encoding='utf-8'))
        checkpoint=json.loads((child_run/'upstream-studio/run-source.json').read_text(encoding='utf-8'))['source']
        preserved=[]
        for number in (1,2,4):
            previous=project/checkpoint['project']/'svg_output'/f'{number:03d}.svg'
            latest=project/current['project']/'svg_output'/f'{number:03d}.svg'
            assert previous.read_bytes()==latest.read_bytes(),('Non-target SVG changed',number)
            preserved.append(number)
        review_scopes=[]
        for request_file in child_run.rglob('review-model/request.json'):
            payload=json.loads(request_file.read_text(encoding='utf-8'))['payload']
            context=request_parts(payload,'chat-completions')[1];review_scopes.append(context['scope'])
        assert review_scopes and all(scope==['P03'] for scope in review_scopes),review_scopes
        report=build/trace['officeReport'];dest=out/'refined';dest.mkdir(exist_ok=True)
        for number in range(1,5):
            image=report.parent/f'slide-{number:03d}.png';shutil.copyfile(image,dest/f'page-{number:02d}.png')
            if number!=3:
                assert ImageChops.difference(Image.open(out/'after'/f'page-{number:02d}.png').convert('RGB'),Image.open(image).convert('RGB')).getbbox() is None,('Non-target Office page changed',number)
        shutil.copyfile(build/'deck.pptx',dest/'deck.pptx')
        office=json.loads(report.read_text(encoding='utf-8'))
        pdf=next(report.parent/a['file'] for a in office['artifacts'] if a['file'].endswith('.pdf'))
        shutil.copyfile(pdf,dest/'deck.pdf')
        with urllib.request.urlopen(args.origin.rstrip('/')+journal['url']+'api/agent/runs/'+journal['refine'],timeout=30) as response:job=json.load(response)
        summary['supplementalRefinement']=dict(runId=journal['refine'],buildId=trace['buildId'],
            target='P03',reviewScopes=review_scopes,nonTargetSvgPagesPreserved=preserved,
            nonTargetOfficePixelsIdentical=True,frozenEvidenceReused=current['evidenceSha256']==checkpoint['evidenceSha256'],
            actualDeepPathExportCompleted=True,requests=trace['usage']['requests'],returnedUsage=trace['usage']['returnedUsage'],
            wallSeconds=round((datetime.fromisoformat(job['updatedAt'])-datetime.fromisoformat(job['createdAt'])).total_seconds(),2),
            includedInPairedMetrics=False,remainingModelIssues=len(trace['polish']['remainingIssues']))
    (out/'comparison.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(summary,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
