"""Mixed builds exercise ID collisions, pinned conversions, placement and media relations."""
from copy import deepcopy
import base64
from pathlib import Path
import shutil
import tempfile
import unittest
import zipfile
from lxml import etree as E
from pydantic import ValidationError
from pptflow.runtime import APP,read_json,write_json,sha256,init_project,runtime
from pptflow.contracts import Project
from pptflow.compiler import build_project,NS,relationships
from pptflow.audit import inspect_package
from pptflow.adapters.pptx_import import freeze_modules,import_modules,source_viewport,scale_object
from pptflow.preview import preview_project

ROOT=APP.parent

def fixture(folder):
    root=Path(folder)/'project';init_project(root,True)
    spec=read_json(root/'project.json')
    original=read_json(ROOT/'work/revisions/0005/project.json')
    slots=[]
    for aid in ('svg-controlled','svg-picture'):
        asset=deepcopy(next(a for a in original['assetManifest']['assets'] if a['assetId']==aid))
        pointer=read_json(ROOT/'work/assets'/aid/'conversion.json')
        source=ROOT/'work'/asset['path'];target=root/asset['path'];target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
        report_path=ROOT/'work'/pointer['path'];report=read_json(report_path)
        dest=root/Path(pointer['path']).parent
        for name in [*report['files'],'conversion.json']:
            out=dest/name;out.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(report_path.parent/name,out)
        spec['assetManifest']['assets'].append(asset)
        for n in range(2):
            slots.append(dict(id=f'{aid}-{n}',type='svg',assetRef=aid,
                boxPt=dict(x=40+440*n,y=100 if aid=='svg-controlled' else 320,w=410,h=190),
                conversionRef=dict(path=pointer['path'],sha256=pointer['sha256'])))
    # Put modules on the native flow page to retain bound connections and native chart elsewhere.
    spec['deck']['slides'][3]['elements'].extend(slots)
    write_json(root/'project.json',spec)
    return root,spec

