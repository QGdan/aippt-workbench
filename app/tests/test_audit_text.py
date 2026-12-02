import unittest
from lxml import etree as E
from pptflow.audit import drawing_text


class NativeText(unittest.TestCase):
    def test_multiline_table_cell_preserves_paragraphs_and_soft_breaks(self):
        body=E.fromstring(b'<a:txBody xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:p><a:r><a:t>2,200</a:t></a:r><a:br/><a:r><a:t>5,461</a:t></a:r></a:p><a:p><a:r><a:t>50</a:t></a:r><a:r><a:t> cases</a:t></a:r></a:p></a:txBody>')
        self.assertEqual(drawing_text(body),'2,200\n5,461\n50 cases')
        self.assertNotEqual(drawing_text(body),'2,2005,46150 cases')
