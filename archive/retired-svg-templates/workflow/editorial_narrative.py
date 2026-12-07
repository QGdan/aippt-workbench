"""Build and publish only editorial-story@2 narrative; render one PowerPoint page."""
import argparse
import base64
from copy import deepcopy
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import posixpath
import shutil
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

from lxml import etree as E
from PIL import Image, ImageDraw, ImageFont

ARCHIVE=Path(__file__).resolve().parents[1]
ROOT=ARCHIVE.parents[1]
sys.path.insert(0,str(ROOT/'app/src'))
from pptflow.runtime import runtime,run,read_json,write_json,write_bytes
from pptflow.agent.native_workspace import tag,apply_template,template_contract
from pptflow.agent.upstream_studio import export_native
from pptflow.agent.mutation import office_write

PACK=ARCHIVE/'app/template-packs/editorial-story'
PUBLIC=ARCHIVE/'app/web/template-library/editorial-story'
TITLE='编辑图文跨页'
REVISION=2
REL='http://schemas.openxmlformats.org/package/2006/relationships'
P='http://schemas.openxmlformats.org/presentationml/2006/main'
R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
CT='http://schemas.openxmlformats.org/package/2006/content-types'


def workspace(pack,text_slot):
    root=E.Element(tag('svg'),nsmap={None:'http://www.w3.org/2000/svg'},width='1280',height='720',viewBox='0 0 1280 720',lang='zh-CN')
    root.attrib.update({'font-family':pack['body'],'data-pptx-master':'editorial-story-light',
        'data-pptx-master-name':'编辑叙事浅色','data-pptx-layout':'narrative','data-pptx-layout-name':TITLE})
    E.SubElement(root,tag('rect'),id='background',x='0',y='0',width='1280',height='720',fill='#FAF3E8',
        attrib={'data-pptx-layer':'master','data-pptx-editable':'false'})
    photo=E.SubElement(root,tag('g'),id='main-photo',attrib={'data-pptx-placeholder':'picture','data-pptx-idx':'0','data-pptx-bounds':'40 48 768 576'})
    E.SubElement(photo,tag('image'),id='main-photo-carrier',x='40',y='48',width='768',height='576',
        href='{{main-photo}}',preserveAspectRatio='xMidYMid slice',attrib={'data-pptx-carrier':'true'})
    samples={}
    for id,kind,box,size,color,font,text in [
        ('kicker','body',(864,58,376,32),16,'#AF432B',pack['body'],'火星探索 / MARS 2020'),
        ('title','title',(864,190,376,165),54,'#352C27',pack['heading'],'毅力号\n着陆前一刻'),
        ('body','body',(864,398,376,178),23,'#352C27',pack['body'],'下降级相机向下拍摄，\n记录毅力号着陆前的瞬间。\n画面中可见吊索、车轮\n与下方的火星地面。'),
        ('caption','body',(40,646,768,49),16,'#79695D',pack['body'],'毅力号火星着陆影像 · 2021 年 2 月 18 日\nCourtesy NASA/JPL-Caltech · PIA24428'),
    ]:
        samples.update(text_slot(root,id,kind,box,size,color,font,text))
    return root,samples,[]


def sample_photo():
    record=read_json(PACK/'sample-assets.json')['assets'][0]
    data=(PACK/record['file']).read_bytes()
    if sha256(data).hexdigest()!=record['sha256']:raise ValueError('Sample photo differs from recorded official source')
    return 'data:image/jpeg;base64,'+base64.b64encode(data).decode()


def fill_sample(root,samples):
    for node in root.iter():
        for token,value in samples.items():
            if node.text=='{{'+token+'}}':node.text=value
        if node.get('href')=='{{main-photo}}':node.set('href',sample_photo())


def notes():
    asset=read_json(PACK/'sample-assets.json')['assets'][0]
    return ('模板视觉演示，不是任务业务来源。新版主标题和正文解释实际照片；旧页文本已更换。\n'
        '唯一照片为 NASA/JPL-Caltech 的毅力号着陆影像 PIA24428；未裁切、未改色。\n'
        '替换照片时同时替换图注与署名，只使用本任务已登记的真实素材。\n'
        'Source: '+asset['sourcePage']+'\nRights: '+asset['usagePolicy']+'\nCredit: '+asset['credit'])


def rels(part):
    return posixpath.join(posixpath.dirname(part),'_rels',posixpath.basename(part)+'.rels')


