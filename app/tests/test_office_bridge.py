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
