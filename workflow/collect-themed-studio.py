"""Collect actual Office output and editable theme/data evidence, without credentials."""
from pathlib import Path
from io import BytesIO
import json,hashlib,urllib.request,zipfile
from lxml import etree as E
from pptx import Presentation
from PIL import Image,ImageDraw,ImageFont


def main():
    root=Path(__file__).resolve().parents[1];out=root/'experiments/themed-studio-20261201';result=json.loads((out/'result.json').read_text(encoding='utf-8'))
    def get(path):
        with urllib.request.urlopen(result['url']+path,timeout=20) as response:return response.read()
    state=json.loads(get('api/state'));build=state['build']['id'];raw=get('artifacts/'+build+'/deck.pptx');deck=Presentation(BytesIO(raw));assert len(deck.slides)==4
    (out/'final.pptx').write_bytes(raw);(out/'final.pdf').write_bytes(get('artifacts/'+build+'/deck.pdf'))
    chart=next(s.chart for slide in deck.slides for s in slide.shapes if s.has_chart);values=[list(s.values) for s in chart.series];assert values==[[32,51,68,87],[40,50,65,80]],values
    table=next(s.table for slide in deck.slides for s in slide.shapes if s.has_table);assert [table.cell(r,3).text for r in range(1,5)]==['2026']*4
    mapped=next(e for page in state['deck']['slides'] for e in page['elements'] if e['type']=='chart');data=next(d for d in state['datasets'] if d['datasetId']==mapped['dataRef']);assert data['unit']=='万元' and data['synthetic']
    draft=json.loads(get('api/outline'))['draft']['outline'];assert [p.notes_slide.notes_text_frame.text.strip() for p in deck.slides]==[p['notes'].strip() for p in draft['pages']]
    def shapes(items):
        for shape in items:
            yield shape
            if hasattr(shape,'shapes'):yield from shapes(shape.shapes)
    pictures=[s.image for s in shapes(deck.slides[1].shapes) if s._element.tag.rsplit('}',1)[-1]=='pic'];assert any(min(p.size)>=512 for p in pictures)
    ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main'};theme_count=0
    with zipfile.ZipFile(BytesIO(raw)) as archive:
        for name in archive.namelist():
            if name.startswith('ppt/theme/theme') and name.endswith('.xml'):
                part=E.fromstring(archive.read(name));theme_count+=1
                assert part.find('.//a:clrScheme/a:accent1/a:srgbClr',ns).get('val')=='287463'
                assert part.find('.//a:clrScheme/a:accent2/a:srgbClr',ns).get('val')=='AF782E'
                assert part.find('.//a:majorFont/a:ea',ns).get('typeface')=='SimSun'
                assert part.find('.//a:minorFont/a:ea',ns).get('typeface')=='DengXian'
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',20);sheet=Image.new('RGB',(1920,1140),'#E8EDEA');draw=ImageDraw.Draw(sheet)
    for n in range(1,5):
        raw_image=get('artifacts/'+build+f'/slide-{n:03d}.png');(out/f'slide-{n:03d}.png').write_bytes(raw_image);image=Image.open(BytesIO(raw_image)).convert('RGB');image.thumbnail((936,526));x=((n-1)%2)*960+12;y=((n-1)//2)*570+30;sheet.paste(image,(x,y));draw.text((x,y-26),f'{n:02d} / 04',font=font,fill='#193F37')
    sheet.save(out/'final-contact-sheet.png')
    summary={**result,'pptxSha256':hashlib.sha256((out/'final.pptx').read_bytes()).hexdigest(),'nativeChartValues':values,'officeThemePartsVerified':theme_count,'sourceDatasetBound':True,'reportPeriodPreserved':True,'notesMatchOutline':True,'realGeneratedImageReused':True,'masters':len(deck.slide_masters),'layouts':sum(len(m.slide_layouts) for m in deck.slide_masters)}
    (out/'delivery-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':main()
