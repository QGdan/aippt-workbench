"""Verify published in-place charts keep original tabular lineage through Office import."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from pptflow.workbench import start_project
from pptflow.runtime import read_json,write_json,sha256
from pptflow.office_bridge import import_pptx
from pptflow.agent import chart_binding


class FrozenChartPublication(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.d=Path(temp.name);self.project=self.d/'project';start_project(self.project)
        self.folder=self.d/'author';(self.folder/'pages/P03').mkdir(parents=True)
        self.page={'slideId':'P03','title':'Confirmed bookings','notes':''}
        self.author={'id':'monthlyTrend','kind':'chart','chartType':'line','dataRef':'originalCsv'}
        write_json(self.folder/'pages/P03/authored.json',{'nativeObjects':[self.author]})
        self.dataset={'datasetId':'originalCsv','categories':['Apr','May'],'series':[{'name':'Bookings','values':[7,11]}],
                      'unit':'bookings','period':'2026','synthetic':False,'sourceRefs':[{'sourceId':'records','cell':'B2:B3'}]}
        spec=read_json(self.project/'project.json')
        source=self.project/'original.csv';source.write_text('month,Bookings\nApr,7\nMay,11\n',encoding='utf-8')
        spec['sources'].append(dict(sourceId='records',path='original.csv',origin='business input',sha256=sha256(source)))
        spec['datasets'].append(self.dataset);write_json(self.project/'project.json',spec)
        self.output=self.d/'candidate.pptx';self.frame=self.make_deck()
        self.selected={'sourceSlide':1,'nativeChartBinding':{'sourceSlide':1,'shapeId':self.frame,'chartType':'line'}}
        self.receipt={'slideId':'P03','sourceSlide':1,'layoutSelection':self.selected,'nativeObjects':[self.author]}
        write_json(self.folder/'pages/P03/template.json',self.receipt)
    def make_deck(self,values=(7,11),categories=('Apr','May'),label='Bookings',duplicate=False):
        deck=Presentation();sl=deck.slides.add_slide(deck.slide_layouts[6])
        block=sl.shapes.add_textbox(Inches(.1),Inches(.1),Inches(3),Inches(.6));block.text=self.page['title']
        def add(name,points,x):
            data=CategoryChartData();data.categories=list(categories);data.add_series(label,list(points))
            chart=sl.shapes.add_chart(XL_CHART_TYPE.LINE, Inches(x), Inches(1), Inches(3), Inches(2), data)
            chart.name=name;return chart.shape_id
        frame=add('Original diagram 86',values,.2)
        if duplicate:add('monthlyTrend',values,4)
        deck.save(self.output);return frame
    def keywords(self,frame=None):
        args=chart_binding.publication_binding_args(self.folder,[self.page],{'P03':self.selected})
        if frame is not None:args['frozen_chart_bindings']['P03']['shapeId']=frame
        return args
    def do_import(self,**kwargs):
        import_pptx(self.project,self.output,'candidate.pptx',page_identity=[self.page],**kwargs)
        spec=read_json(self.project/'project.json');return spec,[e for e in spec['deck']['slides'][0]['elements'] if e['type']=='chart']
    def test_renamed_frame_keeps_data_source_and_repeat_import_is_stable(self):
        self.make_deck(duplicate=True)
        for attempt in (1,2):
            spec,charts=self.do_import(**self.keywords())
            self.assertEqual(charts[0]['dataRef'],'originalCsv')
            self.assertNotEqual(charts[1]['dataRef'],'originalCsv','an unrelated chart has the author name')
            source=next(d for d in spec['datasets'] if d['datasetId']=='originalCsv')
            self.assertEqual(source['sourceRefs'][0]['sourceId'],'records');self.assertEqual(source['unit'],'bookings')
            self.assertEqual(source['period'],'2026');self.assertEqual(source['series'],self.dataset['series'])
    def test_wrong_target_or_different_csv_data_is_not_silently_imported(self):
        for scenario in ('wrong-id','value','category','series'):
            with self.subTest(scenario=scenario):
                self.make_deck(values=(7,13) if scenario=='value' else (7,11),
                    categories=('Apr','Jun') if scenario=='category' else ('Apr','May'),
                    label='Other' if scenario=='series' else 'Bookings')
                old=sha256(self.project/'project.json')
                with self.assertRaisesRegex(ValueError,'CHART_SOURCE_BINDING'):
                    self.do_import(**self.keywords(self.frame+1 if scenario=='wrong-id' else self.frame))
                self.assertEqual(sha256(self.project/'project.json'),old)
    def test_swapped_series_values_for_one_month_are_not_the_same_dataset(self):
        spec=read_json(self.project/'project.json')
        ds=next(d for d in spec['datasets'] if d['datasetId']=='originalCsv')
        ds['series'].append({'name':'Services','values':[5,9]})
        write_json(self.project/'project.json',spec)
        deck=Presentation(self.output)
        chart=next(s.chart for s in deck.slides[0].shapes if s.has_chart)
        wrong=CategoryChartData();wrong.categories=['Apr','May']
        wrong.add_series('Bookings',[5,11]);wrong.add_series('Services',[7,9])
        chart.replace_data(wrong);deck.save(self.output)
        old=sha256(self.project/'project.json')
        with self.assertRaisesRegex(ValueError,'CHART_SOURCE_BINDING'):self.do_import(**self.keywords())
        self.assertEqual(sha256(self.project/'project.json'),old)
    def test_missing_or_other_release_receipt_fails_before_import(self):
        f=self.folder/'pages/P03/template.json'
        for receipt in ({},dict(self.receipt,slideId='P04'),
                        dict(self.receipt,nativeObjects=[dict(self.author,dataRef='anotherCsv')])):
            write_json(f,receipt)
            with self.assertRaisesRegex(ValueError,'CHART_SOURCE_BINDING'):self.keywords()
        write_json(f,self.receipt)
        with self.assertRaisesRegex(ValueError,'CHART_SOURCE_BINDING'):
            chart_binding.publication_binding_args(self.folder,[self.page],{})
    def test_editable_workbook_only_mismatch_is_rejected(self):
        import io,zipfile
        from openpyxl import load_workbook
        with zipfile.ZipFile(self.output) as z:
            entries={name:z.read(name) for name in z.namelist()}
        xlsx=next(name for name in entries if name.endswith('.xlsx'))
        book=load_workbook(io.BytesIO(entries[xlsx]));book.active['B2']=100
        changed=io.BytesIO();book.save(changed);book.close();entries[xlsx]=changed.getvalue()
        with zipfile.ZipFile(self.output,'w',zipfile.ZIP_DEFLATED) as z:
            for name,blob in entries.items():z.writestr(name,blob)
        old=sha256(self.project/'project.json')
        with self.assertRaisesRegex(ValueError,'CHART_SOURCE_BINDING'):
            self.do_import(**self.keywords())
        self.assertEqual(sha256(self.project/'project.json'),old)
    def test_missing_authored_binding_cannot_fall_back_to_names(self):
        write_json(self.folder/'pages/P03/authored.json',{'nativeObjects':[]})
        with self.assertRaisesRegex(ValueError,'CHART_SOURCE_BINDING'):self.keywords()
    def test_unpromised_office_import_remains_available(self):
        spec,charts=self.do_import()
        self.assertNotEqual(charts[0]['dataRef'],'originalCsv')
        fresh=next(d for d in spec['datasets'] if d['datasetId']==charts[0]['dataRef'])
        self.assertTrue(fresh['sourceRefs'][0]['sourceId'].startswith('office_source_'))
