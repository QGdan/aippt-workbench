"""Offline, generated suites: select/verify a content frame by what it can actually produce."""
import base64, io, json, sys, tempfile, unittest
from contextlib import ExitStack
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from lxml import etree as E
from pptx import Presentation
from pptx.util import Pt
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE

APP=Path(__file__).resolve().parents[1];sys.path.insert(0,str(APP/'src'))
from pptflow import template_match as matcher,template_library as library
from pptflow.workbench import start_project
from pptflow.ingest import ingest_project
from pptflow.runtime import read_json,write_json
from pptflow.agent.native_template import NS
from pptflow.agent.content_frame import table_demand,source_plan,native_table_data
from pptflow.agent.template_adaptation import validate_matched_objects
from pptflow.agent.codex_tools import MatchedTemplatePage

class ContentFrame(unittest.TestCase):
    def setUp(self):
        self.td=tempfile.TemporaryDirectory();self.addCleanup(self.td.cleanup);self.tmp=Path(self.td.name);self.project=self.tmp/'proj';start_project(self.project)
        f=self.tmp/'dataset.csv';f.write_text('Category,Amount\\nFirst,3\\nSecond,6\\n'.replace('\\n','\n'),encoding='utf8');ingest_project(self.project,f,'values','Synthetic example')
        self.p={'slideId':'S40','title':'Amounts','objective':'Use supplied rows','visualSuggestion':'原生明细表，含合计','bullets':['Allocation'],'sourceIds':['values']}
        self.o={'pages':[self.p]};self.args=SimpleNamespace(templateId='unrelated-suite',route='template-fill',layoutFamily=None,layoutOverrides={},strictRegionSlides=[])
        deck=Presentation();deck.slide_width=Pt(960);deck.slide_height=Pt(540);data=CategoryChartData();data.categories=['a','b'];data.add_series('source',(1,2))
        def shape(sl,x,y,w,h,txt):
            o=sl.shapes.add_textbox(*[Pt(v) for v in (x,y,w,h)]);o.text=txt;return o
        a=deck.slides.add_slide(deck.slide_layouts[6]);a0=shape(a,15,10,300,32,'Example title');shape(a,160,110,400,180,'Existing content NOT authorized to remove')
        b=deck.slides.add_slide(deck.slide_layouts[6]);b0=shape(b,15,10,310,40,'Old title')
        for i in range(3):shape(b,0,0,1,1,'')
        self.fr=b.shapes.add_chart(XL_CHART_TYPE.LINE,Pt(187.5),Pt(112.5),Pt(525),Pt(225),data).shape_id
        def pf(n,sh):return {'sourceSlide':n,'matchRole':'table' if n==1 else 'trend','contentBox':[210,135,760,340],'foregroundText':[{'shapeId':sh.shape_id,'groupPath':[],'role':'title','action':'rewrite'}]}
        pa,pb=pf(1,a0),pf(2,b0);pb['replaceableShapeIds']=[self.fr];pb['nativeContentSlot']={'sourceKind':'chart','sourceChartType':'line','shapeId':self.fr,'allowedOutputs':['chart:line','table'],'animationPolicy':'whole-object-only'}
        timing=E.SubElement(b._element,'{'+NS['p']+'}timing');grp=E.SubElement(timing,'{'+NS['p']+'}bldLst');whole=E.SubElement(grp,'{'+NS['p']+'}bldGraphic',spid=str(self.fr),grpId='0');E.SubElement(whole,'{'+NS['p']+'}bldAsOne')
        self.bytes=io.BytesIO();deck.save(self.bytes);self.raw=self.bytes.getvalue();(self.tmp/'original.pptx').write_bytes(self.raw)
        self.profile=pb;self.pack={'id':'unrelated-suite','title':'Test suite','revision':1,'mode':'native-pptx','layouts':[],'nativePptx':'original.pptx','theme':{},'adaptation':{'canvas':[1280,720],'sourceSha256':sha256(self.raw).hexdigest(),'pages':[pa,pb]}}
        (self.tmp/'overview.png').write_bytes(b'overview');write_json(self.tmp/'preview.json',{'slides':[{'image':'a.jpg'},{'image':'b.jpg'}]})
        stack=ExitStack();self.addCleanup(stack.close)
        for mod in (matcher,library):
            stack.enter_context(patch.object(mod,'manifests',return_value=[self.pack]));stack.enter_context(patch.object(mod,'public_folder',return_value=self.tmp))
        stack.enter_context(patch.object(library,'pack_folder',return_value=self.tmp))
    def test_other_suite_rejects_occupied_nominal_table_and_finds_native_frame(self):
        p=matcher.match_outline(self.project,self.o,self.args.templateId,self.args.route)['pages'][0];self.assertEqual(p['selected'],2)
        self.assertTrue(next(r for r in p['options'] if r['sourceSlide']==1)['dataCapabilityIssue'])
        pk,selections=matcher.freeze_layouts(self.project,self.o,self.args);s=selections['S40'];self.assertFalse(s['locked']);self.assertEqual(s['nativeContentBinding']['shapeId'],self.fr);self.assertNotIn('nativeChartBinding',s)
        self.assertEqual((s['nativeTableDemand']['gridRows'],s['nativeTableDemand']['gridColumns']),(4,2))
        # An incompatible author cannot sneak a chart through a table selection.
        val=MatchedTemplatePage(slideId='S40',sourceSlide=2,texts=[dict(shapeId=2,text='Actual amount')],explanation='x',svg='<svg xmlns="http://www.w3.org/2000/svg"><g data-workbench-object="a"/></svg>',nativeObjects=[dict(id='a',kind='chart',dataRef='d',box=dict(x=250,y=150,w=700,h=300))])
        with self.assertRaisesRegex(ValueError,'原生表'):validate_matched_objects(pk[0],val,self.profile,selection=s)
        self.profile['nativeContentSlot']['allowedOutputs']=['chart:line']
        with self.assertRaisesRegex(ValueError,'不会自动'):matcher.freeze_layouts(self.project,self.o,self.args)
    def test_changed_source_or_point_build_cannot_be_bound(self):
        demand=table_demand(read_json(self.project/'project.json'),self.p)
        tampered={**self.pack,'adaptation':{**self.pack['adaptation'],'sourceSha256':'0'*64}}
        with self.assertRaisesRegex(ValueError,'指纹'):source_plan(tampered,self.profile,self.raw,'table','S40',demand)
        d=Presentation(io.BytesIO(self.raw));s=d.slides[1];whole=s._element.find('.//p:bldGraphic',NS);whole.remove(whole[0]);E.SubElement(whole,'{'+NS['p']+'}bldSub')
        st=io.BytesIO();d.save(st);raw=st.getvalue();m={**self.pack,'adaptation':{**self.pack['adaptation'],'sourceSha256':sha256(raw).hexdigest()}}
        with self.assertRaisesRegex(ValueError,'动画'):source_plan(m,self.profile,raw,'table','S40',demand)
        fake={**self.profile,'nativeContentSlot':{**self.profile['nativeContentSlot'],'sourceChartType':'column'}}
        with self.assertRaisesRegex(ValueError,'实际输入图种'):source_plan(self.pack,fake,self.raw,'table','S40',demand)
        with self.assertRaisesRegex(ValueError,'来源表格'):source_plan(self.pack,self.profile,self.raw,'table','S40',{**demand,'minHeight':999})
    def test_verified_frame_does_not_authorize_covering_crossing_foreground(self):
        from pptx.enum.shapes import MSO_SHAPE
        doc=Presentation(io.BytesIO(self.raw));sl=doc.slides[1]
        sl.shapes.add_shape(MSO_SHAPE.RECTANGLE,Pt(212),Pt(134),Pt(26),Pt(22))
        b=io.BytesIO();doc.save(b);raw=b.getvalue()
        pack={**self.pack,'adaptation':{**self.pack['adaptation'],'sourceSha256':sha256(raw).hexdigest()}}
        with self.assertRaisesRegex(ValueError,'遮'):source_plan(pack,self.profile,raw,'table','S40',table_demand(read_json(self.project/'project.json'),self.p))
    def test_typed_table_actual_grid_dimensions_type_and_shared_chart_compatibility(self):
        d=Presentation();d.slide_width=Pt(960);d.slide_height=Pt(540);s=d.slides.add_slide(d.slide_layouts[6]);sh=s.shapes.add_table(4,2,Pt(187.5),Pt(112.5),Pt(525),Pt(225))
        frame=dict(frameBox=[250,150,700,300]);need=dict(gridRows=4,gridColumns=2);args=([1280,720],(d.slide_width,d.slide_height))
        self.assertIsNotNone(native_table_data(s._element,frame,need,*args))
        with self.assertRaisesRegex(ValueError,'行/列'):native_table_data(s._element,frame,dict(gridRows=3,gridColumns=2),*args)
        with self.assertRaisesRegex(ValueError,'尺寸'):native_table_data(s._element,dict(frameBox=[250,150,700,200]),need,*args)
        native=Presentation(io.BytesIO(self.raw));bad=native.slides[1]._element
        with self.assertRaisesRegex(ValueError,'原生'):native_table_data(bad,frame,need,*args)
        plan=source_plan(self.pack,self.profile,self.raw,'trend','S40');self.assertEqual(plan['nativeChartBinding']['shapeId'],self.fr)
    def test_unknown_or_ambiguous_grid_is_not_an_executable_plan(self):
        doc={'sourceId':'values','blocks':[{'kind':'table','rows':[['Items','unit'],['a','4']],'locator':{'cell':'A1:B2'}}]}
        for hint in ['native table without summation','明细表，不设合计','native table without a total row']:
            self.assertEqual(table_demand({'documents':[doc]},{**self.p,'visualSuggestion':hint})['gridRows'],2)
        changed={'sourceId':'values','blocks':[{'kind':'table','rows':[['Items','unit'],['a','40']],'locator':{'cell':'A1:B2'}}]}
        self.assertNotEqual(table_demand({'documents':[doc]},self.p)['rowsDigest'],table_demand({'documents':[changed]},self.p)['rowsDigest'])
        with self.assertRaisesRegex(ValueError,'一份'):table_demand({'documents':[doc,doc]},self.p)
