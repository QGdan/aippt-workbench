"""Official native-object export and real template contracts; no model fixtures."""
from pathlib import Path
import tempfile,unittest
from pptx import Presentation
from pptflow.agent.native_workspace import VENDOR,NativeObject,materialize_objects,apply_template,xml,tag,export_bindings
from pptflow.agent.upstream_studio import export_native
from pptflow.runtime import runtime

DATA=dict(datasetId='sample',categories=['Q1','Q2','Q3'],categoryLabel='季度',series=[dict(name='演示收入',values=[10,20,30])],unit='万元',period='2026',synthetic=True)


def prototype(file,kind):
    path='templates/layouts/presentation_core/templates/'+file;root=xml((VENDOR/path).read_text(encoding='utf-8'))
    for node in root.iter():
        if node.text and '{{' in node.text:node.text='原生工具演示'
    slot=next(e for e in root if e.get('data-pptx-placeholder')==kind);slot.clear(keep_tail=True)
    original=xml((VENDOR/path).read_text(encoding='utf-8'));identity=next(e for e in original if e.get('data-pptx-placeholder')==kind);slot.attrib.update(identity.attrib)
    marker=xml('<g xmlns="http://www.w3.org/2000/svg" data-workbench-object="data" data-pptx-carrier="true"/>');slot.append(marker)
    x,y,w,h=map(float,slot.get('data-pptx-bounds').split())
    return path,root,NativeObject(id='data',kind=kind,dataRef='sample',box=dict(x=x,y=y,w=w,h=h))


