"""Template replacement failures and browser input fidelity."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from pptflow.runtime import APP, read_json, write_json, init_project, runtime
from pptflow.layouts import compose, compose_project


class Layouts(unittest.TestCase):
    def setUp(self):
        self.spec=read_json(APP/'examples/minimal-project/project.json')
        self.theme=read_json(APP/'themes/research-editorial.json')
        self.catalog=read_json(APP/'layouts/research-editorial.json')
        self.content=dict(schemaVersion=1,catalogRef='research-editorial@1',slides=[dict(
            slideId='section',layoutId='section',headline='中文与 mixed text',label='RESEARCH',footer='验证示例',
            slots=dict(chapter=dict(type='text',text='01'),scope=dict(type='text',text='可复用内容')))])

    def test_replacement_has_stable_ids_and_keeps_template_font(self):
        a=compose(self.spec,self.content,self.theme,self.catalog)
        c=deepcopy(self.content);c['slides'][0]['headline']='换成较长的中文标题，仍保留固定字号与几何坐标'
        b=compose(self.spec,c,self.theme,self.catalog)
        sa,sb=a['deck']['slides'][0],b['deck']['slides'][0]
        self.assertEqual([e['id'] for e in sa['elements']],[e['id'] for e in sb['elements']])
        for ea,eb in zip(sa['elements'],sb['elements']):
            self.assertEqual(ea['boxPt'],eb['boxPt']);self.assertEqual(ea['style'],eb['style'])
        self.assertEqual(b['theme'],a['theme'])
        self.assertEqual(self.spec['deck']['revision']+1,b['deck']['revision'])

    def test_overflow_wrong_type_and_geometry_override_are_actionable(self):
        for change,message in [
            (lambda p:p.update(headline='长'*45),'section/headline'),
            (lambda p:p['slots']['scope'].update(type='image',assetRef='village'),'allowed types'),
            (lambda p:p['slots']['scope'].update(style='small'),'template-controlled'),
            (lambda p:p['slots']['scope'].update(textFrom='headline'),'template-controlled'),
            (lambda p:p['slots'].pop('chapter'),'slots mismatch'),
            (lambda p:p['slots']['scope'].update(text='一\n二\n三\n四'),'显式行')]:
            c=deepcopy(self.content);change(c['slides'][0])
            with self.assertRaisesRegex(ValueError,message):compose(self.spec,c,self.theme,self.catalog)
        for key in ('LayoutCatalog','LayoutContent'):
            from pptflow import layouts
            self.assertEqual(getattr(layouts,key).model_json_schema(),read_json(APP/f'schemas/{key}.schema.json'))

    def test_invalid_compose_preserves_current_spec_and_creates_no_revision(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'project';init_project(p,True)
            before=(p/'project.json').read_bytes()
            c=deepcopy(self.content);c['slides'][0]['headline']='长'*45
            content=Path(folder)/'content.json';write_json(content,c)
            with self.assertRaisesRegex(ValueError,'请先改写'):compose_project(p,content)
            self.assertEqual(before,(p/'project.json').read_bytes())
            self.assertEqual(list((p/'revisions').iterdir()),[])
            write_json(content,self.content);result=compose_project(p,content)
            receipt=read_json(result['receipt'])
            self.assertEqual(set(receipt['files']),{'layout-content.json','theme.json','layouts.json','base-project.json','project.json'})

    def test_chart_and_table_replacements_respect_density_limits(self):
        content=read_json(APP/'tests/fixtures/layout-content.json')
        spec=deepcopy(self.spec)
        spec['datasets']=[dict(datasetId='demo-bars',categories=['长类别标签超过上限十个字']*4,
            series=[dict(name='系列',values=[1,2,3,4])],unit='分',synthetic=True,sourceRefs=[])]
        # Test an actual chart slot independently of other resource-dependent pages.
        content['slides']=[next(p for p in content['slides'] if p['slideId']=='results-short')]
        with self.assertRaisesRegex(ValueError,'results-short/chart.*标签'):compose(spec,content,self.theme,self.catalog)
        content=read_json(APP/'tests/fixtures/layout-content.json');content['slides']=[next(p for p in content['slides'] if p['layoutId']=='comparison')]
        content['slides'][0]['slots']['table']['rows'].extend([['x']*4]*2)
        with self.assertRaisesRegex(ValueError,'comparison/table.*行表格'):compose(spec,content,self.theme,self.catalog)
