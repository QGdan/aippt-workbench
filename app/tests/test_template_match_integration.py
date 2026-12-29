"""A one-page template-first workflow integration that makes no model calls."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from pptx import Presentation

APP = Path(__file__).resolve().parents[1]
ROOT = APP.parent
sys.path.insert(0, str(APP/'src'))
from pptflow.agent.codex_tools import PptTools, MatchedTemplatePage
from pptflow.agent.goal import GoalRequest
from pptflow.agent.routes import resolve_route
from pptflow.agent.tools import ToolContext
from pptflow.agent.upstream_studio import StudioDirection
from pptflow.ingest.service import ingest_project
from pptflow.planning.draft import source_fingerprint
from pptflow.runtime import read_json, write_json, sha256
from pptflow.template_match import match_outline, freeze_layouts
from pptflow.workbench import ModelSession, Workbench, start_project
from pptflow.checks import check_presentation


class TemplateMatchIntegration(unittest.TestCase):

    def test_selected_suite_requires_real_source_page_and_local_chart_region(self):
        from hashlib import sha256 as digest
        from io import BytesIO
        from unittest.mock import Mock
        from lxml import etree as E
        from PIL import Image
        from pptx.dml.color import RGBColor
        from pptx.enum.shapes import MSO_SHAPE
        from pptx.util import Pt
        from pptflow import template_library as library, template_match as matcher
        from pptflow.agent.template_adaptation import compose,validate_page,validate_matched_objects
        from pptflow.agent.native_template import NS
        from pptflow.agent.native_workspace import materialize_objects
        from pptflow.agent.upstream_studio import export_native

        page=dict(slideId='P01',title='Sales',visualSuggestion='\u6298\u7ebf\u56fe',
                  sourceIds=['data'],bullets=['A','B'])
        content=dict(pages=[page])
        req=GoalRequest(goal='Sales',mode='create',driver='codex',workflowRef='presentation@25',
                        templateId='quark-sample',route='template-fill')
        spec=Mock()
        spec.model_dump.return_value=dict(sources=[dict(sourceId='data',path='data.csv')],assetManifest=dict(assets=[]))
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp); original=folder/'original.pptx'
            deck=Presentation();deck.slide_width=Pt(960);deck.slide_height=Pt(540)
            slide=deck.slides.add_slide(deck.slide_layouts[6])
            master=slide.slide_layout.slide_master
            master.background.fill.solid();master.background.fill.fore_color.rgb=RGBColor.from_string('347C8A')
            slide.slide_layout._element.cSld.set('name','Local region fixture layout')
            slide.background.fill.solid();slide.background.fill.fore_color.rgb=RGBColor.from_string('D1E3EC')
            header=slide.shapes.add_textbox(Pt(10),Pt(15),Pt(180),Pt(20));header.text='Original section header'
            logo_stream=BytesIO();Image.new('RGB',(3,6),'blue').save(logo_stream,format='PNG');logo_stream.seek(0)
            logo=slide.shapes.add_picture(logo_stream,Pt(810),Pt(16),Pt(36),Pt(42))
            stripe=slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,Pt(0),Pt(515),Pt(960),Pt(25))
            footer=slide.shapes.add_textbox(Pt(12),Pt(512),Pt(100),Pt(16));footer.text='Unbound footer'
            group=slide.shapes.add_group_shape()
            title=group.shapes.add_textbox(Pt(260),Pt(22),Pt(240),Pt(30));title.text='Sample headline'
            suffix=group.shapes.add_textbox(Pt(507),Pt(22),Pt(30),Pt(30));suffix.text='Demo'
            animation_anchor=slide.shapes.add_textbox(Pt(560),Pt(300),Pt(42),Pt(18));animation_anchor.text='A'
            timing=E.SubElement(slide._element,'{'+NS['p']+'}timing')
            builds=E.SubElement(timing,'{'+NS['p']+'}bldLst')
            for target in (title,animation_anchor):
                E.SubElement(builds,'{'+NS['p']+'}bldP',spid=str(target.shape_id),grpId='0')
            sample=slide.shapes.add_textbox(Pt(192),Pt(106),Pt(274),Pt(42));sample.text='Replace only this sample'
            badge=slide.shapes.add_shape(MSO_SHAPE.OVAL,Pt(208),Pt(122),Pt(18),Pt(18));badge.name='Foreground badge'
            deck.save(original)
            (folder/'overview.png').write_bytes(b'overview')
            write_json(folder/'preview.json',dict(slides=[dict(image='sample.jpg')]))
            profile=dict(sourceSlide=1,matchRole='text',bodyCount=1,textRoles={str(sample.shape_id):'body'},
                         replaceableShapeIds=[sample.shape_id,footer.shape_id,animation_anchor.shape_id],protectedTopLevelShapeIds=[header.shape_id,logo.shape_id,stripe.shape_id,badge.shape_id],
                         textBoxOverrides=[dict(shapeId=footer.shape_id,widthPt=185)])
            pack=dict(id=req.templateId,title='Example',revision=3,mode='native-pptx',layouts=[],
                      nativePptx='original.pptx',provenance=dict(runtime=True,sourceResourceId='sample'),
                      theme=dict(colors=dict(tertiary='#765432',soft='#FEDCBA')),
                      adaptation=dict(canvas=[1280,720],pages=[profile],sourceSha256=digest(original.read_bytes()).hexdigest()))
            with (patch.object(matcher,'load_project',return_value=spec),patch.object(matcher,'manifests',return_value=[pack]),
                  patch.object(matcher,'public_folder',return_value=folder),patch.object(library,'manifests',return_value=[pack]),
                  patch.object(library,'public_folder',return_value=folder),patch.object(library,'pack_folder',return_value=folder)):
                plan=match_outline(folder,content,req.templateId,req.route)
                self.assertIsNone(plan['pages'][0]['selected'])
                with self.assertRaisesRegex(ValueError,'P01'):
                    freeze_layouts(folder,content,req)
                pinned=req.model_copy(update={'layoutFamily':req.templateId,'layoutOverrides':{'P01':1}})
                with self.assertRaisesRegex(ValueError,'P01'):
                    freeze_layouts(folder,content,pinned)
                explicit=req.model_copy(update={'layoutFamily':req.templateId,'layoutOverrides':{'P01':None}})
                frozen,selection=freeze_layouts(folder,content,explicit)
                self.assertEqual(frozen,[]);self.assertIsNone(selection['P01']['sourceSlide'])
                self.assertTrue(selection['P01']['locked'])
                self.assertEqual(resolve_route(explicit,frozen)['id'],'svg-native')
                _,text_sel=freeze_layouts(folder,dict(pages=[dict(page,visualSuggestion='Text')]),req)
                self.assertEqual(text_sel['P01']['sourceSlide'],1)
                profile['contentBox']=[0,0,1280,720]
                with self.assertRaisesRegex(ValueError,'P01'):
                    freeze_layouts(folder,content,req)
                profile['contentBox']=[200,100,650,360]
                profile['foregroundText']=[dict(shapeId=title.shape_id,groupPath=[group.shape_id],role='title',action='rewrite'),
                    dict(shapeId=suffix.shape_id,groupPath=[group.shape_id],role='sample-suffix',action='clear')]
                strict_req=req.model_copy(update={'strictRegionSlides':['P01']})
                _,strict=freeze_layouts(folder,content,strict_req)
                self.assertEqual(strict['P01']['sourceTextPolicy'],'strict-region')
                frozen,selection=freeze_layouts(folder,content,req)
                self.assertEqual(selection['P01']['sourceSlide'],1)
                self.assertEqual(selection['P01']['localOverlayBox'],profile['contentBox'])
                self.assertFalse(selection['P01']['locked'])
                self.assertEqual(freeze_layouts(folder,content,pinned)[1]['P01']['sourceSlide'],1)

            # Exercise the native template page contract, not the independent page composer.
            value=MatchedTemplatePage(slideId='P01',sourceSlide=1,texts=[dict(shapeId=animation_anchor.shape_id,text='A')],replaceShapeIds=[sample.shape_id],
                explanation='Replace declared body with editable chart',
                svg='<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720"><g data-workbench-object="trend"/><g id="tag" data-pptx-bounds="235 360 65 24"><rect x="235" y="360" width="65" height="24" fill="#A15CEA"/></g></svg>',
                nativeObjects=[dict(id='trend',kind='chart',dataRef='sales',box=dict(x=260,y=150,w=400,h=160))])
            from pptflow.agent.native_template import TextFill
            chosen=selection['P01']
            self.assertEqual(chosen['sourceTextPolicy'],'declared-foreground')
            self.assertEqual(chosen['foregroundText'],profile['foregroundText'])
            self.assertEqual(chosen['textRoles'][str(title.shape_id)],'title')
            self.assertIn('boxPt',chosen['titleGuide'])
            # Historical selections lack a policy; an explicit strict comparison must still behave identically.
            old={k:v for k,v in chosen.items() if k not in ('foregroundText','sourceTextPolicy')}
            validate_matched_objects(frozen[0],value,profile,selection=strict['P01'])
            validate_matched_objects(frozen[0],value,profile,selection=old)
            with self.assertRaisesRegex(ValueError,'P01'):
                validate_matched_objects(frozen[0],value,profile,selection=chosen)
            value.texts=[TextFill(shapeId=title.shape_id,text='Actual sales'),TextFill(shapeId=suffix.shape_id,text=''),*value.texts]
            # Even without an overlay, the role-aware path must not discard an animation target/tree.
            no_overlay=dict(chosen);no_overlay.pop('localOverlayKind')
            unsafe=value.model_copy(update={'replaceShapeIds':[animation_anchor.shape_id],'svg':'','nativeObjects':[], 'texts':value.texts[:2]})
            for stage in ('author','compose'):
                with self.subTest(stage=stage),self.assertRaisesRegex(ValueError,'动画'):
                    if stage=='author':validate_matched_objects(frozen[0],unsafe,profile,selection=no_overlay)
                    else:compose(frozen[0],[dict(unsafe.model_dump(),layoutSelection=no_overlay,explicitObjects=True)],folder/'blocked-animation')
            for restricted in [strict['P01'],old]:
                with self.assertRaisesRegex(ValueError,'P01'):
                    validate_matched_objects(frozen[0],value,profile,selection=restricted)
            for bad in [dict(profile['foregroundText'][1],groupPath=[]),
                        dict(profile['foregroundText'][1],groupPath=[],shapeId=logo.shape_id)]:
                stale=dict(profile,foregroundText=[profile['foregroundText'][0],bad])
                with self.assertRaisesRegex(ValueError,'P01'):
                    validate_matched_objects(frozen[0],value,stale,selection=dict(chosen,foregroundText=stale['foregroundText']))
            with self.assertRaisesRegex(ValueError,'P01'):
                validate_matched_objects(dict(frozen[0],adaptation=dict(frozen[0]['adaptation'],sourceSha256='0'*64)),value,profile,selection=chosen)
            with self.assertRaisesRegex(ValueError,'P01'):
                validate_matched_objects(frozen[0],value,dict(profile,protectedTopLevelShapeIds=[group.shape_id]),selection=chosen)
            with self.assertRaisesRegex(ValueError,'P01'):
                validate_matched_objects(frozen[0],value.model_copy(update={'texts':[value.texts[0],TextFill(shapeId=suffix.shape_id,text='Keep demo')]}),profile,selection=chosen)
            validate_matched_objects(frozen[0],value,profile,selection=chosen)
            with self.assertRaisesRegex(ValueError,'P01'):
                validate_matched_objects(frozen[0],value.model_copy(update={'svg':'','nativeObjects':[]}),profile,selection=chosen)
            with self.assertRaisesRegex(ValueError,'P01'):
                validate_matched_objects(frozen[0],value.model_copy(update={'replaceShapeIds':[sample.shape_id,footer.shape_id]}),profile,selection=chosen)
            outside=value.model_copy(update={'texts':[*value.texts,TextFill(shapeId=footer.shape_id,text='Wrong footer')]})
            with self.assertRaisesRegex(ValueError,'区外'):
                validate_matched_objects(frozen[0],outside,profile,selection=chosen)
            validate_page(frozen[0],value,explicit_objects=True)
            self.assertIn('data-pptx-bounds',value.svg)
            fill={**value.model_dump(mode='json'),'explicitObjects':True,'layoutSelection':selection['P01']}
            # Run the real native-object binding and canonical offline SVG→PPTX exporter.
            project=folder/'overlay';(project/'svg_output').mkdir(parents=True);(project/'notes').mkdir()
            (project/'notes/001.md').write_text('Local fixture',encoding='utf8')
            config={'python':sys.executable}
            dataset=dict(datasetId='sales',categories=['A','B'],series=[dict(name='Sales',values=[2,5])])
            svg=materialize_objects(value.svg,value.nativeObjects,[dataset],project,config)
            (project/'svg_output/001.svg').write_text(svg,encoding='utf8')
            chart_file=export_native(project,config,native=True,local_font_metrics=True)
            overlay=Presentation(chart_file);chart=next(s for s in overlay.slides[0].shapes if s.has_chart)
            built=compose(frozen[0],[fill],folder/'composed',chart_file,[1],strict_geometry=True)
            reopened=Presentation(built).slides[0];src=Presentation(original).slides[0]
            def canonical(element):return E.tostring(element,method='c14n',exclusive=True)
            self.assertEqual(canonical(reopened._element.find('p:cSld/p:bg',NS)),canonical(src._element.find('p:cSld/p:bg',NS)))
            self.assertEqual(canonical(reopened.slide_layout._element),canonical(src.slide_layout._element))
            self.assertEqual(canonical(reopened.slide_layout.slide_master._element),canonical(src.slide_layout.slide_master._element))
            self.assertNotEqual(reopened._element.get('showMasterSp'),'0')
            self.assertEqual([shape.name for shape in list(reopened.shapes)[:4]],
                             [header.name,logo.name,stripe.name,footer.name])
            for expected,actual in zip(list(src.shapes)[:4],list(reopened.shapes)[:4]):
                self.assertEqual(canonical(actual._element),canonical(expected._element))
            self.assertEqual(reopened.shapes[1].image.blob,src.shapes[1].image.blob)
            recovered=next(s for s in reopened.shapes if s.shape_id==group.shape_id)
            self.assertEqual([s.text for s in recovered.shapes],['Actual sales',''])
            # Erasing only text nodes makes the two groups identical: no geometry, run styling or IDs changed.
            from copy import deepcopy
            def without_text(node):
                node=deepcopy(node)
                for leaf in node.iter('{'+NS['a']+'}t'):leaf.text=None
                return canonical(node)
            self.assertEqual(without_text(recovered._element),without_text(group._element))
            self.assertEqual(canonical(reopened._element.find('p:timing',NS)),canonical(timing))
            # The retained foreground artwork may cross the slot. Do not cover it with the chart.
            self.assertEqual(canonical(reopened.shapes[-1]._element),canonical(src.shapes[-1]._element))
            self.assertFalse(any(s.has_text_frame and s.text==sample.text for s in reopened.shapes))
            data_chart=next(shape.chart for shape in reopened.shapes if shape.has_chart)
            self.assertEqual(tuple(data_chart.series[0].values),(2,5))
            # Arbitrary localized SVG artwork also survived real conversion as a native shape.
            from pptflow.office_bridge import walk_native_shapes
            tags=[shape for shape,_,_,_ in walk_native_shapes(reopened.shapes)
                  if shape._element.xpath('.//a:solidFill/a:srgbClr[@val="A15CEA"]')]
            self.assertEqual(len(tags),1);self.assertEqual(tags[0].left,Pt(235*.75))
            self.assertEqual(digest(original.read_bytes()).hexdigest(),pack['adaptation']['sourceSha256'])
            # A box is not a free foreground layer when there is still artwork underneath it.
            with self.assertRaisesRegex(ValueError,'P01'):
                compose(frozen[0],[dict(fill,replaceShapeIds=[],texts=[*fill['texts'],dict(shapeId=sample.shape_id,text=sample.text)])],
                        folder/'occupied-no-anchor',chart_file,[1],strict_geometry=True)
            chart.left=Pt(0);overlay.save(chart_file)
            with self.assertRaises(ValueError):
                compose(frozen[0],[fill],folder/'out-of-region',chart_file,[1],strict_geometry=True)

    def test_local_overlay_cannot_cover_retained_objects_below_source_anchor(self):
        from base64 import b64encode
        from io import BytesIO
        from pptx.enum.shapes import MSO_SHAPE
        from pptx.util import Pt
        from pptflow.agent.template_adaptation import compose
        from pptflow.agent.upstream_studio import export_native

        source=Presentation();source.slide_width=Pt(960);source.slide_height=Pt(540)
        slide=source.slides.add_slide(source.slide_layouts[6])
        logo=slide.shapes.add_shape(MSO_SHAPE.OVAL,Pt(300),Pt(200),Pt(20),Pt(20))
        logo.name='Lower protected mark'
        sample=slide.shapes.add_textbox(Pt(170),Pt(95),Pt(30),Pt(14))
        sample.text='Source anchor does not cover the logo'
        data=BytesIO();source.save(data)
        profile=dict(sourceSlide=1,contentBox=[200,100,650,360],
                     protectedTopLevelShapeIds=[logo.shape_id],replaceableShapeIds=[sample.shape_id])
        pack=dict(nativePptxData=b64encode(data.getvalue()).decode('ascii'),
                  adaptation=dict(canvas=[1280,720],pages=[profile]))
        svg=('<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720" '
             'lang="zh-CN" font-family="Microsoft YaHei"><g id="patch" data-pptx-bounds="350 250 120 65">'
             '<rect x="350" y="250" width="120" height="65" fill="#222222"/></g></svg>')
        fill=dict(slideId='P01',sourceSlide=1,texts=[],replaceShapeIds=[sample.shape_id],svg=svg,
                  explicitObjects=True,layoutSelection=dict(sourceSlide=1,preserveSourcePage=True))
        with tempfile.TemporaryDirectory() as tmp:
            project=Path(tmp);(project/'svg_output').mkdir();(project/'notes').mkdir()
            (project/'svg_output/001.svg').write_text(svg,encoding='utf8')
            (project/'notes/001.md').write_text('Local fixture',encoding='utf8')
            overlay=export_native(project,{'python':sys.executable},native=True,local_font_metrics=True)
            # The real native shape would hide the logo, though it fits entirely within the slot.
            output=project/'composed'
            with self.assertRaisesRegex(ValueError,'P01.*Lower protected mark'):
                compose(pack,[fill],output,overlay,[1],strict_geometry=True)
            self.assertFalse(output.exists())

    def test_subject_protection_reaches_two_native_pages_without_changing_photo(self):
        from copy import deepcopy
        from pptflow.agent.template_adaptation import compose, catalog
        from pptflow.photo_crop import PhotoSubject, crop_plan, linked_subjects, preview
        from pptflow.planning.draft_models import OutlineSnapshot
        from pptflow.agent.stage_methods import production_bundle
        from pptflow.agent.production_agent import freeze_route
        fixture=ROOT/'workflow/fixtures/earth-photo'
        case=read_json(fixture/'case.json');outline=case['outline']
        outline['pages'].append(dict(outline['pages'][0],slideId='P02'))
        source=case['sources'][1];photo=(fixture/source['file']).read_bytes()
        with tempfile.TemporaryDirectory(dir=ROOT/'tmp') as temp:
            root=Path(temp)/'project';start_project(root)
            for s in case['sources']:ingest_project(root,fixture/s['file'],s['sourceId'],s['origin'])
            spec=read_json(root/'project.json');asset='earthphoto-image'
            self.assertTrue(preview(root,spec,asset).startswith(b'\x89PNG'))
            marks={sid:dict(assetId=asset,sha256=source['sha256'],subjectBox=b) for sid,b in
                   [('P01',[.14,0,.86,.86]),('P02',[.14,.14,.86,1])]}
            snap=OutlineSnapshot(revision=1,outline=outline,photoSubjects=marks,updatedAt='local',runId='local',
                                 sourceFingerprint=source_fingerprint(spec),skills=[])
            self.assertEqual(snap.model_dump(mode='json')['photoSubjects'],marks)
            req=GoalRequest(goal='按每页标记保留照片主体',mode='create',workflowRef='presentation@74',
                            templateId='green-gold-report',layoutFamily='green-gold-report',layoutOverrides=dict(P01=7,P02=12))
            packs,sel=freeze_layouts(root,outline,req,photo_subjects=marks)
            meta=dict(skillBundle=production_bundle(req.workflowRef),layoutSelections=sel);freeze_route(meta)
            self.assertIn('photoCrop',next(s['instructions'] for s in meta['skillBundle']['skills'] if s['skillId']=='ppt-art-director'))
            originals={p['sourceSlide']:p for p in catalog(packs[0])};pages=[]
            for sid,s in sel.items():
                self.assertEqual(s['photoCrop']['status'],'shifted')
                self.assertIn('charsPerLine',s['photoText'])
                texts=[dict(shapeId=r['shapeId'],text=r['text']) for r in originals[s['sourceSlide']]['texts']]
                pages.append(dict(slideId=sid,sourceSlide=s['sourceSlide'],texts=texts,replaceShapeIds=[],
                    layoutSelection=s,pictureFills=[dict(shapeId=s['pictureShapeId'],assetId=asset,altText='地球')]))
            output=compose(packs[0],pages,Path(temp)/'output',picture_assets={asset:photo})
            for i,slide in enumerate(Presentation(output).slides):
                selection=pages[i]['layoutSelection'];pic=next(s for s in slide.shapes if s.shape_id==selection['pictureShapeId'])
                self.assertEqual(pic.image.blob,photo)
                self.assertEqual([round(v,5) for v in (pic.crop_left,pic.crop_top,1-pic.crop_right,1-pic.crop_bottom)],selection['photoCrop']['visibleBox'])
            self.assertEqual(sel['P01']['photoCrop']['visibleBox'][1],0)
            self.assertEqual(sel['P02']['photoCrop']['visibleBox'][3],1)
            bad=deepcopy(marks);bad['P01']['subjectBox']=[0,0,1,1]
            with self.assertRaisesRegex(ValueError,'平移也放不下'):freeze_layouts(root,outline,req,photo_subjects=bad)
            bad['P01']['sha256']='0'*64
            with self.assertRaisesRegex(ValueError,'重新标记'):linked_subjects(outline,spec,bad)
            with self.assertRaises(ValueError):PhotoSubject(**dict(marks['P01'],subjectBox=[.6,.4,.2,.9]))
            self.assertEqual(crop_plan((2,1),(1,1),[.61,0,.98,1])['visibleBox'],[.48,0,.98,1])
            detail=crop_plan((2,1),(1,1),[.7,.4,.95,.9],zoom=True)
            self.assertEqual(detail['status'],'detail')
            self.assertEqual(detail['visibleBox'],[.7,.4,.95,.9])
            from pptflow.agent.production_agent import photo_run
            marks['P02'].update(subjectBox=[.295,.48,.73,.866],zoom=True)
            new=req.model_copy(update={'workflowRef':'presentation@75'})
            _,latest=freeze_layouts(root,outline,new,photo_subjects=marks)
            meta=dict(skillBundle=production_bundle(new.workflowRef),layoutSelections=latest,
                      executionRoute=dict(id='template-fill'))
            freeze_route(meta)
            self.assertTrue(photo_run(meta))
            self.assertEqual(latest['P02']['photoCrop']['status'],'detail')
            self.assertNotIn(34,latest['P02']['runtimeTextIds'])
            for i,page in enumerate(pages):page['layoutSelection']=latest[page['slideId']]
            saved=compose(packs[0],pages,Path(temp)/'detail',picture_assets={asset:photo})
            zoomed=next(s for s in Presentation(saved).slides[1].shapes if s.shape_id==34)
            self.assertEqual(zoomed.image.blob,photo)
            self.assertGreater(zoomed.crop_top,.4)
            self.assertLessEqual(zoomed.crop_top,.48)
            self.assertGreaterEqual(1-zoomed.crop_bottom,.866)

    def test_outline_override_native_photo_fill_and_export(self):
        case=read_json(ROOT/'workflow/fixtures/earth-photo/case.json')
        content=case['outline']
        with tempfile.TemporaryDirectory(dir=ROOT/'tmp') as directory:
            project=Path(directory)/'project'
            start_project(project)
            for source in case['sources']:
                ingest_project(project,ROOT/'workflow/fixtures/earth-photo'/source['file'],
                               source['sourceId'],source['origin'])
            snapshot=dict(revision=1,sourceFingerprint=source_fingerprint(read_json(project/'project.json')),
                outline=content,updatedAt=datetime.now(timezone.utc).isoformat(),runId='local',skills=['ppt-content-plan@2'])
            write_json(project/'outlines/current.json',snapshot)
            recommendation=match_outline(project,content)
            self.assertEqual(recommendation['familyId'],'green-gold-report')
            self.assertEqual(recommendation['pages'][0]['selected'],7)
            self.assertEqual([row['sourceSlide'] for row in recommendation['pages'][0]['options']],[7,12])
            request=GoalRequest(goal='将这一页换成同套的三项纵列右图版式',mode='create',driver='codex',
                workflowRef='presentation@25',outlineRevision=1,firstDraftOnly=True,templateId='auto',
                layoutFamily=recommendation['familyId'],layoutOverrides={'P01':12})
            svg_request=request.model_copy(update={'route':'template-fill','layoutOverrides':{'P01':None}})
            packs,selection=freeze_layouts(project,content,svg_request)
            self.assertEqual(packs,[])
            self.assertIsNone(selection['P01']['sourceSlide'])
            self.assertEqual(resolve_route(svg_request,packs)['id'],'svg-native')
            with self.assertRaisesRegex(ValueError,'套系'):
                freeze_layouts(project,content,request.model_copy(update={'templateId':'blue-gold-sail'}))
            no_photo=dict(content,pages=[dict(content['pages'][0],sourceIds=['activity'])])
            manual=request.model_copy(update={'templateId':'green-gold-report'})
            _,kept=freeze_layouts(project,no_photo,manual)
            self.assertNotIn('imageAssetId',kept['P01'])
            self.assertIn('保留原图',kept['P01']['reason'])
            model=ModelSession(dict(model='offline-fixture',protocol='chat-completions',
                endpoint='https://fixture.invalid/v1/chat/completions',apiKeyEnv=''))
            config=read_json(APP/'config/runtime.example.json')
            config.update(agentStateDir=str(Path(directory)/'agent-state'),python=sys.executable,
                          node=shutil.which('node'),powershell=shutil.which('pwsh') or 'pwsh',fontFiles=['msyh.ttc'])
            bench=Workbench(project,config,None,model)
            with patch.object(bench,'_launch',side_effect=lambda job,lease:lease.close()):
                job=bench.submit('agent',sha256(project/'project.json'),request.model_dump_json().encode(),
                                 '','','','template-first-integration')
            metadata,raw=bench.store.request(project,job['id'])
            self.assertTrue(GoalRequest.model_validate_json(raw).firstDraftOnly)
            self.assertEqual(metadata['layoutSelections']['P01']['sourceSlide'],12)
            self.assertTrue(metadata['layoutSelections']['P01']['locked'])
            self.assertEqual(metadata['executionRoute']['id'],'template-fill')
            self.assertFalse(metadata['automaticModelRepairs'])
            folder=project/'ai-runs'/job['id']/'codex'
            frozen_request=GoalRequest.model_validate_json(raw)
            spec=read_json(project/'project.json')
            ctx=ToolContext(bench,job,'codex',folder,frozen_request,spec['brief'],spec,metadata,None,lambda _:None)
            tools=PptTools(ctx)
            style=metadata['templatePackages'][0]['theme']
            direction=StudioDirection.model_validate({
                'rationale':'地球照片与三条观察关系对应。原版第12页保留右图和三组纵列，改写三个样例标题和正文。',
                'visualStyle':'editorial','palette':style['colors'],'typography':style['typography'],
                'motif':'photo-led original layout','templatePack':'green-gold-report',
                'pages':[{
                    'slideId':'P01','visualBlueprint':'右侧照片原位换入地球全景；左侧三组短标题各配一行说明。',
                    'relationship':'一张照片中的三个可观察区域','template':'同套图文页',
                    'blueprint':{
                        'readerQuestion':'地球照片中能辨认出哪些区域？','takeaway':'从非洲海岸向南观察云层与冰盖。',
                        'dominantVisual':'原版右侧照片框中的地球全景。',
                        'mustKeepFacts':content['pages'][0]['bullets'][:2],
                        'evidencePlacement':'speaker notes','adjacentContrast':'保留原版交替底板与绿金主题。',
                        'assetNeeds':['earthphoto-image'],'pageMode':'template','layoutRef':12,
                        'bindings':{},'editableRoles':['original-text','declared-picture-slot']
                    }
                }]
            })
            tools.design(direction)
            context_model=tools.calls['ppt_context'][0]
            page_context=tools.context(context_model.model_validate({'slideId':'P01','includeNotes':True}))
            self.assertEqual(page_context['layoutSelection']['sourceSlide'],12)
            self.assertEqual(page_context['layoutSelection']['pictureShapeId'],34)
            self.assertEqual(page_context['blueprint']['pageMode'],'template')
            profile=next(page for page in metadata['templatePackages'][0]['adaptation']['pages'] if page['sourceSlide']==12)
            texts={str(profile['title']):'回望地球'}
            groups=[('非洲海岸','照片中可以看到几乎完整的非洲海岸线。'),
                    ('南半球云层','大片白色云带覆盖南半球。'),
                    ('南极冰盖','照片下方的亮白区域是南极冰盖。')]
            for (heading,body),(label,detail) in zip(profile['pairs'],groups):
                texts[str(heading)]=label;texts[str(body)]=detail
            for index,shape_id in enumerate(profile.get('numbers',[]),1):texts[str(shape_id)]=f'{index:02d}'
            page=MatchedTemplatePage(slideId='P01',blueprintRevision=page_context['blueprintRevision'],sourceSlide=12,
                explanation='按整稿推荐换到原版第12页；三条观察使用原有文字对象与右侧图片框。',
                texts=[dict(shapeId=int(key),text=value) for key,value in texts.items()],
                pictureFills=[dict(shapeId=34,assetId='earthphoto-image',altText='从太空拍摄的地球全景')],
                speakerNotesAppend='NASA / Apollo 17 crew，AS17-148-22727。原始照片用于观察海岸、云层与冰盖。')
            filled=tools.call('ppt_fill_template_page',page.model_dump(mode='json'),1)
            self.assertIn('template_page_ready',filled['content'][0]['text'])
            template_file=read_json(folder/'authoring/pages/P01/template.json')
            self.assertEqual(template_file['pictureFills'][0]['shapeId'],34)
            self.assertIn('NASA / Apollo 17 crew',(folder/'authoring/notes/001.md').read_text('utf8'))
            design=read_json(folder/'authoring/design.json')
            self.assertEqual(design['pages'][0]['blueprint']['layoutRef'],12)
            note=folder/'authoring/notes/001.md'
            original=note.read_bytes()
            note.write_text('讲稿有变动',encoding='utf8')
            self.assertEqual(tools.saved_page_states(spec)[0]['status'],'stale')
            note.write_bytes(original)
            self.assertEqual(tools.saved_page_states(spec)[0]['status'],'ready')
            published=tools.call('ppt_publish',{},2)
            exported=json.loads(published['content'][0]['text'])
            self.assertEqual(exported['quality']['status'],'passed')
            self.assertEqual(check_presentation(project,build_id=exported['buildId'])['status'],'passed')
            self.assertTrue(frozen_request.firstDraftOnly)
            build=project/'builds'/exported['buildId']
            self.assertTrue((build/'deck.pptx').is_file())
            slide=Presentation(build/'deck.pptx').slides[0]
            self.assertIn('NASA / Apollo 17 crew',slide.notes_slide.notes_text_frame.text)
            picture=next(shape for shape in slide.shapes if shape.shape_type==13)
            self.assertEqual(sha256_picture(picture.image.blob),case['sources'][1]['sha256'])
            if os.environ.get('PPTFLOW_KEEP_TEMPLATE_SAMPLE') == '1':
                target=ROOT/'experiments/native-reuse-20261214/matched-12'
                target.mkdir(exist_ok=True,parents=True)
                report=build/exported['officeReport']
                shutil.copyfile(build/'deck.pptx',target/'deck.pptx')
                shutil.copyfile(next(report.parent.rglob('*.png')),target/'slide.png')
                write_json(target/'selection.json',dict(buildId=exported['buildId'],modelCalls=0,
                    layout=template_file['layoutSelection'],sha256=sha256(build/'deck.pptx')))



def sha256_picture(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()


if __name__=='__main__':unittest.main()
