"""Collect native template/data proof and actual rendered output, without keys."""
from pathlib import Path
from io import BytesIO
import json,zipfile,re,hashlib,urllib.request
from pptx import Presentation
from PIL import Image,ImageDraw,ImageFont


def main():
    root=Path(__file__).resolve().parents[1];out=root/'experiments/template-studio-20261201'
    result=json.loads((out/'result.json').read_text(encoding='utf-8'));base=result['url']
    def get(path):
        with urllib.request.urlopen(base+path,timeout=30) as response:return response.read()
    state=json.loads(get('api/state'));build=state['build']['id'];deck=get('artifacts/'+build+'/deck.pptx');(out/'final.pptx').write_bytes(deck);(out/'final.pdf').write_bytes(get('artifacts/'+build+'/deck.pdf'))
    mapped=next(e for page in state['deck']['slides'] for e in page['elements'] if e['type']=='chart');data=next(d for d in state['datasets'] if d['datasetId']==mapped['dataRef']);assert data['datasetId']=='data_demo_metrics_1' and data['unit']=='万元' and data['synthetic']
    assert any(e['type']=='image' for e in state['deck']['slides'][0]['elements'])
    p=Presentation(BytesIO(deck));assert len(p.slides)==3
    chart=next(s.chart for page in p.slides for s in page.shapes if s.has_chart);values=[list(s.values) for s in chart.series];assert values==[[32,51,68,87],[40,50,65,80]],values
    table=next(s.table for page in p.slides for s in page.shapes if s.has_table)
    assert len(table.rows)==5 and len(table.columns)==4
    assert [table.cell(r,3).text for r in range(1,5)]==['2026']*4
    assert chart.plots[0].has_data_labels
    layouts=sum(len(master.slide_layouts) for master in p.slide_masters)
    assert len(p.slide_masters)==2 and layouts==3
    draft=json.loads(get('api/outline'))['draft']['outline'];assert [s.notes_slide.notes_text_frame.text.strip() for s in p.slides]==[s['notes'].strip() for s in draft['pages']]
    first_images=[s.image for s in p.slides[0].shapes if s._element.tag.rsplit('}',1)[-1]=='pic'];assert any(min(image.size)>=512 for image in first_images)
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',23);sheet=Image.new('RGB',(1280,2250),'#E9EEF2');draw=ImageDraw.Draw(sheet)
    for n in range(1,4):
        data=get('artifacts/'+build+f'/slide-{n:03d}.png');(out/f'slide-{n:03d}.png').write_bytes(data);image=Image.open(BytesIO(data)).convert('RGB');image.thumbnail((1260,710));y=(n-1)*750;draw.text((12,y+4),f'{n:02d} / 03',font=font,fill='#193746');sheet.paste(image,(10,y+35))
    sheet.save(out/'final-contact-sheet.png')
    journal=json.loads((out/'journal.json').read_text(encoding='utf-8'));job=journal.get('verify') or journal.get('refine') or journal['compose'];trace=json.loads(get('api/agent/runs/'+job+'/trace'));report=trace['polish']
    summary={k:v for k,v in result.items() if k not in ('url','buildId')};summary.update(pptxSha256=hashlib.sha256(deck).hexdigest(),masters=len(p.slide_masters),layouts=layouts,nativeChartValues=values,nativeDataLabels=True,sourceDatasetBound=True,picturePlaceholderMapped=True,reportPeriodColumnPreserved=True,notesUnchanged=True,realGeneratedCoverImage=True,remainingIssues=len(report['remainingIssues']),renderer=report['renderer'])
    (out/'delivery-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
