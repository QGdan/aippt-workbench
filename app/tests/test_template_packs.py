"""Read the actual published PPTX files and exercise the frozen resource boundary."""
import json,unittest
from pptx import Presentation
from pptflow.runtime import APP
from pptflow.template_library import catalog,snapshot,summary,prototype,public_file
from pptflow.agent.native_workspace import NativeObject,data_object,template_contract,apply_template
from pptflow.agent.skills import load_bundle


class TemplatePacks(unittest.TestCase):
    def test_explicit_zero_padded_page_number_survives_export_field_conversion(self):
        from pathlib import Path
        import tempfile,zipfile
        from pptflow.agent.upstream_studio import preserve_page_number_format
        from lxml import etree as E
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'svg_output').mkdir();(root/'svg_output/002.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"><g id="page-number"><text>02</text></g></svg>')
            file=root/'deck.pptx';data=b'<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:p><a:fld type="slidenum"><a:rPr sz="1400"/><a:t>2</a:t></a:fld></a:p></p:sld>'
            with zipfile.ZipFile(file,'w') as z:z.writestr('ppt/slides/slide2.xml',data);z.writestr('ppt/media/photo.png',b'unchanged source image')
            preserve_page_number_format(file,root)
            with zipfile.ZipFile(file) as z:
                xml=E.fromstring(z.read('ppt/slides/slide2.xml'));ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
                self.assertEqual(xml.find('.//a:r/a:t',ns).text,'02');self.assertEqual(xml.find('.//a:r/a:rPr',ns).get('sz'),'1400');self.assertIsNone(xml.find('.//a:fld',ns));self.assertEqual(z.read('ppt/media/photo.png'),b'unchanged source image')

    def test_shared_masters_are_identical_including_blank_layouts(self):
        from lxml import etree as E
        from pptflow.template_library import manifests
        for manifest in manifests():
            pack=snapshot(manifest['id'])[0];masters={}
            for layout in pack['layouts']:
                root=E.fromstring(layout['svg'].encode());key=root.get('data-pptx-master')
                layers=[E.tostring(n,method='c14n') for n in root if n.get('data-pptx-layer')=='master']
                if key in masters:self.assertEqual(layers,masters[key],(manifest['id'],layout['path']))
                masters[key]=layers

    def test_private_pack_resources_are_frozen_and_cannot_shadow_builtin(self):
        import tempfile,shutil
        from pathlib import Path
        from unittest.mock import patch
        from pptflow import template_library as library
        with tempfile.TemporaryDirectory() as temporary,patch.object(library,'PRIVATE_PACKS',Path(temporary)):
            root=Path(temporary)/'private-example';(root/'templates').mkdir(parents=True);(root/'public').mkdir()
            pack=json.loads((library.PACKS/'research-defense/pack.json').read_text(encoding='utf-8'));pack.update(id='private-example',layouts=[dict(file='templates/blank.svg',title='自由构图',role='blank')])
            (root/'pack.json').write_text(json.dumps(pack),encoding='utf-8');shutil.copyfile(library.PACKS/'research-defense/templates/blank.svg',root/'templates/blank.svg')
            shutil.copyfile(APP/'web/template-library/research-defense/overview.png',root/'public/overview.png')
            (root/'public/preview.json').write_text(json.dumps(dict(renderer='Microsoft PowerPoint',slides=[dict(image='/template-library/private-example/overview.png',title='总览')])));(root/'public/template.pptx').write_bytes(b'loader fixture')
            entry=next(p for p in library.catalog()['templates'] if p['id']=='private-example');self.assertTrue(entry['private'])
            frozen=library.snapshot('private-example')[0];before=frozen['layouts'][0]['svg'];(root/'templates/blank.svg').write_text('changed')
            self.assertEqual(library.prototype(frozen['layouts'][0]['path'],[frozen]),before)
            self.assertEqual(library.public_file(entry['overview']),root/'public/overview.png')
            duplicate=Path(temporary)/'research-defense';duplicate.mkdir();(duplicate/'pack.json').write_bytes((library.PACKS/'research-defense/pack.json').read_bytes())
            with self.assertRaisesRegex(ValueError,'重复'):library.manifests()

    def test_template_photo_bytes_stay_out_of_model_text_but_in_native_master(self):
        from pptflow.agent.upstream_studio import design_svg
        source='<svg xmlns="http://www.w3.org/2000/svg"><image id="photo" data-pptx-layer="master" href="data:image/png;base64,YWJj" x="0" y="0" width="1280" height="720"/></svg>'
        self.assertNotIn('YWJj',design_svg(source,[]))
        self.assertIn('YWJj',apply_template('<svg xmlns="http://www.w3.org/2000/svg"/>','workbench/private/blank.svg',source))

    def test_owned_single_page_edit_keeps_the_frozen_native_workflow(self):
        from unittest.mock import patch
        from pptflow.agent.tools import ToolContext,ReviseSlide,revise_slide
        from pptflow.agent.goal import GoalRequest
        ctx=ToolContext(None,{},'turn-1',APP,GoalRequest(goal='只调整第二页',reviewSlides=['page2']),{}, {},dict(skillBundle=dict(workflow=dict(productionProfile='ppt-master'))),None,lambda _:None)
        with patch('pptflow.agent.upstream_studio.source_snapshot',return_value={'templatePack':{'id':'research-defense'}}),patch('pptflow.agent.upstream_studio.studio',return_value={'status':'generated'}) as studio:
            revise_slide(ctx,ReviseSlide(tool='revise_slide',slideId='page2',instruction='统一字体'))
            args,kwargs=studio.call_args;self.assertEqual(args[0].request.reviewSlides,['page2']);self.assertEqual(kwargs['revisions'],{'page2':'统一字体'})
        with self.assertRaisesRegex(ValueError,'指定'):
            revise_slide(ctx,ReviseSlide(tool='revise_slide',slideId='page3',instruction='修改'))

    def test_actionable_font_warning_is_repaired_without_requiring_full_redesign(self):
        from pptflow.agent.upstream_studio import repair_targets
        page=dict(slideId='page',redesign=False,instruction='',issues=[dict(severity='warning',fix='恢复主题标题字体')])
        self.assertEqual(repair_targets(dict(pages=[page]),1)[0]['instruction'],'恢复主题标题字体')
        self.assertEqual(repair_targets(dict(pages=[page]),3),[])
        page['issues'][0]['severity']='suggestion';self.assertEqual(repair_targets(dict(pages=[page]),1),[])
        from pptflow.planning.pages import native_page
        with self.assertRaisesRegex(ValueError,'不提供freeform'):
            native_page(dict(slides=[dict(layoutId='freeform')]),dict(layouts={}),{})

    def test_published_packs_have_matching_native_chart_table_and_fonts(self):
        packs=[p for p in catalog()['templates'] if p['kind']=='design' and not p.get('private')]
        self.assertEqual({p['id'] for p in packs},{'business-review','product-proposal','research-defense','editorial-story'})
        for entry in packs:
            pack=snapshot(entry['id'])[0];theme=pack['theme'];deck=Presentation(public_file(entry['download']))
            self.assertEqual(len(deck.slides),entry['pages'])
            for page in entry['slides']:self.assertTrue(public_file(page['image']).is_file())
            self.assertGreaterEqual(len(deck.slide_masters),2)
            chart=next(s.chart for page in deck.slides for s in page.shapes if s.has_chart)
            self.assertEqual(list(chart.series[0].values),[32,51,68,87]);self.assertEqual(list(chart.series[1].values),[40,50,65,80])
            self.assertEqual(str(chart.series[0].format.fill.fore_color.rgb),theme['colors']['accent'][1:])
            self.assertEqual(str(chart.series[1].format.fill.fore_color.rgb),theme['colors']['secondary'][1:])
            table=next(s.table for page in deck.slides for s in page.shapes if s.has_table)
            self.assertEqual(str(table.cell(0,0).fill.fore_color.rgb),theme['colors']['accent'][1:]);self.assertEqual(table.cell(4,3).text,'2026')
            from zipfile import ZipFile
            from lxml import etree as E
            ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
            with ZipFile(public_file(entry['download'])) as archive:
                for name in archive.namelist():
                    if name.startswith('ppt/theme/theme') and name.endswith('.xml'):
                        part=E.fromstring(archive.read(name))
                        self.assertEqual(part.find('.//a:clrScheme/a:accent1/a:srgbClr',ns).get('val'),theme['colors']['accent'][1:])
            font=table.cell(1,1).text_frame.paragraphs[0].runs[0].font.name
            if font=='+mn-lt':
                from zipfile import ZipFile
                from lxml import etree as E
                with ZipFile(public_file(entry['download'])) as archive:
                    for name in archive.namelist():
                        if name.startswith('ppt/theme/theme') and name.endswith('.xml'):
                            minor=E.fromstring(archive.read(name)).find('.//{http://schemas.openxmlformats.org/drawingml/2006/main}minorFont')
                            self.assertEqual(minor[0].get('typeface'),theme['typography']['body'])
            else:self.assertEqual(font,theme['typography']['body'])

    def test_snapshot_supplies_prototype_and_keeps_image_bytes_out_of_text_context(self):
        pack=snapshot('research-defense')[0];layout=pack['layouts'][0];source=prototype(layout['path'],[pack])
        self.assertIn('SimSun',source);self.assertTrue(template_contract(layout['path'],source)['slots'])
        self.assertNotIn('overviewData',json.dumps(summary(pack)));self.assertNotIn('svg',summary(pack)['layouts'][0])
        self.assertRegex(pack['resourceHash'],r'^[0-9a-f]{64}$')
        with self.assertRaisesRegex(ValueError,'冻结'):prototype(layout['path'],[])
        with self.assertRaisesRegex(ValueError,'不存在'):snapshot('missing-pack')
        with self.assertRaisesRegex(ValueError,'路径|发布'):public_file('/template-library/research-defense/../../pack.json')
        blank=next(p for p in pack['layouts'] if p['role']=='blank')
        svg='<svg xmlns="http://www.w3.org/2000/svg"><g id="headline" data-pptx-bounds="80 80 800 100"><text font-family="SimSun">标题<tspan>续行</tspan></text></g></svg>'
        from lxml import etree as E
        result=E.fromstring(apply_template(svg,blank['path'],blank['svg'],pack['theme']).encode())
        self.assertTrue(all(e.get('font-family')=='SimSun' for e in result.iter() if E.QName(e).localname in ('text','tspan')))

    def test_new_theme_does_not_change_old_workflow_or_unselected_legacy_contract(self):
        self.assertNotIn('templateThemes',load_bundle('presentation@13').workflow.model_dump(mode='json'))
        self.assertTrue(load_bundle('presentation@14').workflow.templateThemes)
        self.assertEqual(snapshot('presentation_core'),[])
        item=NativeObject(id='data',kind='chart',dataRef='sample',box=dict(x=80,y=160,w=700,h=400))
        data=dict(categories=['A'],series=[dict(name='测试',values=[12])])
        legacy=data_object(item,data);theme=snapshot('editorial-story')[0]['theme'];themed=data_object(item,data,theme)
        read=lambda node:json.loads(node[0].text)
        self.assertEqual(read(legacy)['style']['colors'][0],item.fill)
        self.assertEqual(read(themed)['style']['colors'][0],theme['colors']['accent'])