class ModuleImport(unittest.TestCase):
    def test_wide_svg_uses_authored_viewport_instead_of_letterboxed_canvas(self):
        with tempfile.TemporaryDirectory() as folder:
            directory=Path(folder)
            # 864x260 fits the 1280x720 measurement frame with 64px horizontal margins.
            write_json(directory/'measured.json',dict(canvas=dict(width=1280,height=720),
                sourceViewBox=dict(x=0,y=0,width=864,height=260),fit=[4/3,0,0,4/3,64,560/3]))
            cw,ch=1280*9525,720*9525
            left,top,width,height=source_viewport(directory,cw,ch)
            scale=min(864*12700/width,260*12700/height)
            self.assertAlmostEqual(width*scale,864*12700)
            self.assertAlmostEqual(height*scale,260*12700)
            shape=E.fromstring(f'<p:sp xmlns:p="{NS["p"]}" xmlns:a="{NS["a"]}"><p:spPr><a:xfrm><a:off x="{round(left+12*12700)}" y="{round(top+25*12700)}"/><a:ext cx="3098800" cy="1498600"/></a:xfrm></p:spPr><p:txBody><a:p><a:r><a:rPr sz="2300"/></a:r></a:p></p:txBody></p:sp>')
            scale_object(shape,scale,(left,top))
            self.assertEqual(shape.find('p:spPr/a:xfrm/a:off',NS).attrib,dict(x=str(12*12700),y=str(25*12700)))
            self.assertEqual(shape.find('.//a:rPr',NS).get('sz'),'2300')

    def test_svg_contract_requires_explicit_version_and_asset_type(self):
        # Keep the SVG contract fixture independent of the current deck's content.
        source=ROOT/'work/revisions/0005/project.json'
        spec=read_json(source)
        row=next(e for s in spec['deck']['slides'] for e in s['elements'] if e['type']=='svg')
        row.pop('conversionRef')
        with self.assertRaises(ValidationError):Project.model_validate(spec)
        spec=read_json(source)
        row=next(e for s in spec['deck']['slides'] for e in s['elements'] if e['type']=='svg')
        row['assetRef']='village'
        with self.assertRaisesRegex(ValidationError,'svg requires svg asset'):Project.model_validate(spec)

    def test_mixed_build_repeated_modules_and_frozen_media(self):
        with tempfile.TemporaryDirectory() as folder:
            root,spec=fixture(folder);result=build_project(root,runtime());dest=root/'builds'/result['buildId']
            mapping=read_json(dest/'object-map.json');checks=inspect_package(dest/'deck.pptx',spec,mapping)
            self.assertEqual(checks['counts']['svg'],4);self.assertEqual(checks['counts']['svg-image'],2)
            self.assertEqual(len(checks['charts']),1);self.assertEqual(checks['counts']['connector'],2)
            entries=[v for v in mapping['slides'][3]['elements'].values() if v['type']=='svg']
            preview_project(root,runtime(),result['buildId'])
            preview=read_json(dest/'preview/preview-input.json')
            for entry in entries:
                svg=E.fromstring(base64.b64decode(preview['modules'][entry['module']['reportSha256']].split(',',1)[1]))
                frame=list(map(float,svg.get('viewBox').split()))
                source=entry['sourceViewportEmu'];canvas=entry['moduleCanvasEmu']
                self.assertAlmostEqual(frame[0]/1280,source['x']/canvas['width'])
                self.assertAlmostEqual(frame[1]/720,source['y']/canvas['height'])
                self.assertAlmostEqual(frame[2]/frame[3],source['width']/source['height'])
            ids=[c['shapeId'] for v in entries for c in v['children']]
            self.assertEqual(len(ids),len(set(ids)))
            with zipfile.ZipFile(dest/'deck.pptx') as archive:
                media=[r for v in entries for r in v['relationships']]
                self.assertEqual(len(media),2);self.assertNotEqual(media[0]['id'],media[1]['id'])
                self.assertNotEqual(media[0]['targetPart'],media[1]['targetPart'])
                self.assertEqual(archive.read(media[0]['targetPart']),archive.read(media[1]['targetPart']))
                for v in entries:
                    transform=v['groupTransform'];self.assertEqual(v['removedCanvasShapeIds'],[2])
                    scale_x=int(transform['ext']['cx'])/int(transform['chExt']['cx'])
                    scale_y=int(transform['ext']['cy'])/int(transform['chExt']['cy'])
                    self.assertAlmostEqual(scale_x,scale_y,places=6)
                    self.assertTrue(all(c['name'].startswith(v['name']+'/') for c in v['children']))
                    rootxml=E.fromstring(archive.read('ppt/slides/slide4.xml'))
                    group=rootxml.xpath('.//p:grpSp[p:nvGrpSpPr/p:cNvPr[@name=$name]]',namespaces=NS,name=v['name'])[0]
                    self.assertEqual(group.find('p:grpSpPr/a:xfrm/a:ext',NS).attrib,
                                     group.find('p:grpSpPr/a:xfrm/a:chExt',NS).attrib)
                    if v['module']['assetId']=='svg-controlled':
                        title=next(c for c in v['children'] if c['sourceId']=='title')
                        tx=group.xpath('.//p:sp[p:nvSpPr/p:cNvPr[@name=$name]]',namespaces=NS,name=title['name'])[0]
                        # The source title is 20 pt. Geometry-only grouping leaves it unscaled.
                        self.assertEqual(int(tx.find('.//a:rPr',NS).get('sz')),round(2000*v['uniformScale']))
            frozen=next(r for r in read_json(dest/'resources.json') if r['kind']=='svg-conversion' and r['path'].endswith('module.pptx'))
            before=sha256(dest/frozen['path'])
            # A changed latest pointer cannot alter an explicitly pinned build input.
            write_json(root/'assets/svg-controlled/conversion.json',{'path':'absent','sha256':'0'*64})
            state=read_json(root/'manifest.json');state['currentBuild']=result['buildId'];write_json(root/'manifest.json',state)
            row=next(e for e in spec['deck']['slides'][3]['elements'] if e['type']=='svg')
            row['conversionRef']['sha256']='0'*64;write_json(root/'project.json',spec)
            with self.assertRaisesRegex(ValueError,'report hash mismatch'):build_project(root,runtime())
            self.assertEqual(read_json(root/'manifest.json')['currentBuild'],result['buildId'])
            self.assertEqual(sha256(dest/frozen['path']),before)

    def test_tampered_module_and_external_relationship_are_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root,spec=fixture(folder);model=Project.model_validate(spec)
            picture=next(e for e in spec['deck']['slides'][3]['elements'] if e.get('assetRef')=='svg-picture')
            reportpath=root/picture['conversionRef']['path'];module=reportpath.parent/'module.pptx'
            with zipfile.ZipFile(module) as archive:parts={n:archive.read(n) for n in archive.namelist()}
            relpart='ppt/slides/_rels/slide1.xml.rels';tree=E.fromstring(parts[relpart])
            rel=next(r for r in tree if r.get('Type').endswith('/image'))
            rel.set('TargetMode','External');rel.set('Target','https://example.invalid/image.png')
            parts[relpart]=E.tostring(tree)
            with zipfile.ZipFile(module,'w',zipfile.ZIP_DEFLATED) as archive:
                for n,data in parts.items():archive.writestr(n,data)
            with self.assertRaisesRegex(ValueError,'file hash mismatch'):freeze_modules(root,root/'frozen',model,[])
            report=read_json(reportpath);report['files']['module.pptx']=sha256(module);write_json(reportpath,report)
            for e in spec['deck']['slides'][3]['elements']:
                if e.get('assetRef')=='svg-picture':e['conversionRef']['sha256']=sha256(reportpath)
            write_json(root/'project.json',spec)
            with self.assertRaisesRegex(ValueError,'Unsupported module relationship'):build_project(root,runtime())

if __name__=='__main__':unittest.main()
