"""Read the actual published PPTX files and exercise the frozen resource boundary."""
import json,unittest
from pptx import Presentation
from pptflow.runtime import APP
from pptflow.template_library import catalog,snapshot,summary,prototype,public_file
from pptflow.agent.native_workspace import NativeObject,data_object,template_contract,apply_template
from pptflow.agent.skills import load_bundle


class TemplatePacks(unittest.TestCase):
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
        packs=[p for p in catalog()['templates'] if p['kind']=='design']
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
