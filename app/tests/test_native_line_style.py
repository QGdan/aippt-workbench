"""Typed line-chart display choices: dense/clear, repeated anchors, hard all, and contrast."""
import sys,unittest
from pathlib import Path
APP=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(APP/'src'))
from pptflow.agent.native_workspace import NativeObject,data_object
from pptflow.agent.native_line_style import line_plan,contrast,readable_color
import json

def series(*rows):
    return [{'name':name,'values':values} for name,values in rows]
class NativeLineStyle(unittest.TestCase):
    def setUp(self):
        self.data=series(('预约',[360,390,430,480,510,560]),('完成',[288,320,361,408,439,487]))
        self.cats=['2026-%02d'%n for n in range(4,10)]
    def test_dense_business_redundancy_and_all(self):
        meta=dict(width=775,height=286,categories=self.cats,series=self.data,style={},axes={'value':{'major_unit':100}})
        seen=['9月预约560件，完成487件']
        compact=line_plan(meta,'auto',seen)
        self.assertTrue(compact['crowded']);self.assertTrue(compact['endRepeated'])
        self.assertEqual(compact['shown'],[[0],[0]])
        required=line_plan(meta,'all',seen)
        self.assertEqual(required['shown'],[list(range(6)),list(range(6))])
        self.assertNotEqual(required['positions'][0][-1],required['positions'][1][-1])
        self.assertNotEqual(required['styles'][0],required['styles'][1])
        self.assertFalse(line_plan(meta,'auto',['9月预算1560元和4870元'])['endRepeated'])
        self.assertEqual(line_plan(meta,'off',seen)['shown'],[[],[]])
    def test_roomy_clear_chart_keeps_every_label(self):
        a=line_plan(dict(width=1100,height=590,categories=['X','Y'],series=series(('Top',[95,90]),('Low',[12,20])),style={}),'auto',[])
        self.assertFalse(a['crowded'])
        self.assertEqual(a['shown'],[[0,1],[0,1]])
    def test_bounded_to_multiseries_line_and_source_data(self):
        for kind,rows,wanted in [('column',self.data,False),('line',[self.data[0]],False),('line',self.data,True)]:
            obj=NativeObject(id='trend',kind='chart',chartType=kind,showValues=True,box={'x':10,'y':10,'w':775,'h':286})
            marker=data_object(obj,dict(categories=self.cats,series=rows))
            self.assertEqual(marker.get('data-pptflow-line-policy') is not None,wanted)
            payload=json.loads(marker[0].text)
            self.assertEqual([s['values'] for s in payload['series']],[s['values'] for s in rows])
            if wanted:
                self.assertGreaterEqual(min(contrast(c,'#FFFFFF') for c in payload['style']['colors'][:2]),4.5)
                self.assertEqual(payload['axes']['value']['minimum'],0)
        for bg in ('#FFFFFF','#121928'):
            self.assertGreaterEqual(contrast(readable_color('#91B1C7',bg),bg),4.5)

    def test_final_chart_xml_hard_all_and_off_in_real_export(self):
        from tempfile import TemporaryDirectory
        from zipfile import ZipFile
        from lxml import etree as E
        from pptflow.agent.native_workspace import materialize_objects
        from pptflow.agent.upstream_studio import export_native
        from pptx import Presentation
        from copy import deepcopy
        with TemporaryDirectory() as temp:
            p=Path(temp); (p/'svg_output').mkdir(); (p/'notes').mkdir()
            for n,show in enumerate((True,False),1):
                obj=NativeObject(id='trend',kind='chart',chartType='line',dataRef='d',showValues=show,lineValueLabels='all',axisTitle='件',box=dict(x=110,y=150,w=775,h=286))
                svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720"><g data-workbench-object="trend"/></svg>'
                out=materialize_objects(svg,[obj],[dict(datasetId='d',categories=self.cats,series=deepcopy(self.data))],p,{'python':sys.executable})
                (p/'svg_output'/f'{n:03d}.svg').write_text(out,encoding='utf-8')
                (p/'notes'/f'{n:03d}.md').write_text('Chart output acceptance.',encoding='utf-8')
            final=export_native(p,{'python':sys.executable},native=True,local_font_metrics=True)
            d=Presentation(final);ns={'c':'http://schemas.openxmlformats.org/drawingml/2006/chart','a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
            with ZipFile(final) as z:
                for n in (0,1):
                    chart=next(s.chart for s in d.slides[n].shapes if s.has_chart)
                    raw=z.read(str(chart.part.partname).lstrip('/'));self.assertIn(b"encoding='UTF-8'",raw[:75])
                    r=E.fromstring(raw);self.assertEqual(r.xpath('//c:valAx/c:scaling/c:min/@val',namespaces=ns),['0'])
                    self.assertEqual(r.xpath('//c:ser/c:spPr/a:ln/a:prstDash/@val',namespaces=ns),['solid','dash'])
                    self.assertEqual(r.xpath('//c:ser/c:marker/c:symbol/@val',namespaces=ns),['circle','diamond'])
                    if n==0:
                        self.assertEqual(r.xpath('//c:ser/c:dLbls/c:dLblPos/@val',namespaces=ns),['t','b'])
                        self.assertEqual(r.xpath('//c:ser/c:dLbls/c:showVal/@val',namespaces=ns),['1','1'])
                        self.assertEqual(r.xpath('//c:dLbl/c:delete',namespaces=ns),[])  # Every requested value visible.
                    else:self.assertFalse(r.xpath('//c:dLbls/c:showVal[@val="1"]',namespaces=ns))
                    self.assertEqual([list(s.values) for s in chart.series],[x['values'] for x in self.data])
