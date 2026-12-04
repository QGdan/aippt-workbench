"""Original-template filling preserves design parts and never adds masking shapes."""
import unittest,zipfile
from io import BytesIO
from pptx import Presentation
from pptx.util import Inches
from lxml import etree as E
from pptflow.agent.native_template import compose_pptx,slide_catalog,fill_slide,NS


class NativeTemplate(unittest.TestCase):
    def test_rich_text_patch_keeps_units_emphasis_paragraphs_and_noop_bytes(self):
        deck=Presentation();slide=deck.slides.add_slide(deck.slide_layouts[6])
        shape=slide.shapes.add_textbox(Inches(1),Inches(1),Inches(5),Inches(1))
        p=shape.text_frame.paragraphs[0]
        for text,bold in [('营收：',False),('100',True),('万元',False)]:
            run=p.add_run();run.text=text;run.font.bold=bold
        shape.text_frame.add_paragraph().text='统计口径保持'
        data=BytesIO();deck.save(data);source=data.getvalue()
        pages=[dict(sourceSlide=1,texts=[dict(shapeId=shape.shape_id,text=shape.text)])]
        self.assertEqual(compose_pptx(source,pages),source)
        pages[0]['texts'][0]['text']='营收：1200万元\n统计口径保持'
        result=compose_pptx(source,pages);actual=Presentation(BytesIO(result)).slides[0].shapes[0]
        self.assertEqual(actual.text,'营收：1200万元\n统计口径保持')
        self.assertEqual([(r.text,r.font.bold) for r in actual.text_frame.paragraphs[0].runs],
                         [('营收：',False),('1200',True),('万元',False)])
        with zipfile.ZipFile(BytesIO(source)) as a,zipfile.ZipFile(BytesIO(result)) as b:
            old=E.fromstring(a.read('ppt/slides/slide1.xml'));new=E.fromstring(b.read('ppt/slides/slide1.xml'))
            self.assertEqual(E.tostring(old.findall('.//a:p',NS)[1]),E.tostring(new.findall('.//a:p',NS)[1]))

    def source(self):
        deck=Presentation()
        for label in ('原版封面','原版正文'):
            slide=deck.slides.add_slide(deck.slide_layouts[6])
            text=slide.shapes.add_textbox(Inches(1),Inches(1),Inches(5),Inches(1));text.text=label
            text.text_frame.paragraphs[0].runs[0].font.bold=True
            slide.shapes.add_shape(1,Inches(1),Inches(3),Inches(2),Inches(1))
        out=BytesIO();deck.save(out);return out.getvalue()

    def test_nested_group_slide_coordinates(self):
        deck=Presentation();slide=deck.slides.add_slide(deck.slide_layouts[6])
        outer=slide.shapes.add_group_shape();inner=outer.shapes.add_group_shape()
        shape=inner.shapes.add_textbox(Inches(1),Inches(1),Inches(2),Inches(1));shape.text='嵌套文字'
        outer.left=Inches(3);outer.top=Inches(2)
        data=BytesIO();deck.save(data);row=slide_catalog(data.getvalue())[0]['texts'][0]
        self.assertEqual(row['groupPath'],[outer.shape_id,inner.shape_id])
        self.assertAlmostEqual(row['boxPt']['x'],216,places=1)
        self.assertAlmostEqual(row['boxPt']['y'],144,places=1)
        self.assertIn('marginsPt',row)

    def test_preserves_geometry_media_theme_relationships_and_text_style(self):
        source=self.source();catalog=slide_catalog(source)
        pages=[dict(sourceSlide=2,texts=[dict(shapeId=catalog[1]['texts'][0]['shapeId'],text='新内容')])]
        result=compose_pptx(source,pages);deck=Presentation(BytesIO(result))
        self.assertEqual(len(deck.slides),1);self.assertEqual(deck.slides[0].shapes[0].text,'新内容')
        self.assertTrue(deck.slides[0].shapes[0].text_frame.paragraphs[0].runs[0].font.bold)
        with zipfile.ZipFile(BytesIO(source)) as before,zipfile.ZipFile(BytesIO(result)) as after:
            self.assertEqual(set(before.namelist()),set(after.namelist()))
            for name in before.namelist():
                if name not in ('ppt/presentation.xml','ppt/slides/slide2.xml'):self.assertEqual(before.read(name),after.read(name),name)
            original=E.fromstring(before.read('ppt/slides/slide2.xml'));filled=E.fromstring(after.read('ppt/slides/slide2.xml'))
            for root in (original,filled):
                for body in root.findall('.//p:txBody',NS):body.getparent().remove(body)
            self.assertEqual(E.tostring(original),E.tostring(filled))

    def test_rejects_unknown_missing_or_duplicate_objects_and_reused_pages(self):
        source=self.source();ident=slide_catalog(source)[0]['texts'][0]['shapeId']
        for texts in ([],[dict(shapeId=999,text='a')],[dict(shapeId=ident,text='a')]*2):
            with self.assertRaises(ValueError):compose_pptx(source,[dict(sourceSlide=1,texts=texts)])
        with self.assertRaises(ValueError):compose_pptx(source,[dict(sourceSlide=1,texts=[dict(shapeId=ident,text='a')])]*2)
