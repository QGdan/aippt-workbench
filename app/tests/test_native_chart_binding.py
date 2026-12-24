"""Business-mode in-place chart binding. Real private source is optional, no model."""
import copy, io, json, sys, tempfile, unittest, zipfile
from base64 import b64decode,b64encode
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

APP=Path(__file__).resolve().parents[1]
ROOT=APP.parent
sys.path.insert(0,str(APP/'src'))
from lxml import etree as E
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Pt
from pptflow import template_match,template_library
from pptflow.agent.template_adaptation import compose,validate_matched_objects
from pptflow.agent.codex_tools import MatchedTemplatePage
from pptflow.agent.native_template import NS
from pptflow.runtime import read_json

PRICELESS=ROOT/'.aippt/template-packs/blue-gold-sail/original.pptx'
OLD=ROOT/'aippt-projects/a153ba062992469180862ec62cb42749'
RUN='78261b9c41e1473682d0039d5922f040'
class ChartSlotContract(unittest.TestCase):
    @unittest.skipUnless(PRICELESS.exists() and OLD.exists(),'Optional private 8080 business fixture')
    def test_business_freeze_and_exact_frame_graft(self):
        rq=read_json(OLD/'agent-runs'/RUN/'request.json')
        spec=rq['outlineSnapshot']['outline']
        args=SimpleNamespace(templateId='blue-gold-sail',layoutFamily=None,layoutOverrides={},route='auto',strictRegionSlides=[])
        packs,layout=template_match.freeze_layouts(OLD,spec,args)
        pack=packs[0]; chosen=layout['P03']
        self.assertEqual(chosen['sourceTextPolicy'],'declared-foreground')
        self.assertEqual(chosen['nativeChartBinding']['shapeId'],87)
        page=read_json(OLD/'ai-runs'/RUN/'codex/authoring/pages/P03/template.json')
        value=MatchedTemplatePage.model_validate({k:v for k,v in page.items() if k in MatchedTemplatePage.model_fields})
        profile=next(p for p in pack['adaptation']['pages'] if p['sourceSlide']==9)
        validate_matched_objects(pack,value,profile,selection=chosen)
        page['layoutSelection']=chosen
        source=Presentation(io.BytesIO(b64decode(pack['nativePptxData'])))
        original=source.slides[8]; original_frame=next(sh for sh in original.shapes if sh.shape_id==87)
        def canonical(node):return E.tostring(node,method='c14n',exclusive=True)
        def chart(slide):return next(s for s in slide.shapes if s.has_chart)
        with tempfile.TemporaryDirectory() as td:
            dest=Path(td); overlay=Presentation();overlay.slide_width=source.slide_width;overlay.slide_height=source.slide_height
            sl=overlay.slides.add_slide(overlay.slide_layouts[6]);data=CategoryChartData();data.categories=['4月','5月','6月','7月','8月','9月']
            data.add_series('已确认预约',[360,390,430,480,510,560]);data.add_series('完成服务',[288,320,361,408,439,487])
            sl.shapes.add_chart(XL_CHART_TYPE.LINE,*[Pt(v*.75)for v in [439,148,775,286]],data);overlay.save(dest/'overlay.pptx')
            result=compose(pack,[page],dest/'business',dest/'overlay.pptx',[1],strict_geometry=True)
            after=Presentation(result).slides[0]; self.assertEqual(canonical(original_frame._element),canonical(chart(after)._element))
            self.assertEqual(canonical(original._element.find('p:timing',NS)),canonical(after._element.find('p:timing',NS)))
            self.assertEqual(canonical(original.slide_layout._element),canonical(after.slide_layout._element))
            self.assertEqual(canonical(original.slide_layout.slide_master._element),canonical(after.slide_layout.slide_master._element))
            self.assertEqual([s.shape_id for s in original.shapes],[s.shape_id for s in after.shapes])
            self.assertEqual(chart(after).chart.chart_type,XL_CHART_TYPE.LINE)
            self.assertEqual([tuple(s.values) for s in chart(after).chart.series],[(360,390,430,480,510,560),(288,320,361,408,439,487)])
            from openpyxl import load_workbook
            wb=load_workbook(io.BytesIO(chart(after).chart.part.chart_workbook.xlsx_part.blob),read_only=True); rows=list(wb.active.values)
            self.assertEqual(rows[-1],('9月',560,487));wb.close()
            self.assertNotIn('ENTER THE TITLE HERE',''.join(after._element.xpath('.//a:t/text()')))
            with self.assertRaises(ValueError):compose(pack,[page],dest/'no-chart',None,[],strict_geometry=False)
            incomplete={k:v for k,v in chosen.items() if k!='sourceTextPolicy'}
            with self.assertRaisesRegex(ValueError,'冻结'):
                compose(pack,[dict(page,layoutSelection=incomplete)],dest/'no-policy',dest/'overlay.pptx',[1],strict_geometry=False)
            # Whole-shape animation is preserved. Native chart subelement targets cannot be rebound.
            src=io.BytesIO(b64decode(pack['nativePptxData']));mut=io.BytesIO()
            with zipfile.ZipFile(src) as a, zipfile.ZipFile(mut,'w') as b:
                for i in a.infolist():
                    blob=a.read(i)
                    if i.filename=='ppt/slides/slide9.xml':
                        root=E.fromstring(blob);t=root.find(".//p:spTgt[@spid='87']",NS);E.SubElement(t,'{'+NS['p']+'}graphicEl')
                        blob=E.tostring(root)
                    b.writestr(i,blob)
            changed=mut.getvalue();tampered=dict(pack,nativePptxData=b64encode(changed).decode(),adaptation=dict(pack['adaptation'],sourceSha256=sha256(changed).hexdigest()))
            with self.assertRaisesRegex(ValueError,'动画'):
                validate_matched_objects(tampered,value,profile,selection=chosen)
            with self.assertRaises(ValueError):validate_matched_objects(pack,value,profile,selection=dict(chosen,nativeChartBinding=dict(chosen['nativeChartBinding'],shapeId=99)))

    def test_selection_checks_real_source_and_rotates_to_supported_frame(self):
        """Two nominal trend layouts: the higher-ranked one cannot bind a sequence animation."""
        from unittest.mock import Mock
        from pptflow.agent.goal import GoalRequest
        from pptflow.runtime import write_json
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); doc=Presentation();doc.slide_width=Pt(960);doc.slide_height=Pt(540)
            profiles=[]
            for number in (1,2):
                slide=doc.slides.add_slide(doc.slide_layouts[6])
                title=slide.shapes.add_textbox(Pt(22),Pt(15),Pt(600),Pt(36));title.text='Replace me'
                data=CategoryChartData();data.categories=['X','Y'];data.add_series('Sample',[1,2])
                shape=slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,Pt(150),Pt(112.5),Pt(450),Pt(261),data)
                timing=E.SubElement(slide._element,'{'+NS['p']+'}timing')
                builds=E.SubElement(timing,'{'+NS['p']+'}bldLst')
                target=E.SubElement(builds,'{'+NS['p']+'}bldGraphic',spid=str(shape.shape_id),grpId='0')
                E.SubElement(target,'{'+NS['p']+'}'+('bldSub' if number==1 else 'bldAsOne'))
                profiles.append(dict(sourceSlide=number,matchRole='trend',role='Line',replaceableShapeIds=[shape.shape_id],contentBox=[200,150,600,348],
                    nativeChartSlot=dict(shapeId=shape.shape_id,chartType='line'),
                    foregroundText=[dict(shapeId=title.shape_id,groupPath=[],role='title',action='rewrite')]))
            path=d/'original.pptx';doc.save(path);(d/'overview.png').write_bytes(b'fixture')
            write_json(d/'preview.json',dict(slides=[dict(image='1.jpg'),dict(image='2.jpg')]))
            pack=dict(id='generic-data',title='Test',revision=1,mode='native-pptx',layouts=[],nativePptx='original.pptx',provenance={},
                     adaptation=dict(canvas=[1280,720],pages=profiles,sourceSha256=sha256(path.read_bytes()).hexdigest()))
            outline=dict(pages=[dict(slideId='P1',title='月度趋势',visualSuggestion='折线图',sourceIds=['d'],bullets=['数据'])])
            req=GoalRequest(goal='月度趋势',mode='create',driver='codex',workflowRef='presentation@25',templateId='generic-data',route='template-fill')
            state=Mock();state.model_dump.return_value=dict(sources=[dict(sourceId='d',path='d.csv')],assetManifest=dict(assets=[]))
            with (patch.object(template_match,'load_project',return_value=state),patch.object(template_match,'manifests',return_value=[pack]),
                  patch.object(template_match,'public_folder',return_value=d),patch.object(template_library,'manifests',return_value=[pack]),
                  patch.object(template_library,'public_folder',return_value=d),patch.object(template_library,'pack_folder',return_value=d)):
                proposal=template_match.match_outline(d,outline,req.templateId)
                self.assertEqual(proposal['pages'][0]['selected'],2)
                bad=next(entry for entry in proposal['pages'][0]['options'] if entry['sourceSlide']==1)
                self.assertIn('动画',bad['dataCapabilityIssue'])
                _,frozen=template_match.freeze_layouts(d,outline,req)
                self.assertEqual(frozen['P1']['nativeChartBinding']['sourceSlide'],2)
                with self.assertRaisesRegex(ValueError,'动画'):
                    template_match.freeze_layouts(d,outline,req.model_copy(update={'layoutOverrides':{'P1':1}}))
                # A strict technical drawing is explicit, not an automatic business-page fallback.
                _,strict=template_match.freeze_layouts(d,outline,req.model_copy(update={'layoutOverrides':{'P1':1},'strictRegionSlides':['P1']}))
                self.assertEqual(strict['P1']['sourceTextPolicy'],'strict-region')
                self.assertNotIn('nativeChartBinding',strict['P1'])
                pack['adaptation']['pages']=profiles[:1]
                self.assertIsNone(template_match.match_outline(d,outline,req.templateId)['pages'][0]['selected'])
                with self.assertRaisesRegex(ValueError,'P1'):
                    template_match.freeze_layouts(d,outline,req)
