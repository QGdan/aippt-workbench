import json,zipfile
from pathlib import Path
from copy import deepcopy
from test_agent_goal import GoalFixture
from pptflow import native
from pptflow.office_bridge import import_pptx
from pptflow.compiler import build_project
from pptflow.revision import prepare_revision
from pptflow.agent.mutation import commit_project
from pptflow.runtime import read_json,sha256
from pptflow.audit import inspect_structure


class OfficeBridge(GoalFixture):
    def test_last_successful_delivery_is_distinct_from_new_candidate(self):
        from unittest.mock import patch
        from pptflow.workbench import last_delivery
        from pptflow.runtime import write_json
        build=self.root/'builds'/'build_ok';build.mkdir(parents=True)
        (build/'deck.pptx').write_bytes(b'old-delivery');(build/'project.json').write_bytes(b'old-project')
        report=build/'render'/'one'/'office-result.json';report.parent.mkdir(parents=True);write_json(report,{'status':'completed'})
        run='a'*32;folder=self.root/'ai-runs'/run/'codex';folder.mkdir(parents=True);write_json(folder/'published.json',{'buildId':'build_ok','pageInputs':{'hash':'saved'}})
        request=self.root/'agent-runs'/run/'request.json';request.parent.mkdir(parents=True);write_json(request,{})
        write_json(self.root/'last-successful-delivery.json',dict(runId=run,buildId='build_ok',pageInputsHash='saved',projectToken=sha256(build/'project.json'),buildSha256=sha256(build/'deck.pptx'),officeReport='render/one/office-result.json',officeReportSha256=sha256(report),qualityStatus='passed'))
        with patch('pptflow.workbench.find_build',return_value=build),patch('pptflow.audit.inspect_office'),patch('pptflow.agent.codex_tools.publication_current',return_value={'current':True}) as current:
            self.assertEqual(last_delivery(self.root,sha256(build/'project.json'))['status'],'current')
            self.assertEqual(last_delivery(self.root,'new-candidate')['status'],'stale')
            current.return_value={'current':False};self.assertEqual(last_delivery(self.root,sha256(build/'project.json'))['status'],'stale')
            write_json(request,dict(resourcePlan=dict(pending=True)))
            self.assertEqual(last_delivery(self.root,'new-candidate')['status'],'unverified')
            from unittest.mock import Mock
            store=Mock()
            selected=dict(resourcePlan=dict(pending=False),templatePackages=[dict(id='selected')])
            store.request.return_value=(selected,b'')
            self.assertEqual(last_delivery(self.root,'new-candidate',store)['status'],'stale')
            store.request.assert_called_once_with(self.root,run)
            self.assertEqual(current.call_args.args[-1],selected)
            (build/'deck.pptx').write_bytes(b'tampered')
            self.assertEqual(last_delivery(self.root,'new-candidate')['status'],'unverified')

    def test_desktop_copy_rejects_divergence_and_preserves_page_ids_on_reorder(self):
        from unittest.mock import patch
        from pptx import Presentation
        from pptflow.office_bridge import open_in_desktop,desktop_sync_input
        from pptflow.agent.mutation import ProjectConflict
        from pptflow.runtime import write_json
        spec=read_json(self.root/'project.json');second=deepcopy(spec['deck']['slides'][0]);second['slideId']='desktop_second';spec['deck']['slides'].append(second);write_json(self.root/'project.json',spec)
        built=build_project(self.root,self.config)
        with patch('os.startfile',create=True):open_in_desktop(self.root,built['buildId'],'default')
        token=sha256(self.root/'project.json');copy=desktop_sync_input(self.root,built['buildId'],token)
        base=read_json(self.root/'project.json');ids=[p['slideId'] for p in base['deck']['slides']]
        deck=Presentation(copy);lst=deck.slides._sldIdLst
        first=lst[0];lst.remove(first);lst.append(first)
        deck.slides.add_slide(deck.slide_layouts[0]);deck.save(copy)
        import_pptx(self.root,copy,'桌面修改稿.pptx',desktop_baseline=built['buildId'])
        result=read_json(self.root/'project.json')['deck']['slides']
        self.assertEqual([p['slideId'] for p in result[:-1]],ids[1:]+ids[:1])
        self.assertNotIn(result[-1]['slideId'],ids)
        changed=(self.root/'project.json').read_bytes()
        with self.assertRaises(ProjectConflict):desktop_sync_input(self.root,built['buildId'],sha256(self.root/'project.json'))
        self.assertEqual((self.root/'project.json').read_bytes(),changed)

    def test_text_edits_preserve_mixed_runs_and_reject_ambiguous_cross_run(self):
        from pptx import Presentation
        from pptx.util import Inches
        from pptx.dml.color import RGBColor
        from pptflow.office_bridge import replace_text
        deck=Presentation();slide=deck.slides.add_slide(deck.slide_layouts[6]);frame=slide.shapes.add_textbox(0,0,Inches(6),Inches(1)).text_frame
        para=frame.paragraphs[0];a=para.add_run();a.text='普通';b=para.add_run();b.text='重点';b.font.bold=True;b.font.color.rgb=RGBColor(255,0,0);b.hyperlink.address='https://example.com'
        replace_text(frame,'普通重点内容')
        self.assertEqual([r.text for r in para.runs],['普通','重点内容']);self.assertTrue(para.runs[1].font.bold)
        self.assertEqual(str(para.runs[1].font.color.rgb),'FF0000');self.assertEqual(para.runs[1].hyperlink.address,'https://example.com')
        with self.assertRaisesRegex(ValueError,'混排'):replace_text(frame,'全新标题')
        self.assertEqual([r.text for r in para.runs],['普通','重点内容'])

    def test_chart_label_style_patch_preserves_data_and_untouched_parts(self):
        from pptx import Presentation
        from pptflow.runtime import init_project
        from pptflow.contracts import Project
        from lxml import etree as E
        from pptflow.compiler import relationships
        from pptflow.audit import inspect_structure
        original=self.base/'chart-label-source';init_project(original,True)
        spec=read_json(original/'project.json')
        page=next(p for p in spec['deck']['slides'] if any(e['type']=='chart' for e in p['elements']))
        element=next(e for e in page['elements'] if e['type']=='chart')
        self.assertNotIn('showValues',element)
        roundtrip=Project.model_validate(spec).model_dump(mode='json')
        self.assertNotIn('showValues',next(e for p in roundtrip['deck']['slides'] for e in p['elements'] if e['type']=='chart'))
        patch=dict(baseRevision=spec['deck']['revision'],operations=[dict(slideId=page['slideId'],elementId=element['id'],op='setStyle',value={'showValues':False})])
        changed,_=prepare_revision(spec,patch)
        patched=next(e for p in changed['deck']['slides'] for e in p['elements'] if e['id']==element['id'] and p['slideId']==page['slideId'])
        self.assertIs(patched['showValues'],False)
        self.assertIs(next(e for p in Project.model_validate(changed).model_dump(mode='json')['deck']['slides'] for e in p['elements'] if e['id']==element['id'] and p['slideId']==page['slideId'])['showValues'],False)
        commit_project(original,sha256(original/'project.json'),changed)
        normal=build_project(original,self.config)
        node_chart=next(s.chart for slide in Presentation(normal['file']).slides for s in slide.shapes if s.has_chart)
        self.assertFalse(node_chart.plots[0].data_labels.show_value)
        # Rebuild an unmodified source with labels to exercise the native Office path.
        original2=self.base/'chart-label-enabled';init_project(original2,True)
        source=build_project(original2,self.config)
        import_pptx(self.root,source['file'],'chart.pptx')
        before=read_json(self.root/'project.json');page=next(p for p in before['deck']['slides'] if any(e['type']=='chart' for e in p['elements']))
        element=next(e for e in page['elements'] if e['type']=='chart')
        patch=dict(baseRevision=before['deck']['revision'],operations=[dict(slideId=page['slideId'],elementId=element['id'],op='setStyle',value={'showValues':False})])
        changed,receipt=prepare_revision(before,patch)
        self.assertEqual(changed['datasets'],before['datasets']);self.assertEqual(receipt['affectedSlides'],[page['slideId']])
        commit_project(self.root,sha256(self.root/'project.json'),changed)
        built=build_project(self.root,self.config);inspect_structure(self.root/'builds'/built['buildId'])
        after_chart=next(s.chart for slide in Presentation(built['file']).slides for s in slide.shapes if s.has_chart)
        self.assertFalse(after_chart.plots[0].has_data_labels)
        with zipfile.ZipFile(source['file']) as a,zipfile.ZipFile(built['file']) as b:
            changed_parts=[n for n in a.namelist() if a.read(n)!=b.read(n)]
            self.assertEqual(len(changed_parts),1);self.assertTrue(changed_parts[0].startswith('ppt/charts/'))
            self.assertEqual([n for n in changed_parts if n.startswith('ppt/embeddings/')],[])
            ns={'c':'http://schemas.openxmlformats.org/drawingml/2006/chart'}
            parser=E.XMLParser(remove_blank_text=True)
            before_xml=E.fromstring(a.read(changed_parts[0]),parser);after_xml=E.fromstring(b.read(changed_parts[0]),parser)
            self.assertEqual([E.tostring(x) for x in before_xml.xpath('//c:ser',namespaces=ns)],[E.tostring(x) for x in after_xml.xpath('//c:ser',namespaces=ns)])

    def test_imported_chart_checks_cache_and_embedded_workbook(self):
        from io import BytesIO
        from openpyxl import load_workbook
        from pptflow.runtime import init_project,write_json
        from pptflow.checks import check_presentation
        original=self.base/'chart-origin';init_project(original,True)
        source=build_project(original,self.config)
        import_pptx(self.root,source['file'],'charts.pptx')
        built=build_project(self.root,self.config);dest=self.root/'builds'/built['buildId']
        report=check_presentation(self.root)
        self.assertTrue(report['package']['charts'])
        self.assertEqual(report['modelRequests'],0)
        workbook=report['package']['charts'][0]['workbookPart']
        with zipfile.ZipFile(dest/'deck.pptx') as z:parts={n:z.read(n) for n in z.namelist()}
        book=load_workbook(BytesIO(parts[workbook]));book.active.cell(2,2).value=999999
        stream=BytesIO();book.save(stream);book.close();parts[workbook]=stream.getvalue()
        with zipfile.ZipFile(dest/'deck.pptx','w') as z:
            for name,data in parts.items():z.writestr(name,data)
        manifest=read_json(dest/'build.json');manifest['outputSha256']=sha256(dest/'deck.pptx');write_json(dest/'build.json',manifest)
        failed=check_presentation(self.root)
        self.assertEqual(failed['status'],'needs_attention')
        self.assertIn('workbook/cache mismatch',failed['issues'][0]['message'])

    def test_nonsequential_slide_part_applies_remove_text_and_box(self):
        from pptx import Presentation
        from pptx.util import Inches
        from PIL import Image
        from pptx_ooxml.clone import clone_presentation_slides
        deck=Presentation();deck.slides.add_slide(deck.slide_layouts[6]);slide=deck.slides.add_slide(deck.slide_layouts[6])
        text=slide.shapes.add_textbox(Inches(1),Inches(1),Inches(3),Inches(1));text.text='Original text'
        image=self.base/'logo.png';Image.new('RGB',(8,8),'red').save(image)
        slide.shapes.add_picture(str(image),Inches(1),Inches(3),Inches(1),Inches(1))
        slide.shapes.add_picture(str(image),Inches(3),Inches(3),Inches(1),Inches(1))
        slide.notes_slide.notes_text_frame.text='Preserve this note'
        whole=self.base/'whole.pptx';deck.save(whole);source=self.base/'single.pptx'
        clone_presentation_slides(whole,(2,),source)
        # A cloned external file can retain a non-sequential part name.
        from io import BytesIO
        renamed=BytesIO()
        with zipfile.ZipFile(source) as original,zipfile.ZipFile(renamed,'w',zipfile.ZIP_DEFLATED) as out:
            for part in original.infolist():
                name=part.filename.replace('ppt/slides/slide1.xml','ppt/slides/slide4.xml').replace('ppt/slides/_rels/slide1.xml.rels','ppt/slides/_rels/slide4.xml.rels')
                data=original.read(part)
                if name.endswith(('.xml','.rels')):data=data.replace(b'slide1.xml',b'slide4.xml')
                out.writestr(name,data)
        source.write_bytes(renamed.getvalue())
        with zipfile.ZipFile(source) as archive:
            self.assertIn('ppt/slides/slide4.xml',archive.namelist())
        import_pptx(self.root,source,'single.pptx')
        spec=read_json(self.root/'project.json');page=spec['deck']['slides'][0]
        title=next(e for e in page['elements'] if e['type']=='text');images=[e for e in page['elements'] if e['type']=='image']
        new_x=title['boxPt']['x']+10
        from pptflow.agent.codex_tools import PptTools,PatchInput
        from types import SimpleNamespace
        tool=PptTools.__new__(PptTools);tool.ctx=SimpleNamespace(metadata={'skillBundle':{'skills':[]}})
        tool.calls={'ppt_patch':(PatchInput,'patch',None)}
        schema=tool.catalog()[0]['inputSchema']
        self.assertEqual(schema['properties']['operations']['items']['properties']['value']['type'],'string')
        operations=[dict(slideId=page['slideId'],elementId=images[0]['id'],op='removeElement',value='{}'),dict(slideId=page['slideId'],elementId=title['id'],op='setText',value='Updated text'),dict(slideId=page['slideId'],elementId=title['id'],op='setBox',value=json.dumps({'x':new_x}))]
        tool_folder=self.base/'tool-run';tool_folder.mkdir()
        tool.ctx=SimpleNamespace(root=self.root,folder=tool_folder,request=SimpleNamespace(mode='improve',reviewSlides=None),metadata={'skillBundle':{'workflow':{'revision':20}}},catalog=None)
        tool.pages=[]
        invalid=[dict(slideId=page['slideId'],elementId='missing',op='removeElement',value='{}')]
        with self.assertRaisesRegex(ValueError,'unknown object'):tool.patch(PatchInput.model_validate({'operations':invalid}))
        self.assertFalse((tool_folder/'native-patch.pending.json').exists())
        self.assertEqual(tool.patch(PatchInput.model_validate({'operations':operations}))['status'],'revised')
        output=build_project(self.root,self.config);saved=Presentation(output['file']).slides[0]
        self.assertEqual(sum(shape.shape_type==13 for shape in saved.shapes),1)
        actual=next(shape for shape in saved.shapes if shape.has_text_frame and shape.text=='Updated text')
        self.assertAlmostEqual(actual.left.pt,new_x,places=1)
        self.assertIn('Preserve this note',saved.notes_slide.notes_text_frame.text)
        with zipfile.ZipFile(source) as before,zipfile.ZipFile(output['file']) as after:
            changed=[n for n in before.namelist() if before.read(n)!=after.read(n)]
            self.assertEqual(changed,['ppt/slides/slide4.xml'])

    def test_page_title_survives_import_alongside_date_and_page_number(self):
        deck=native.create();page=native.add_slide(deck)
        native.add_text(page,'1972年12月7日',[40,118,500,30],size=19).name='photo-date'
        native.add_text(page,'01',[730,18,120,50],size=40).name='page-number'
        native.add_text(page,'奔月途中，回望地球',[40,48,640,60],size=30).name='page-title'
        file=native.save(deck,self.base/'page-title.pptx')
        import_pptx(self.root,file,'page-title.pptx')
        spec=read_json(self.root/'project.json')
        slide=spec['deck']['slides'][0]
        self.assertEqual(slide['headline'],'奔月途中，回望地球')
        saved=read_json(self.root/spec['officeSource']['snapshot'])
        self.assertEqual(saved['mapping'][slide['slideId']]['bindings']['headline']['name'],'page-title')
        self.assertEqual(sha256(file),sha256(build_project(self.root,self.config)['file']))

    def test_source_footer_before_title_is_not_used_as_slide_headline(self):
        deck=native.create();page=native.add_slide(deck)
        footer=native.add_text(page,'来源：合成演示',[40,490,600,25],size=12);footer.name='source-footer'
        title=native.add_text(page,'外部修改后的实际标题',[40,70,700,70],size=36);title.name='main-heading'
        native.add_text(page,'正文内容',[40,220,600,100],size=22)
        file=native.save(deck,self.base/'footer-first.pptx');import_pptx(self.root,file,'footer-first.pptx')
        spec=read_json(self.root/'project.json');self.assertEqual(spec['deck']['slides'][0]['headline'],'外部修改后的实际标题')
        self.assertEqual(next(e for e in spec['deck']['slides'][0]['elements'] if e['id']=='headline')['text'],'外部修改后的实际标题')
        self.assertEqual(sha256(file),sha256(build_project(self.root,self.config)['file']))
    def test_import_and_ai_patch_preserve_native_source_and_other_parts(self):
        deck=native.create();page=native.add_slide(deck)
        from pptx.dml.color import RGBColor
        page.background.fill.solid();page.background.fill.fore_color.rgb=RGBColor.from_string('163F36')
        title=native.add_text(page,'桌面修改后的标题',[50,50,600,80],font='Arial',size=31);title.name='headline'
        native.add_shape(page,[70,200,300,100],kind='ellipse');native.add_table(page,[['项目','内容'],['A','原生表格']],[400,200,400,120])
        source=native.save(deck,self.base/'desktop.pptx')
        with zipfile.ZipFile(source,'a') as z:z.writestr('customXml/retained.xml','<original>keep</original>')
        import_pptx(self.root,source,'desktop.pptx');first=build_project(self.root,self.config)
        self.assertEqual(sha256(source),sha256(first['file']))
        spec=read_json(self.root/'project.json');slide=spec['deck']['slides'][0]
        self.assertEqual(slide['background'],'163F36')
        with self.assertRaisesRegex(ValueError,'当前稿未改变'):
            prepare_revision(spec,dict(baseRevision=spec['deck']['revision'],operations=[dict(slideId=slide['slideId'],elementId='new_text',op='addElement',value=dict(type='text',text='新增',style='body',boxPt=dict(x=10,y=10,w=100,h=30)))]))
        candidate,_=prepare_revision(spec,dict(baseRevision=spec['deck']['revision'],manual=False,operations=[dict(slideId=slide['slideId'],elementId='headline',op='setText',value='AI继续修改后的标题')]))
        commit_project(self.root,sha256(self.root/'project.json'),candidate)
        built=build_project(self.root,self.config);inspect_structure(self.root/'builds'/built['buildId'])
        from pptx import Presentation
        edited=Presentation(built['file']);shape=next(s for s in edited.slides[0].shapes if s.name=='headline')
        self.assertEqual(shape.text,'AI继续修改后的标题');self.assertEqual(shape.text_frame.paragraphs[0].font.size.pt,31)
        with zipfile.ZipFile(source) as original,zipfile.ZipFile(built['file']) as result:
            self.assertEqual(original.read('customXml/retained.xml'),result.read('customXml/retained.xml'))
            self.assertEqual(original.read('ppt/slideMasters/slideMaster1.xml'),result.read('ppt/slideMasters/slideMaster1.xml'))
        self.assertEqual(len(edited.slides[0].shapes),3)

    def test_reimport_and_undo_use_immutable_source_snapshots(self):
        deck=native.create();page=native.add_slide(deck);native.add_text(page,'原稿',[40,40,500,60]);source=native.save(deck,self.base/'same.pptx')
        import_pptx(self.root,source,'same.pptx');first=read_json(self.root/'project.json')['officeSource']
        import_pptx(self.root,source,'same.pptx');second=read_json(self.root/'project.json')['officeSource'];self.assertNotEqual(first['snapshot'],second['snapshot'])
        from pptflow.editor import replay_history
        replay_history(self.root);self.assertEqual(read_json(self.root/'project.json')['officeSource']['snapshot'],first['snapshot'])
        build_project(self.root,self.config)

    def test_grouped_text_and_desktop_copy_preserve_the_original(self):
        from pptx.util import Pt
        from pptx import Presentation
        from unittest.mock import patch
        from pptflow.office_bridge import open_in_desktop
        deck=native.create();page=native.add_slide(deck);group=page.shapes.add_group_shape();text=group.shapes.add_textbox(Pt(70),Pt(80),Pt(500),Pt(70));text.text='组合内文字'
        source=native.save(deck,self.base/'group.pptx');import_pptx(self.root,source,'group.pptx');spec=read_json(self.root/'project.json');page=spec['deck']['slides'][0]
        candidate,_=prepare_revision(spec,dict(baseRevision=spec['deck']['revision'],operations=[dict(slideId=page['slideId'],elementId='headline',op='setText',value='组合内继续改稿')]))
        commit_project(self.root,sha256(self.root/'project.json'),candidate);built=build_project(self.root,self.config)
        output=Presentation(built['file']);self.assertEqual(output.slides[0].shapes[0].shapes[0].text,'组合内继续改稿')
        with patch('pptflow.office_bridge.os.startfile') as launch:
            opened=open_in_desktop(self.root,built['buildId'],'default');copy=launch.call_args.args[0]
            self.assertTrue(copy.is_relative_to(self.root/'desktop-edit'));self.assertNotEqual(copy,Path(built['file']))
            self.assertEqual(sha256(copy),sha256(built['file']));self.assertEqual(opened['status'],'opened')

    def test_one_row_office_table_is_retained_without_blocking_import(self):
        deck=native.create();page=native.add_slide(deck);native.add_table(page,[['仅有一行的原生表格']],[60,60,500,80]);source=native.save(deck,self.base/'one-row.pptx')
        imported=import_pptx(self.root,source,'one-row.pptx');self.assertEqual(imported['preservedObjects'],1)
        built=build_project(self.root,self.config);self.assertEqual(sha256(source),sha256(built['file']))
