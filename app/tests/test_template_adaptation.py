"""Native grafting must preserve artwork, editable data and independent pages."""
import base64,tempfile,unittest,zipfile
from io import BytesIO
from pathlib import Path
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches
from pptflow.agent.template_adaptation import compose,TemplatePage,validate_page


class TemplateAdaptation(unittest.TestCase):
    def test_typed_marker_fills_missing_canvas_and_duplicate_bounds(self):
        from lxml import etree
        pack=dict(adaptation=dict(canvas=[1280,720],pages=[dict(sourceSlide=1,contentBox=[100,100,900,500])]))
        page=TemplatePage(slideId='P03',sourceSlide=1,explanation='real failed-call shape',texts=[],
            svg='<svg xmlns="http://www.w3.org/2000/svg"><g data-workbench-object="trend"/></svg>',
            nativeObjects=[dict(id='trend',kind='chart',dataRef='actual',box=dict(x=200,y=200,w=400,h=300))])
        validate_page(pack,page);root=etree.fromstring(page.svg.encode())
        self.assertEqual(root.get('viewBox'),'0 0 1280 720')
        self.assertEqual(list(map(float,root[0].get('data-pptx-bounds').split())),[200,200,400,300])

    def test_duplicate_layout_chart_workbook_and_real_notes(self):
        original=Presentation();slide=original.slides.add_slide(original.slide_layouts[6])
        text=slide.shapes.add_textbox(Inches(1),Inches(1),Inches(5),Inches(1));text.text='Original title'
        art=slide.shapes.add_shape(1,0,0,Inches(.3),Inches(5));art_id=art.shape_id
        slide.notes_slide.notes_text_frame.text='Original note'
        buf=BytesIO();original.save(buf)
        pack=dict(nativePptxData=base64.b64encode(buf.getvalue()).decode(),adaptation=dict(pages=[dict(sourceSlide=1,replaceableShapeIds=[])]))
        pages=[dict(sourceSlide=1,texts=[dict(shapeId=text.shape_id,text='Title '+str(i))],replaceShapeIds=[],explanation='source evidence') for i in range(2)]
        overlay=Presentation();s=overlay.slides.add_slide(overlay.slide_layouts[6]);data=CategoryChartData();data.categories=['Apr','May'];data.add_series('Actual',[41,27])
        s.shapes.add_chart(XL_CHART_TYPE.LINE,Inches(1),Inches(2),Inches(5),Inches(2),data)
        s.shapes.add_table(2,2,Inches(1),Inches(4),Inches(5),Inches(1)).table.cell(0,0).text='Budget'
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);overlay.save(folder/'overlay.pptx')
            out=compose(pack,pages,folder/'result',folder/'overlay.pptx',[2],[dict(notes='Note A',sourceIds=['source']),dict(notes='Note B',sourceIds=['source'])])
            result=Presentation(out);self.assertEqual(len(result.slides),2)
            self.assertEqual(result.slides[0].shapes[0].text,'Title 0')
            self.assertEqual(result.slides[1].shapes[0].text,'Title 1')
            chart=next(s.chart for s in result.slides[1].shapes if s.has_chart)
            self.assertEqual(list(chart.series[0].values),[41,27]);self.assertTrue(chart.part.chart_workbook.xlsx_part.blob)
            self.assertTrue(any(s.has_table for s in result.slides[1].shapes))
            for s in result.slides:self.assertEqual(s.shapes[1]._element.xml,art._element.xml)
            self.assertIn('Note A',result.slides[0].notes_slide.notes_text_frame.text)
            self.assertIn('Note B',result.slides[1].notes_slide.notes_text_frame.text)
            from pptflow.checks import native_content
            evidence=native_content(out,[dict(slideId='P01',notes='Note A'),dict(slideId='P02',notes='Note B')])
            self.assertTrue(evidence['allOutlineNotesPresent'])
            with zipfile.ZipFile(BytesIO(buf.getvalue())) as before,zipfile.ZipFile(out) as after:
                for n in before.namelist():
                    if n.startswith(('ppt/slideMasters/','ppt/slideLayouts/','ppt/theme/')):self.assertEqual(before.read(n),after.read(n),n)

    def test_only_declared_content_can_be_replaced(self):
        pack=dict(adaptation=dict(pages=[dict(sourceSlide=1,replaceableShapeIds=[5],contentBox=[100,100,900,500])]))
        page=TemplatePage(slideId='P01',sourceSlide=1,explanation='test',texts=[],replaceShapeIds=[6])
        with self.assertRaises(ValueError):validate_page(pack,page)
        page.replaceShapeIds=[5];page.svg='<svg xmlns="http://www.w3.org/2000/svg"><g data-pptx-bounds="0 0 1280 720"/></svg>'
        with self.assertRaises(ValueError):validate_page(pack,page)


if __name__=='__main__':unittest.main()