def replace_ninth_slide(original,single):
    """Import the new slide's native dependency graph; keep all other old parts byte-identical."""
    with ZipFile(original) as archive:entries={n:archive.read(n) for n in archive.namelist()}
    before=dict(entries)
    with ZipFile(single) as archive:incoming={n:archive.read(n) for n in archive.namelist()}
    types=E.fromstring(entries['[Content_Types].xml']);source_types=E.fromstring(incoming['[Content_Types].xml'])
    defaults={n.get('Extension').lower() for n in types if E.QName(n).localname=='Default'}
    overrides={n.get('PartName'):n.get('ContentType') for n in source_types if E.QName(n).localname=='Override'}
    existing_overrides={n.get('PartName') for n in types if E.QName(n).localname=='Override'}
    for node in source_types:
        if E.QName(node).localname=='Default' and node.get('Extension').lower() not in defaults:
            types.append(deepcopy(node));defaults.add(node.get('Extension').lower())
    mapping={'ppt/slides/slide1.xml':'ppt/slides/slide9.xml'}
    copied=set();masters=[]
    def copy(part):
        dest=mapping.setdefault(part,posixpath.join(posixpath.dirname(part),'ed9-'+posixpath.basename(part)))
        if part in copied:return dest
        copied.add(part);entries[dest]=incoming[part]
        if '/slideMasters/' in dest:masters.append(dest)
        if '/'+part in overrides and '/'+dest not in existing_overrides:
            E.SubElement(types,'{'+CT+'}Override',PartName='/'+dest,ContentType=overrides['/'+part]);existing_overrides.add('/'+dest)
        if rels(part) in incoming:
            root=E.fromstring(incoming[rels(part)])
            for node in root:
                if node.get('TargetMode')=='External':continue
                source=posixpath.normpath(posixpath.join(posixpath.dirname(part),node.get('Target')))
                node.set('Target',posixpath.relpath(copy(source),posixpath.dirname(dest)))
            entries[rels(dest)]=E.tostring(root,encoding='utf-8',xml_declaration=True)
        return dest
    copy('ppt/slides/slide1.xml')
    presentation=E.fromstring(entries['ppt/presentation.xml']);relations=E.fromstring(entries['ppt/_rels/presentation.xml.rels'])
    master_list=presentation.find('{'+P+'}sldMasterIdLst')
    for index,master in enumerate(sorted(set(masters))):
        rid='rIdEditorialNarrativeV2Master'+str(index)
        if any(n.get('Id')==rid for n in relations):continue
        E.SubElement(relations,'{'+REL+'}Relationship',Id=rid,Type=R+'/slideMaster',Target=posixpath.relpath(master,'ppt'))
        ident=max([int(n.get('id')) for n in master_list]+[2147483647])+1
        E.SubElement(master_list,'{'+P+'}sldMasterId',id=str(ident),attrib={'{'+R+'}id':rid})
    for name,root in [('ppt/presentation.xml',presentation),('ppt/_rels/presentation.xml.rels',relations),('[Content_Types].xml',types)]:
        entries[name]=E.tostring(root,encoding='utf-8',xml_declaration=True)
    allowed={'ppt/slides/slide9.xml','ppt/slides/_rels/slide9.xml.rels','ppt/presentation.xml','ppt/_rels/presentation.xml.rels','[Content_Types].xml'}
    changed=[n for n,data in before.items() if entries.get(n)!=data]
    assert all(n in allowed or posixpath.basename(n).startswith('ed9-') for n in changed),changed
    return entries,changed