class NativeWorkspace(unittest.TestCase):
    def test_group_marker_inheritance_is_explicit_and_child_overrides_survive(self):
        source='<svg xmlns="http://www.w3.org/2000/svg"><g marker-end="url(#end)"><line id="a"/><g marker-start="url(#start)" marker-end="none"><line id="b"/><path id="c" marker-end="url(#own)"/><rect id="d"/></g></g></svg>'
        with tempfile.TemporaryDirectory() as directory:
            result=xml(materialize_objects(source,[],[],Path(directory),{}))
        by_id={n.get('id'):n for n in result.iter() if n.get('id')}
        self.assertFalse(result.xpath('//*[local-name()="g"]/@marker-end'))
        self.assertEqual(by_id['a'].get('marker-end'),'url(#end)')
        self.assertEqual(by_id['b'].get('marker-end'),'none');self.assertEqual(by_id['b'].get('marker-start'),'url(#start)')
        self.assertEqual(by_id['c'].get('marker-end'),'url(#own)');self.assertIsNone(by_id['d'].get('marker-end'))

    def test_design_context_uses_asset_id_instead_of_image_bytes(self):
        from pptflow.agent.upstream_studio import design_svg
        from PIL import Image
        import base64
        with tempfile.TemporaryDirectory() as temporary:
            file=Path(temporary)/'image.png';Image.new('RGB',(32,32),'blue').save(file)
            uri='data:image/png;base64,'+base64.b64encode(file.read_bytes()).decode()
            source=f'<svg xmlns="http://www.w3.org/2000/svg"><image x="10" width="100" href="{uri}"/></svg>'
            value=design_svg(source,[dict(assetId='photo',path=str(file))]);self.assertIn('asset:photo',value);self.assertNotIn('data:image',value);self.assertIn('width="100"',value)

    def test_data_mapping_reads_original_cells_and_rejects_invented_units(self):
        from pptflow.agent.data_mapping import CellMap,resolve_map
        table=dict(sheet=None,rows=[['季度','收入(万元)','报告期'],['Q1','32','2026'],['Q2','51','2026']],formulas=[],mergedCells=[])
        mapping=CellMap(sourceId='source',categoryColumn=1,valueColumns=[2],firstDataRow=2,lastDataRow=3,unit='万元',period='2026')
        value=resolve_map(mapping,dict(sourceId='source',origin='合成演示数据',path='sources/data.csv'),[table],1)
        self.assertEqual(value['series'][0]['values'],[32,51]);self.assertTrue(value['synthetic']);self.assertEqual(value['sourceRefs'][1]['cell'],'B2:B3')
        with self.assertRaisesRegex(ValueError,'单位'):resolve_map(mapping.model_copy(update={'unit':'美元'}),dict(sourceId='source'),[table],1)

    def test_preset_and_icon_are_real_resources(self):
        from lxml import etree as E
        with tempfile.TemporaryDirectory() as temporary:
            folder=Path(temporary);(folder/'svg_output').mkdir();config=runtime()
            path='templates/layouts/presentation_core/templates/07_blank.svg';source=(VENDOR/path).read_text(encoding='utf-8');root=xml(source)
            group=E.SubElement(root,tag('g'),id='visual',attrib={'data-pptx-bounds':'100 100 600 300'})
            for id in ['decision','search']:E.SubElement(group,tag('g'),attrib={'data-workbench-object':id})
            items=[NativeObject(id='decision',kind='preset',preset='flowChartDecision',box=dict(x=100,y=100,w=300,h=200)),NativeObject(id='search',kind='icon',icon='tabler-outline/search',box=dict(x=500,y=150,w=64,h=64))]
            value=apply_template(materialize_objects(E.tostring(root,encoding='unicode'),items,[],folder,config),path)
            (folder/'svg_output/001.svg').write_text(value,encoding='utf-8');deck=Presentation(export_native(folder,config,native=True))
            self.assertTrue(any('custGeom' in s._element.xml or 'prstGeom' in s._element.xml for s in deck.slides[0].shapes))

    def test_real_chart_table_and_layouts_survive_official_export(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder=Path(temporary);(folder/'svg_output').mkdir();config=runtime()
            from lxml import etree as E
            for index,(file,kind) in enumerate([('19_chart_insight.svg','chart'),('20_table_summary.svg','table')],1):
                path,root,item=prototype(file,kind)
                value=materialize_objects(E.tostring(root,encoding='unicode'),[item],[DATA],folder/str(index),config)
                value=apply_template(value,path);(folder/'svg_output'/f'{index:03d}.svg').write_text(value,encoding='utf-8')
            result=export_native(folder,config,native=True);deck=Presentation(result)
            chart=next(s.chart for s in deck.slides[0].shapes if s.has_chart)
            self.assertEqual(list(chart.series[0].values),[10,20,30])
            self.assertTrue(chart.plots[0].has_data_labels)
            table=next(s.table for s in deck.slides[1].shapes if s.has_table)
            self.assertEqual(table.cell(3,1).text,'30')
            self.assertEqual(table.cell(1,2).text,'2026');self.assertEqual(table.cell(0,0).text,'季度')
            self.assertEqual(len(deck.slide_masters),1);self.assertEqual(len(deck.slide_layouts),2)
            from pptflow.workbench import start_project
            from pptflow.office_bridge import import_pptx
            from pptflow.runtime import read_json,write_json
            project=folder/'project';start_project(project);spec=read_json(project/'project.json');spec['datasets']=[DATA];write_json(project/'project.json',spec)
            chart_shape=next(s for s in deck.slides[0].shapes if s.has_chart)
            identity=[dict(slideId='first',title='图表',notes=''),dict(slideId='second',title='表格',notes='')]
            bindings=export_bindings(folder,identity,{'first':{'data':'sample'}})
            import_pptx(project,result,'generated.pptx',page_identity=identity,dataset_bindings=bindings)
            saved=read_json(project/'project.json');mapped=next(e for e in saved['deck']['slides'][0]['elements'] if e['type']=='chart');self.assertEqual(mapped['dataRef'],'sample');self.assertEqual(saved['datasets'][0]['unit'],'万元');self.assertTrue(saved['datasets'][0]['synthetic'])

    def test_template_rejects_missing_slots_and_unknown_data(self):
        with self.assertRaisesRegex(ValueError,'槽位'):apply_template('<svg xmlns="http://www.w3.org/2000/svg"/>','templates/layouts/presentation_core/templates/01_title_slide.svg')
        with tempfile.TemporaryDirectory() as temporary:
            item=NativeObject(id='data',kind='chart',dataRef='missing',box=dict(x=50,y=50,w=400,h=300))
            with self.assertRaisesRegex(ValueError,'已有数据集'):materialize_objects('<svg xmlns="http://www.w3.org/2000/svg"><g data-workbench-object="data"/></svg>',[item],[],Path(temporary),runtime())

    def test_native_table_total_and_headers_preserve_original_dataset(self):
        from copy import deepcopy
        from lxml import etree as E
        original=deepcopy(DATA)
        with tempfile.TemporaryDirectory() as temporary:
            folder=Path(temporary);(folder/'svg_output').mkdir();config=runtime()
            path,root,item=prototype('20_table_summary.svg','table')
            item=item.model_copy(update=dict(tableTotal=True,tableHeaders=['季度','拟议金额（万元）','报告期']))
            value=apply_template(materialize_objects(E.tostring(root,encoding='unicode'),[item],[DATA],folder/'objects',config),path)
            (folder/'svg_output/001.svg').write_text(value,encoding='utf-8')
            deck=Presentation(export_native(folder,config,native=True))
            table=next(s.table for s in deck.slides[0].shapes if s.has_table)
            self.assertEqual(table.cell(0,1).text,'拟议金额（万元）')
            self.assertEqual((table.cell(4,0).text,table.cell(4,1).text),('合计','60'))
            self.assertTrue(table.cell(4,1).text_frame.paragraphs[0].runs[0].font.bold)
        self.assertEqual(DATA,original)
