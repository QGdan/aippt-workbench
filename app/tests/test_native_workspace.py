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
        value=resolve_map(mapping,dict(sourceId='source',origin='合成演示数据',path='sources/data.csv',sha256='a'*64),[table],1)
        self.assertEqual(value['series'][0]['values'],[32,51]);self.assertTrue(value['synthetic']);self.assertEqual(value['sourceRefs'][1]['cell'],'B2:B3')
        with self.assertRaisesRegex(ValueError,'单位'):resolve_map(mapping.model_copy(update={'unit':'美元'}),dict(sourceId='source'),[table],1)

    def test_v21_mapping_identity_and_exact_unit_conversion(self):
        from pptflow.agent.data_mapping import CellMap,resolve_map
        source=dict(sourceId='sheet',origin='real',path='data.csv',sha256='a'*64)
        table=dict(sheet=None,rows=[['季度','收入（万元）','成本（万元）','占比（%）','变化（百分点）','数量（千份）'],['Q1','12','4','6','3','2']],formulas=[],mergedCells=[])
        def pick(column,unit,target=None):
            return CellMap(sourceId='sheet',categoryColumn=1,valueColumns=[column],firstDataRow=2,lastDataRow=2,unit=unit,targetUnit=target)
        first=resolve_map(pick(2,'万元'),source,[table],1,strict=True)
        self.assertEqual(first['datasetId'],resolve_map(pick(2,'万元'),source,[table],7,strict=True)['datasetId'])
        self.assertNotEqual(first['datasetId'],resolve_map(pick(3,'万元'),source,[table],1,strict=True)['datasetId'])
        self.assertNotEqual(first['datasetId'],resolve_map(pick(2,'万元'),{**source,'sha256':'b'*64},[table],1,strict=True)['datasetId'])
        for col,incorrect in [(2,'元'),(4,'百分点'),(5,'%'),(6,'份')]:
            with self.assertRaisesRegex(ValueError,'单位'):resolve_map(pick(col,incorrect),source,[table],1,strict=True)
        converted=resolve_map(pick(2,'万元','元'),source,[table],1,strict=True)
        self.assertEqual((converted['unit'],converted['series'][0]['values']),('元',[120000]))
        spaced={**table,'rows':[['季度','收入( 万元 )','成本（万元）','占比（%）','变化（百分点）','数量（千份）'],*table['rows'][1:]]}
        self.assertEqual(resolve_map(pick(2,'万元','元'),source,[spaced],1,strict=True)['series'][0]['name'],'收入(元)')
        count=resolve_map(pick(6,'千份','份'),source,[table],1,strict=True)
        self.assertEqual((count['unit'],count['series'][0]['values']),('份',[2000]))
        with self.assertRaisesRegex(ValueError,'百分点'):resolve_map(pick(4,'%','百分点'),source,[table],1,strict=True)

    def test_v21_batched_map_data_preserves_existing_and_is_idempotent(self):
        from types import SimpleNamespace
        from pptflow.workbench import start_project
        from pptflow.ingest.service import ingest_project
        from pptflow.agent.codex_tools import PptTools,DataMapInput
        from pptflow.runtime import read_json,sha256
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)/'project';start_project(root);file=Path(temporary)/'data.csv'
            file.write_text('季度,收入（万元）,成本（万元）\nQ1,12,4\n',encoding='utf8')
            ingest_project(root,file,'sheet','real')
            tool=PptTools.__new__(PptTools);tool.ctx=SimpleNamespace(root=root,metadata={'skillBundle':{'workflow':{'revision':21}}})
            def selection(col):return DataMapInput.model_validate({'datasets':[{'sourceId':'sheet','categoryColumn':1,'valueColumns':[col],'firstDataRow':2,'lastDataRow':2,'unit':'万元'}]})
            from pptflow.agent.mutation import operation,committed_result
            from pptflow.agent.workbench import PersistentTasks
            from unittest.mock import Mock,patch
            marker=operation.set('run:codex:tool-map')
            try:registered=tool.map_data(selection(2))
            finally:operation.reset(marker)
            saved_result=committed_result(root,'run:codex:tool-map')['result']
            self.assertEqual(saved_result,registered)
            store=Mock();store.step.return_value=None;store.get.return_value={'expectedToken':sha256(root/'project.json')}
            bench=SimpleNamespace(root=root,spec_path=root/'project.json',store=store)
            forbidden=Mock(side_effect=AssertionError('committed action must not repeat'))
            self.assertEqual(PersistentTasks._step(bench,{'id':'run'},'codex:tool-map','data',forbidden,mutates=True),registered)
            forbidden.assert_not_called()
            with patch('pptflow.agent.workbench.committed_result',return_value={'result':None}):
                with self.assertRaisesRegex(ValueError,'缺少业务收据'):PersistentTasks._step(bench,{'id':'run'},'legacy','data',forbidden,mutates=True)
            first=registered['datasets'][0];second=tool.map_data(selection(3))['datasets'][0]
            self.assertNotEqual(first['datasetId'],second['datasetId'])
            saved=read_json(root/'project.json');self.assertEqual(next(d for d in saved['datasets'] if d['datasetId']==first['datasetId']),first)
            token=sha256(root/'project.json');again=tool.map_data(selection(2));self.assertTrue(again['reused']);self.assertEqual(sha256(root/'project.json'),token)
            # Materialize the already-bound income data after cost registration.
            (root/'svg_output').mkdir(exist_ok=True);config=runtime();path,svg,item=prototype('19_chart_insight.svg','chart')
            item=item.model_copy(update={'dataRef':first['datasetId'],'axisTitle':'万元'})
            rendered=apply_template(materialize_objects(__import__('lxml').etree.tostring(svg,encoding='unicode'),[item],saved['datasets'],root/'objects',config),path)
            (root/'svg_output/001.svg').write_text(rendered,encoding='utf8');deck=Presentation(export_native(root,config,native=True))
            chart=next(shape.chart for shape in deck.slides[0].shapes if shape.has_chart)
            self.assertEqual(list(chart.series[0].values),[12])
            self.assertIn('万元',chart.series[0].name)
            # Conversion must reach both chart cache and embedded Excel workbook.
            converted=tool.map_data(DataMapInput.model_validate({'datasets':[{'sourceId':'sheet','categoryColumn':1,'valueColumns':[2],'firstDataRow':2,'lastDataRow':2,'unit':'万元','targetUnit':'元'}]}))['datasets'][0]
            item=item.model_copy(update={'dataRef':converted['datasetId'],'axisTitle':'元'})
            rendered=apply_template(materialize_objects(__import__('lxml').etree.tostring(svg,encoding='unicode'),[item],[converted],root/'converted-objects',config),path)
            (root/'svg_output/001.svg').write_text(rendered,encoding='utf8');deck=Presentation(export_native(root,config,native=True))
            chart=next(shape.chart for shape in deck.slides[0].shapes if shape.has_chart)
            self.assertEqual(list(chart.series[0].values),[120000]);self.assertIn('元',chart.series[0].name);self.assertNotIn('万元',chart.series[0].name)
            from openpyxl import load_workbook
            from io import BytesIO
            book=load_workbook(BytesIO(chart.part.chart_workbook.xlsx_part.blob),data_only=True)
            self.assertEqual(book.active.cell(2,2).value,120000);book.close()

    def test_v21_data_commit_before_step_receipt_restarts_without_second_write(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from pptflow.workbench import start_project
        from pptflow.ingest.service import ingest_project
        from pptflow.agent.codex_tools import PptTools,DataMapInput
        from pptflow.agent.store import TaskStore
        from pptflow.agent.workbench import PersistentTasks
        from pptflow.agent.mutation import operation
        from pptflow.runtime import sha256,read_json
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)/'project';start_project(root);source=Path(temporary)/'data.csv';source.write_text('季度,收入（万元）\nQ1,12\n',encoding='utf8');ingest_project(root,source,'sheet','real')
            store=TaskStore(Path(temporary)/'state');token=sha256(root/'project.json')
            job,lease=store.create(root,'request','fingerprint','agent',token,b'{}',{},'test');lease.close()
            name='codex:tool-map';store.start_step(root,job['id'],name,'map')
            tool=PptTools.__new__(PptTools);tool.ctx=SimpleNamespace(root=root,metadata={'skillBundle':{'workflow':{'revision':21}}})
            selection=DataMapInput.model_validate({'datasets':[{'sourceId':'sheet','categoryColumn':1,'valueColumns':[2],'firstDataRow':2,'lastDataRow':2,'unit':'万元'}]})
            marker=operation.set(job['id']+':'+name)
            try:expected=tool.map_data(selection)
            finally:operation.reset(marker)
            committed_token=sha256(root/'project.json');revision=read_json(root/'project.json')['deck']['revision']
            store.update(root,job['id'],status='interrupted')
            resumed,lease=store.resume(root,job['id'])
            try:
                self.assertEqual(resumed['expectedToken'],committed_token)
                bench=SimpleNamespace(root=root,spec_path=root/'project.json',store=store);forbidden=Mock(side_effect=AssertionError('must not repeat'))
                result=PersistentTasks._step(bench,resumed,name,'map',forbidden,mutates=True)
                forbidden.assert_not_called();self.assertEqual(result,expected);self.assertEqual(read_json(root/'project.json')['deck']['revision'],revision)
            finally:lease.close()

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