@office_write
def publish(output):
    from pptx import Presentation
    output=Path(output).resolve();output.mkdir(parents=True,exist_ok=True)
    before_image=output/'before.jpg'
    if not before_image.exists():
        saved=ROOT/'experiments/editorial-redesign/before.jpg'
        shutil.copyfile(saved if saved.exists() else PUBLIC/'09.jpg',before_image)
    spec=importlib.util.spec_from_file_location('template_pack_builder',ARCHIVE/'workflow/build-template-packs.py')
    builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
    pack=next(p for p in builder.PACKS if p['id']=='editorial-story')
    root,samples,_=workspace(pack,builder.text_slot);source=E.tostring(root,encoding='unicode')
    assert template_contract('workbench/editorial-story/templates/narrative.svg',source)['slots'][0]['carrierTag']=='image'
    fill_sample(root,samples)
    config=runtime();manifest=read_json(PACK/'pack.json')
    with tempfile.TemporaryDirectory(prefix='editorial-',dir=ROOT/'tmp') as temporary:
        work=Path(temporary);(work/'svg_output').mkdir();(work/'notes').mkdir()
        svg=apply_template(E.tostring(root,encoding='unicode'),'workbench/editorial-story/templates/narrative.svg',source,manifest['theme'])
        (work/'svg_output/001.svg').write_text(svg,encoding='utf-8');(work/'notes/001.md').write_text(notes(),encoding='utf-8')
        deck=export_native(work,config,native=True,theme=manifest['theme'],local_font_metrics=True)
        single=output/'editorial-narrative.pptx';shutil.copyfile(deck,single)
        assert len(Presentation(single).slides)==1
        write_json(work/'edits.json',[])
        render=output/'render'
        if render.exists():raise ValueError('Use a fresh output directory for a new Office render')
        run([config['powershell'],'-NoProfile','-File',ROOT/'app/scripts/render-office.ps1','-InputPptx',single,
            '-OutputDir',render,'-PlanFile',work/'edits.json'],timeout=180)
        shutil.copyfile(render/'slide-001.png',output/'after.png')
        original=PUBLIC/'template.pptx';entries,changed=replace_ninth_slide(original,single)
        combined=work/'template.pptx'
        with ZipFile(combined,'w',ZIP_DEFLATED) as archive:
            for name,data in entries.items():archive.writestr(name,data)
        whole=Presentation(combined);assert len(whole.slides)==10
        ninth=whole.slides[8];assert len([s for s in ninth.shapes if s.shape_type==13 or (s.is_placeholder and s.placeholder_format.type==18)])==1
        image=Image.open(output/'after.png').convert('RGB');image.thumbnail((1280,720));image.save(work/'09.jpg',quality=88,optimize=True)
        sheet=Image.new('RGB',(1920,930),manifest['theme']['colors']['paper']);draw=ImageDraw.Draw(sheet);font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',16)
        preview=read_json(PUBLIC/'preview.json');preview['slides'][8]['title']=TITLE
        preview.update(packRevision=REVISION,sampleAssets='pack:sample-assets.json')
        preview['slides'][8].update(sampleAssetId='nasa-pia24428',sampleOnly=True)
        for index,page in enumerate(preview['slides']):
            file=work/'09.jpg' if index==8 else PUBLIC/f'{index+1:02d}.jpg'
            with Image.open(file) as im:thumb=im.convert('RGB');thumb.thumbnail((464,261))
            x=(index%4)*480+8;y=(index//4)*310+8;sheet.paste(thumb,(x,y));draw.text((x+4,y+269),f'{index+1:02d}  '+page['title'],font=font,fill=manifest['theme']['colors']['ink'])
        sheet.save(work/'overview.png')
        manifest.update(revision=REVISION,sampleAssets='sample-assets.json')
        manifest['layouts'][8].update(title=TITLE,pictureSlot='main-photo',pictureAspectRatio='4:3',pictureFit='cover',sampleOnly=True)
        manifest['provenance']['sampleData']='Other pages: explicitly synthetic. Narrative photo: NASA/JPL-Caltech PIA24428, sample-only; see sample-assets.json.'
        manifest['provenance']['license']='Project-owned layouts; sample photo subject to NASA/JPL-Caltech image use policy in sample-assets.json'
        write_bytes(PACK/'templates/narrative.svg',source.encode())
        write_json(PACK/'pack.json',manifest)
        for name in ('template.pptx','09.jpg','overview.png'):write_bytes(PUBLIC/name,(work/name).read_bytes())
        write_json(PUBLIC/'preview.json',preview)
    report=dict(status='passed',template='editorial-story@2',renderedPages=1,modelCalls=0,
        preservedSlideNumbers=[1,2,3,4,5,6,7,8,10],changedExistingPackageParts=changed,
        samplePhotoSha256=read_json(PACK/'sample-assets.json')['assets'][0]['sha256'],
        pictureSlot=template_contract('workbench/editorial-story/templates/narrative.svg',source)['slots'][0],
        singlePptxSha256=sha256(single.read_bytes()).hexdigest(),publishedPptxSha256=sha256((PUBLIC/'template.pptx').read_bytes()).hexdigest(),
        comparisonLimit='Old page has no photo. New headline/body describe the landing-camera photo instead of whitespace advice. Photo, caption and credit are new; only page composition can be compared, not a same-text/same-photo A/B experiment.',
        oldSnapshots='Historical tasks retain their frozen SVG/pack/resources; revision 1 is not rewritten in task storage.')
    write_json(output/'build.json',report);print(json.dumps(report,ensure_ascii=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',default=str(ROOT/'experiments/editorial-redesign'))
    args=parser.parse_args();publish(args.output)
