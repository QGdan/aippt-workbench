"""Collect actual Office pages and inspect editable evidence; never call a model."""
import argparse,csv,io,json,re,shutil,sys,zipfile
from pathlib import Path
from hashlib import sha256
from datetime import datetime
from lxml import etree as E
from PIL import Image,ImageDraw,ImageFont
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app/src'))
from pptflow.compiler import relationships,related_part
from pptflow.audit import chart_data

NS={'p':'http://schemas.openxmlformats.org/presentationml/2006/main','a':'http://schemas.openxmlformats.org/drawingml/2006/main',
    'c':'http://schemas.openxmlformats.org/drawingml/2006/chart','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory',default='experiments/business-demo-20261203')
    parser.add_argument('--label',choices=('initial','final'),default='final')
    args=parser.parse_args();root=Path(__file__).resolve().parents[1];folder=root/args.directory
    journal=json.loads((folder/'journal.json').read_text(encoding='utf-8'));ident=journal.get('currentRun',journal['compose'])
    project=root/'aippt-projects'/journal['url'].strip('/').split('/')[-1]
    from urllib.request import urlopen
    origin='http://127.0.0.1:8080'+journal['url']
    def get(path):
        with urlopen(origin+path,timeout=30) as r:return json.load(r)
    job=get('api/agent/runs/'+ident)
    assert job['status']!='running','Wait for or cancel the active run before collecting artifacts'
    assert journal.get('finalBuildId') or job['status']=='completed',job['status']
    trace=get('api/agent/runs/'+ident+'/trace');build=project/'builds'/journal.get('finalBuildId',trace['buildId'])
    office=build/journal.get('finalOfficeReport',trace['officeReport']);report=json.loads(office.read_text(encoding='utf-8-sig'))
    dest=folder/('archive/initial' if args.label=='initial' else 'final');dest.mkdir(parents=True,exist_ok=True)
    (dest/'trace.json').write_text(json.dumps(trace,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    spec=json.loads((build/'project.json').read_text(encoding='utf-8'));outline=json.loads((folder/'outline.json').read_text(encoding='utf-8'))['outline']
    assert len(spec['deck']['slides'])==len(outline['pages'])==8
    sources={s['sourceId']:s for s in spec['sources']};expected={}
    for name in ('appointments','delays','budget'):
        rows=list(csv.reader((project/sources[name]['path']).read_text(encoding='utf-8-sig').splitlines()))
        expected[name]=dict(categories=[r[0] for r in rows[1:]],names=rows[0][1:],values=[[float(r[i]) for r in rows[1:]] for i in range(1,len(rows[0]))])
    assert sum(expected['budget']['values'][0])==36
    deck=build/'deck.pptx';assert report['sourceUnchanged'] and report['sourceSha256']==sha256(deck.read_bytes()).hexdigest()
    for artifact in report['artifacts']:
        assert sha256((office.parent/artifact['file']).read_bytes()).hexdigest()==artifact['sha256']
    shutil.copyfile(deck,dest/'青岚预约协同试点方案.pptx')
    shutil.copyfile(office.parent/'deck.pdf',dest/'青岚预约协同试点方案.pdf')
    for n in range(1,9):shutil.copyfile(office.parent/f'slide-{n:03d}.png',dest/f'page-{n:02d}.png')
    inventory=[];charts=[];media={};notes_matching=[]
    with zipfile.ZipFile(deck) as package:
        for name in package.namelist():
            if name.startswith('ppt/media/'):
                data=package.read(name)
                try:
                    image=Image.open(io.BytesIO(data)).convert('RGBA');pixels=sha256(image.tobytes()).hexdigest()
                except (OSError,ValueError):pixels=None
                media[name]=dict(sha256=sha256(data).hexdigest(),pixelSha256=pixels)
        for n,page in enumerate(outline['pages'],1):
            part=f'ppt/slides/slide{n}.xml';xml=E.fromstring(package.read(part));rels=relationships(package,part)
            text='\n'.join(xml.xpath('//a:t/text()',namespaces=NS))
            actual_id=spec['deck']['slides'][n-1]['slideId']
            row=dict(slideId=actual_id,outlineSlideId=page['slideId'],pageNumber=n,title=page['title'],nativeTextObjects=len(xml.findall('.//p:sp/p:txBody',NS)),
                groups=len(xml.findall('.//p:grpSp',NS)),customGeometry=len(xml.findall('.//a:custGeom',NS)),presetGeometry=len(xml.findall('.//a:prstGeom',NS)),
                connectors=len(xml.findall('.//p:cxnSp',NS)),pictures=len(xml.findall('.//p:pic',NS)),tables=len(xml.findall('.//a:tbl',NS)),
                chartParts=[],pictureParts=[rels[p.get('{'+NS['r']+'}embed')] for p in xml.findall('.//a:blip',NS) if p.get('{'+NS['r']+'}embed') in rels])
            assert row['nativeTextObjects']>0,('No editable text',n)
            for ref in xml.findall('.//c:chart',NS):
                chart_part=rels[ref.get('{'+NS['r']+'}id')];row['chartParts'].append(chart_part)
                cx=E.fromstring(package.read(chart_part));series=cx.findall('.//c:ser',NS)
                categories=[v.text for v in series[0].findall('.//c:cat//c:pt/c:v',NS)]
                values=[[float(v.text) for v in s.findall('.//c:val//c:pt/c:v',NS)] for s in series]
                match=next((key for key,data in expected.items() if categories==data['categories'] and values==data['values']),None)
                assert match,('Chart differs from uploaded source',chart_part,categories,values)
                external=cx.find('.//c:externalData',NS);assert external is not None,'Chart has no editable workbook'
                embedded=relationships(package,chart_part)[external.get('{'+NS['r']+'}id')]
                chart_data(package,chart_part,dict(categories=categories,series=[dict(name=name,values=v)
                    for name,v in zip(expected[match]['names'],values)]))
                charts.append(dict(slideId=actual_id,outlineSlideId=page['slideId'],pageNumber=n,part=chart_part,sourceId=match,categories=categories,values=values,
                    embeddedWorkbook=embedded,sourceAndWorkbookMatch=True,chartType='line' if cx.find('.//c:lineChart',NS) is not None else 'column'))
            note=E.fromstring(package.read(related_part(package,part,'notesSlide')))
            actual=''.join(note.xpath('//a:t/text()',namespaces=NS));normalize=lambda v:re.sub(r'\s+','',v)
            row['outlineNotesPreserved']=normalize(page['notes']) in normalize(actual)
            notes_matching.append(row['outlineNotesPreserved']);inventory.append(row)
            (dest/f'page-{n:02d}-text.txt').write_text(text,encoding='utf-8')
        budget=E.fromstring(package.read('ppt/slides/slide6.xml'))
        table_rows=[[''.join(cell.xpath('.//a:t/text()',namespaces=NS)) for cell in row.findall('a:tc',NS)] for row in budget.findall('.//a:tbl/a:tr',NS)]
        assert all(any(label in row[0] and str(int(value)) in row[1:] for row in table_rows if len(row)>1)
            for label,value in zip(expected['budget']['categories'],expected['budget']['values'][0])),table_rows
    assert {c['sourceId'] for c in charts}>={'appointments','delays'}
    assert inventory[0]['pictures'] and inventory[1]['pictures'],'Requested illustrations were not placed'
    assert inventory[4]['pictures']==0,'Complex diagram must not be a raster image'
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',22)
    canvas=Image.new('RGB',(1640,4*510+60),'#E9EDEB');draw=ImageDraw.Draw(canvas)
    draw.text((20,12),'青岚预约协同试点方案 · 实际PowerPoint页图',font=font,fill='#183F38')
    for i in range(8):
        image=Image.open(dest/f'page-{i+1:02d}.png').convert('RGB');image.thumbnail((800,450));x=i%2*820+10;y=i//2*510+55
        canvas.paste(image,(x,y));draw.text((x+10,y+454),f'P{i+1:02d} '+outline['pages'][i]['title'],font=font,fill='#183F38')
    canvas.save(dest/'overview.png')
    snapshot_file=project/'codex-authoring/current.json'
    if not snapshot_file.is_file():snapshot_file=project/'upstream-authoring/current.json'
    snapshot=json.loads(snapshot_file.read_text(encoding='utf-8'));assets=[]
    for item in snapshot.get('assets',[]):
        data=Path(item['path']).read_bytes();image=Image.open(io.BytesIO(data)).convert('RGBA');pixels=sha256(image.tobytes()).hexdigest()
        parts=[name for name,value in media.items() if value['sha256']==sha256(data).hexdigest() or value['pixelSha256']==pixels]
        assets.append(dict(assetId=item['assetId'],width=item['width'],height=item['height'],embeddedMediaParts=parts,
            placedOnSlides=[p['slideId'] for p in inventory if set(p['pictureParts'])&set(parts)]))
    roles={}
    for attempt in trace['usage']['attempts']:
        role=attempt['role'];value=roles.setdefault(role,dict(requests=0,usage={}))
        value['requests']+=1
        for key,number in (attempt.get('usage') or {}).items():
            if isinstance(number,(int,float)) and not isinstance(number,bool):value['usage'][key]=value['usage'].get(key,0)+number
    from pptflow.agent.studio_delivery import delivery_receipt
    receipt=delivery_receipt(project,project,outline['pages'],dict(buildId=build.name,renderer='Microsoft PowerPoint',officeReport=str(office.relative_to(build))),scope=set(p['slideId'] for p in outline['pages']))
    polish=trace.get('polish') or {}
    summary=dict(runId=ident,agentStatus=job['status'],buildId=build.name,pages=8,projectUrl=origin,model=journal['mainModel'],imageModel=journal['imageModel'],
        credentialFilesRead=False,requests=trace['usage']['requests'],usageByRole=roles,
        wallSeconds=round((datetime.fromisoformat(job['updatedAt'])-datetime.fromisoformat(job['createdAt'])).total_seconds(),2),
        chartAndEmbeddedWorkbookMatchSources=True,charts=charts,pageInventory=inventory,generatedAssets=assets,
        allOutlineNotesPreserved=all(notes_matching),budgetSourceTotal=36,modelRemainingIssues=polish.get('remainingIssues'),
        modelSuggestions=polish.get('suggestions',[]),finalModelVisualReviews=(job.get('result') or {}).get('visualReviews',[]),stageReviews=trace.get('stageReviews',[]),officeIssues=trace.get('exportQuality',{}).get('issues',[]),
        hostDeliveryEvidence=receipt,nativeEditingStatus='not_yet_exercised',visualReviewStatus='pending_actual_page_inspection')
    (dest/'summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(directory=str(dest),requests=summary['requests'],usageByRole=roles,charts=len(charts),assets=assets,
        notesPreserved=summary['allOutlineNotesPreserved'],remainingIssues=summary['modelRemainingIssues'],officeIssues=summary['officeIssues']),ensure_ascii=False,indent=2))


if __name__=='__main__':main()
