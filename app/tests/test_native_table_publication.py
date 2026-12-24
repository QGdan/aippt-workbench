"""Publication lineage for original-template native tables, including a derived total."""
import hashlib, json, sys, tempfile, unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from pptx import Presentation
from pptx.util import Inches
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from pptflow.workbench import start_project
from pptflow.runtime import read_json, write_json, sha256
from pptflow.agent.codex_tools import PptTools
from pptflow.agent.data_mapping import CellMap,resolve_map
from pptflow.ingest.tabular import read_tables
from pptflow.office_bridge import import_pptx,build_office


class FrozenTablePublication(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.d=Path(t.name)
        self.root=self.d/'project';start_project(self.root);self.out=self.d/'candidate.pptx'
        self.folder=self.d/'author';self.receipts=self.folder/'pages/P06';self.receipts.mkdir(parents=True)
        self.page=dict(slideId='P06',title='拟议预算上限36万元',notes='预算并非实际支出',sourceIds=['budget'],
                       visualSuggestion='使用原生表，列为“预算项目／拟议金额（万元）”，四行及合计。')
        self.csv=self.root/'budget.csv';self.csv.write_text('预算项目,预算万元\n系统适配,12\n人员培训,6\n试点运营,10\n评估与复盘,8\n',encoding='utf-8')
        self.src=dict(sourceId='budget',path='budget.csv',origin='合成业务',sha256=sha256(self.csv))
        self.ds=resolve_map(CellMap(sourceId='budget',firstDataRow=2,lastDataRow=5,categoryColumn=1,valueColumns=[2]),self.src,read_tables(self.csv),1)
        spec=read_json(self.root/'project.json');spec['sources'].append(self.src);spec['datasets'].append(self.ds);write_json(self.root/'project.json',spec)
        self.headers=['预算项目','拟议金额（万元）'];self.rows=[self.headers,['系统适配','12'],['人员培训','6'],['试点运营','10'],['评估与复盘','8'],['合计','36']]
        self.make(self.rows)
        self.sel=dict(sourceSlide=9,dataRole='table',preserveSourcePage=True,localOverlayKind='table',nativeContentBinding=dict(shapeId=self.ident,sourceSlide=9,sourceKind='chart',outputKind='table',frameBox=[1,1,3,2],animationPolicy='whole-object-only'))
        source_rows = read_tables(self.csv)[0]['rows']
        self.sel['nativeTableDemand']=dict(sourceId='budget',sourceRange='A1:B5',gridRows=6,gridColumns=2,appendTotal=True,rowsDigest=hashlib.sha256(json.dumps(source_rows,ensure_ascii=False,separators=(',',':')).encode()).hexdigest())
        self.obj=dict(id='plannedAmounts',kind='table',dataRef=self.ds['datasetId'],tableHeaders=self.headers,tableTotal=True,includePeriod=True)
        self.save()
    def make(self,rows):
        doc=Presentation();sl=doc.slides.add_slide(doc.slide_layouts[6]);sh=sl.shapes.add_table(len(rows),2,Inches(1),Inches(1),Inches(6),Inches(3));sh.name='原版图框';self.ident=sh.shape_id
        for i,row in enumerate(rows):
            for j,value in enumerate(row):sh.table.cell(i,j).text=value
        doc.save(self.out)
    def save(self):
        write_json(self.receipts/'authored.json',dict(slideId='P06',nativeObjects=[self.obj]))
        write_json(self.receipts/'template.json',dict(slideId='P06',sourceSlide=9,layoutSelection=self.sel,nativeObjects=[self.obj]))
    def publish(self):
        ctx=SimpleNamespace(root=self.root,metadata=dict(layoutSelections={'P06':self.sel}),step=lambda key,title,fn,**kw:fn())
        PptTools.import_authored_output(SimpleNamespace(ctx=ctx,folder=self.folder,pages=[self.page],delivery_pages=lambda:[self.page]),self.out)
        return read_json(self.root/'project.json')
    def proof(self,spec):
        snapshot=read_json(self.root/spec['officeSource']['snapshot'])
        obj=next(e for e in spec['deck']['slides'][0]['elements'] if e['type']=='table')
        return snapshot['mapping']['P06']['bindings'][obj['id']].get('tableSource'),obj
    def test_source_rows_and_derived_total_survive_import_and_build(self):
        spec=self.publish();proof,obj=self.proof(spec)
        self.assertEqual(proof['dataRef'],self.ds['datasetId']);self.assertEqual(proof['sourceRows'],4)
        self.assertEqual([r['cell'] for r in proof['sourceRefs']],['A2:A5','B2:B5','B1'])
        self.assertEqual(proof['sourceHeaders'],['预算项目','预算万元']);self.assertEqual(proof['displayHeaders'],self.headers)
        self.assertEqual(proof['units'],['万元']);self.assertEqual(proof['derivedTotal']['tableRow'],6)
        self.assertFalse(proof['derivedTotal']['isSourceRecord']);self.assertEqual(proof['derivedTotal']['formula'],'SUM')
        self.assertEqual(next(d for d in spec['datasets'] if d['datasetId']==proof['dataRef'])['categories'],self.ds['categories'])
        dest=self.d/'build';dest.mkdir();mapping=build_office(self.root,spec,dest,[])
        self.assertEqual(mapping['slides'][0]['elements'][obj['id']]['tableSource'],proof)
        # A normal row edit is still allowed, but no longer purports to be an unedited source table.
        obj['rows'][1][1]='13';dest=self.d/'edited';dest.mkdir()
        self.assertNotIn('tableSource',build_office(self.root,spec,dest,[])['slides'][0]['elements'][obj['id']])
    def test_wrong_order_labels_total_and_unit_do_not_publish(self):
        for mode in ('pairs','order','sum','unit','headline','frame'):
            with self.subTest(mode=mode):
                rows=deepcopy(self.rows)
                if mode=='pairs':rows[1][1],rows[2][1]=rows[2][1],rows[1][1]
                if mode=='order':rows[1],rows[2]=rows[2],rows[1]
                if mode=='sum':rows[-1][1]='37'
                if mode=='unit':rows[0][1]='拟议金额（元）'
                if mode=='headline':rows[0][1]='实际支出（万元）'
                self.make(rows)
                self.sel['nativeContentBinding']['shapeId']=self.ident+1 if mode=='frame' else self.ident
                self.obj['tableHeaders']=rows[0];self.save()
                old=sha256(self.root/'project.json')
                with self.assertRaisesRegex(ValueError,'TABLE_SOURCE_BINDING'):self.publish()
                self.assertEqual(sha256(self.root/'project.json'),old)
    def test_source_changed_or_wrong_job_rejects_unauthenticated_table(self):
        old=sha256(self.root/'project.json');f=self.receipts/'template.json';row=read_json(f);row['slideId']='P07';write_json(f,row)
        with self.assertRaisesRegex(ValueError,'TABLE_SOURCE_BINDING'):self.publish()
        self.save();self.csv.write_text(self.csv.read_text(encoding='utf-8').replace('系统适配,12','系统适配,6'),encoding='utf-8')
        with self.assertRaisesRegex(ValueError,'TABLE_SOURCE_BINDING'):self.publish()
        self.assertEqual(sha256(self.root/'project.json'),old)
    def test_wrong_frozen_range_digest_or_missing_frame_fails(self):
        baseline=deepcopy(self.sel)
        for key,val in [('sourceRange','A2:B5'),('sourceRange','A1:C5'),('gridRows',5),('gridColumns',3),
                        ('rowsDigest','0'*64),('appendTotal',False),('sourceId','different')]:
            with self.subTest(key=key,val=val):
                self.sel=deepcopy(baseline);self.sel['nativeTableDemand'][key]=val;self.save()
                with self.assertRaisesRegex(ValueError,'TABLE_SOURCE_BINDING'):self.publish()
        self.sel=deepcopy(baseline);self.sel.pop('nativeContentBinding');self.save()
        with self.assertRaisesRegex(ValueError,'TABLE_SOURCE_BINDING'):self.publish()
    def test_equal_cells_in_another_allowed_csv_do_not_inherit_frozen_source(self):
        path=self.root/'others.csv';path.write_bytes(self.csv.read_bytes())
        other=dict(sourceId='other',path='others.csv',origin=self.src['origin'],sha256=sha256(path))
        same=resolve_map(CellMap(sourceId='other',firstDataRow=2,lastDataRow=5,categoryColumn=1,valueColumns=[2]),other,read_tables(path),1)
        self.assertNotEqual(same['datasetId'],self.ds['datasetId'])
        spec=read_json(self.root/'project.json');spec['sources'].append(other);spec['datasets'].append(same);write_json(self.root/'project.json',spec)
        self.page['sourceIds'].append('other');self.obj['dataRef']=same['datasetId'];self.save()
        with self.assertRaisesRegex(ValueError,'TABLE_SOURCE_BINDING'):self.publish()
    def test_displayed_unit_must_match_raw_unit_even_when_alias_appears_in_outline(self):
        for unit in ['元','人次','美元','百万元']:
            with self.subTest(unit=unit):
                headers=['预算项目',f'拟议金额（{unit}）'];self.obj['tableHeaders']=headers
                self.page['visualSuggestion']='列为“'+'／'.join(headers)+'”。';self.save()
                rows=deepcopy(self.rows);rows[0]=headers;self.make(rows)
                with self.assertRaisesRegex(ValueError,'TABLE_SOURCE_BINDING'):self.publish()
    def test_receipts_cannot_silently_downgrade_and_registered_row_locators_cannot_drift(self):
        tf=self.receipts/'template.json';tf.unlink()
        with self.assertRaisesRegex(ValueError,'TABLE_SOURCE_BINDING'):self.publish()
        self.save();af=self.receipts/'authored.json';af.unlink()
        with self.assertRaisesRegex(ValueError,'TABLE_SOURCE_BINDING'):self.publish()
        self.save();row=read_json(af);row['slideId']='P07';write_json(af,row)
        with self.assertRaisesRegex(ValueError,'TABLE_SOURCE_BINDING'):self.publish()
        self.save();spec=read_json(self.root/'project.json')
        spec['datasets'][0]['sourceRefs'][0]['cell']='A3:A6';write_json(self.root/'project.json',spec)
        with self.assertRaisesRegex(ValueError,'TABLE_SOURCE_BINDING'):self.publish()
    def test_repeat_import_and_source_edits_do_not_create_false_live_lineage(self):
        first=self.publish();proof1,obj1=self.proof(first);second=self.publish();proof2,obj2=self.proof(second)
        self.assertEqual(proof1,proof2);self.assertEqual(first['datasets'],second['datasets']);self.assertEqual(obj1['rows'],obj2['rows'])
        self.csv.write_text('预算项目,预算万元\n错误,36\n',encoding='utf8')
        dest=self.d/'edited-source';dest.mkdir()
        self.assertNotIn('tableSource',build_office(self.root,second,dest,[])['slides'][0]['elements'][obj2['id']])
    def test_external_office_table_is_not_falsely_bound(self):
        import_pptx(self.root,self.out,'external.pptx',page_identity=[self.page])
        self.assertIsNone(self.proof(read_json(self.root/'project.json'))[0])
