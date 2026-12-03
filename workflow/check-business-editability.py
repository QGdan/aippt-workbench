"""Edit the actual deck in an isolated PowerPoint copy, save/reopen, verify charts and objects."""
import argparse,json,shutil,sys,tempfile,zipfile,io
from pathlib import Path
from hashlib import sha256
from PIL import Image,ImageChops
from openpyxl import load_workbook
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app/src'))
from pptflow.compiler import edit_plan,relationships
from pptflow.runtime import APP,runtime,run,write_json
from pptflow.agent.mutation import office_write
from lxml import etree as E

NS={'c':'http://schemas.openxmlformats.org/drawingml/2006/chart','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships',
    'p':'http://schemas.openxmlformats.org/presentationml/2006/main'}


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--directory',default='experiments/business-demo-20261203')
    parser.add_argument('--label',choices=('initial','final'),default='final');args=parser.parse_args()
    root=Path(__file__).resolve().parents[1];folder=root/args.directory;dest=folder/('archive/initial' if args.label=='initial' else 'final')
    summary=json.loads((dest/'summary.json').read_text(encoding='utf-8'));project=root/'aippt-projects'/summary['projectUrl'].rstrip('/').split('/')[-1]
    build=project/'builds'/summary['buildId'];spec=json.loads((build/'project.json').read_text(encoding='utf-8'));mapping=json.loads((build/'object-map.json').read_text(encoding='utf-8'))
    original=build/'deck.pptx';original_hash=sha256(original.read_bytes()).hexdigest()
    probe=Path(tempfile.mkdtemp(prefix='ppt-edit-',dir=root/'tmp'));source=probe/'source.pptx';shutil.copyfile(original,source)
    plan=[p for p in edit_plan(spec,mapping) if p['kind'] in ('text','table','chart','image')]
    for op in plan:
        if op['kind']=='text':op['value']='验'  # Fit the original frame; the probe must not manufacture overflow.
    slide=spec['deck']['slides'][4];entries=mapping['slides'][4]['elements']
    candidates=[e for e in slide['elements'] if e['type']=='text' and e['id']!='headline' and any(w in e.get('text','') for w in ('核验资料','检查容量','候补安排','补齐资料')) and len(e.get('text',''))<30]
    exact=('受理核验资料','调度检查容量','核验资料','检查容量','候补安排','补齐资料')
    target=next((e for e in candidates if e['text'] in exact),candidates[0])
    binding=entries[target['id']]
    plan.append(dict(kind='text',slide=5,name=binding['name'],path=binding['path'],value='核验编辑'))
    pns={'p':'http://schemas.openxmlformats.org/presentationml/2006/main'}
    with zipfile.ZipFile(original) as package:
        xml=E.fromstring(package.read('ppt/slides/slide5.xml'))
        group=next(g for g in xml.findall('.//p:spTree/p:grpSp',pns)
            if int(g.find('p:nvGrpSpPr/p:cNvPr',pns).get('id'))==binding['path'][0])
        node=group.find('p:nvGrpSpPr/p:cNvPr',pns)
        plan.append(dict(kind='svg-group',slide=5,name=node.get('name'),path=[int(node.get('id'))],anchorId=binding['path'][-1],delta=3))
    assert sum(p['kind']=='chart' for p in plan)>=2 and any(p['kind']=='image' for p in plan)
    write_json(probe/'edit-plan.json',plan)
    @office_write
    def exercise():
        return run([runtime()['powershell'],'-NoProfile','-File',APP/'scripts/render-office.ps1',
            '-InputPptx',source,'-OutputDir',probe/'render','-PlanFile',probe/'edit-plan.json','-MapFile',build/'object-map.json'],timeout=240)
    result=exercise();(probe/'command.log').write_text(result.stdout+result.stderr,encoding='utf-8')
    report=json.loads((probe/'render/office-result.json').read_text(encoding='utf-8-sig'))
    assert report['status']=='completed' and report['sourceUnchanged']
    assert all(e['passed'] for e in report['edits'])
    assert sha256(original.read_bytes()).hexdigest()==original_hash
    with zipfile.ZipFile(probe/'render/edited.pptx') as package:
        for op in (p for p in plan if p['kind']=='chart'):
            chart=next(c for c in summary['charts'] if c['slideId']==spec['deck']['slides'][op['slide']-1]['slideId'])
            # PowerPoint can renumber chart parts on SaveCopyAs; follow the actual relation.
            slide_part=f"ppt/slides/slide{op['slide']}.xml";slide_xml=E.fromstring(package.read(slide_part))
            node=next(n for n in slide_xml.findall('.//p:cNvPr',NS)
                if int(n.get('id'))==op['path'][-1]) if op.get('path') else next(n for n in slide_xml.findall('.//p:cNvPr',NS) if n.get('name')==op['name'])
            ref=node.getparent().getparent().find('.//c:chart',NS)
            chart_part=relationships(package,slide_part)[ref.get('{'+NS['r']+'}id')]
            xml=E.fromstring(package.read(chart_part));series=xml.findall('.//c:ser',NS)
            values=[[float(v.text) for v in s.findall('.//c:val//c:pt/c:v',NS)] for s in series]
            assert [s[0] for s in values]==op['values'],('Saved chart cache did not change',chart['part'])
            for old,new in zip(chart['values'],values):assert old[1:]==new[1:],'Non-target chart values changed'
            external=xml.find('.//c:externalData',NS);part=relationships(package,chart_part)[external.get('{'+NS['r']+'}id')]
            wb=load_workbook(io.BytesIO(package.read(part)),read_only=True,data_only=True)
            actual=[wb.active.cell(2,i+2).value for i in range(len(op['values']))];wb.close()
            assert actual==op['values'],('Saved embedded worksheet did not change',part,actual)
    # Untouched pages remain visually identical after opening/saving the validation copy.
    edited_pages={p['slide'] for p in plan};unchanged=[]
    for n in set(range(1,9))-edited_pages:
        a=Image.open(dest/f'page-{n:02d}.png').convert('RGB');b=Image.open(probe/f'render/edited-{n:03d}.png').convert('RGB')
        assert ImageChops.difference(a,b).getbbox() is None,('Untouched page pixels changed',n)
        unchanged.append(n)
    output=folder/'editability';output.mkdir(exist_ok=True)
    for name in ('office-result.json','edited.pptx','edited.pdf'):shutil.copyfile(probe/'render'/name,output/name)
    for n in {3,4,5}:shutil.copyfile(probe/f'render/edited-{n:03d}.png',output/f'edited-page-{n:02d}.png')
    checked=dict(status='passed',software='Microsoft PowerPoint COM + embedded Excel workbook',
        sourcePptxUnchanged=True,sourceSha256=original_hash,edits=report['edits'],chartCachesAndEmbeddedWorkbooksChanged=True,
        untargetedChartValuesPreserved=True,untouchedPagePixelsPreserved=sorted(unchanged),
        notes='Validation copy only. Original production PPTX/PDF are delivered separately. Connector automatic rerouting was not exercised.')
    write_json(output/'summary.json',checked)
    summary['nativeEditingStatus']='saved_reopened_and_verified_in_PowerPoint';summary['editingEvidence']='../editability/summary.json';write_json(dest/'summary.json',summary)
    print(json.dumps(checked,ensure_ascii=False,indent=2))


if __name__=='__main__':main()
