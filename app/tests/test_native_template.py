"""Original-template filling preserves design parts and never adds masking shapes."""
import unittest,zipfile
from io import BytesIO
from pptx import Presentation
from pptx.util import Inches
from lxml import etree as E
from pptflow.agent.native_template import compose_pptx,slide_catalog,NS


class NativeTemplate(unittest.TestCase):
    def source(self):
        deck=Presentation()
        for label in ('原版封面','原版正文'):
            slide=deck.slides.add_slide(deck.slide_layouts[6])
            text=slide.shapes.add_textbox(Inches(1),Inches(1),Inches(5),Inches(1));text.text=label
            text.text_frame.paragraphs[0].runs[0].font.bold=True
            slide.shapes.add_shape(1,Inches(1),Inches(3),Inches(2),Inches(1))
        out=BytesIO();deck.save(out);return out.getvalue()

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
