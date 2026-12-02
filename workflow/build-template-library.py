"""Export official template workspaces and make overviews from actual Office pages."""
from pathlib import Path
import json,sys,shutil,base64
from uuid import uuid4
from lxml import etree as E
from PIL import Image,ImageDraw,ImageFont
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'app/src'))
from pptflow.runtime import runtime,run,write_json,write_bytes
from pptflow.agent.mutation import office_write


@office_write
def main():
    config=runtime();vendor=ROOT/'app/vendor/ppt-master';public=ROOT/'app/web/template-library';public.mkdir(exist_ok=True)
    output=ROOT/'tmp/template-library';output.mkdir(parents=True,exist_ok=True);write_json(output/'edits.json',[])
    entries=[];font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',18)
    for id,title,description in [('presentation_core','通用演示','标题、论证、流程、数据图表与表格等20种原生版式。'),('editorial_bleed','图文叙事','主视觉、图文分栏、引述与收束等10种原生版式。')]:
        deck=public/(id+'.pptx');source=vendor/'templates/layouts'/id
        image=Path(sys.argv[1]) if len(sys.argv)>1 else public/'sample-visual.png'
        if image.is_file():
            workspace=output/(id+'-workspace');shutil.copytree(source,workspace,dirs_exist_ok=True)
            uri='data:image/png;base64,'+base64.b64encode(image.read_bytes()).decode()
            for file in (workspace/'templates').glob('*.svg'):
                tree=E.parse(str(file))
                for node in tree.xpath('//*[local-name()="image"]'):node.set('href',uri)
                file.write_bytes(E.tostring(tree,encoding='utf-8',xml_declaration=True))
            source=workspace
        run_folder=output/id/uuid4().hex[:8];run_folder.mkdir(parents=True);images=run_folder/'render'
        generated=run_folder/'preview.pptx'
        run([config['python'],'-X','utf8',vendor/'scripts/template_preview_pptx.py',source,'-o',generated],timeout=180)
        write_bytes(deck,generated.read_bytes())
        run([config['powershell'],'-NoProfile','-File',ROOT/'app/scripts/render-office.ps1','-InputPptx',deck,'-OutputDir',images,'-PlanFile',output/'edits.json'],timeout=180)
        pages=sorted(images.glob('slide-*.png'));assert pages
        sheet=Image.new('RGB',(1920,((len(pages)+3)//4)*302),'#E9EEF2');draw=ImageDraw.Draw(sheet)
        for i,file in enumerate(pages):
            image=Image.open(file).convert('RGB');image.thumbnail((464,261));x=(i%4)*480+8;y=(i//4)*302+8;sheet.paste(image,(x,y));draw.text((x+4,y+266),str(i+1).zfill(2),font=font,fill='#243C4C')
        sheet.save(public/(id+'.png'))
        entries.append(dict(id=id,title=title,description=description,pages=len(pages),overview=f'/template-library/{id}.png',download=f'/template-library/{id}.pptx',source=f'templates/layouts/{id}',renderer='Microsoft PowerPoint',editable=True))
    write_json(public/'catalog.json',dict(templates=entries));print(json.dumps(dict(status='passed',templates=entries),ensure_ascii=False))


if __name__=='__main__':main()
