"""The minimum-height template chart must remain native and keep its full meaning."""
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import unittest

from lxml import etree
from openpyxl import load_workbook
from pptx import Presentation

from pptflow.agent.native_workspace import NativeObject, data_object, materialize_objects
from pptflow.agent.upstream_studio import export_native


DATA = {'datasetId': 'sample', 'categories': ['A', 'B'], 'unit': '个',
        'series': [{'name': '样本量', 'values': [2, 5]}]}
THEME = {'colors': {'paper': '#FFFFFF', 'surface': '#FFFFFF', 'ink': '#123A62',
                    'muted': '#56718B', 'accent': '#0B5CA2', 'secondary': '#4D9BE8',
                    'tertiary': '#C9AD69', 'line': '#C9DCEE', 'inverse': '#FFFFFF'},
         'typography': {'body': 'Microsoft YaHei'}}
NS = {'c': 'http://schemas.openxmlformats.org/drawingml/2006/chart',
      'a': 'http://schemas.openxmlformats.org/drawingml/2006/main'}


def chart(w=400, h=80, kind='column'):
    return NativeObject(id='metric', kind='chart', dataRef='sample', chartType=kind,
                        axisTitle='个', showValues=True, box={'x': 140, 'y': 322, 'w': w, 'h': h})


class CompactNativeChart(unittest.TestCase):
    def test_min_height_single_series_exports_native_right_key_without_moving_frame(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" '
               'viewBox="0 0 1280 720" lang="zh-CN"><g data-workbench-object="metric"/></svg>')
        config = {'python': sys.executable}
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / 'svg_output').mkdir()
            rendered = materialize_objects(svg, [chart()], [DATA], folder, config, THEME)
            (folder / 'svg_output/001.svg').write_text(rendered, encoding='utf8')
            deck = Presentation(export_native(folder, config, native=True))
            self.assertEqual(len(deck.slides), 1)
            self.assertEqual(len(deck.slides[0].shapes), 1)
            shape = deck.slides[0].shapes[0]
            self.assertTrue(shape.has_chart)
            self.assertEqual((shape.left, shape.top, shape.width, shape.height),
                             tuple(v * 9525 for v in (140, 322, 400, 80)))
            chart_part = shape.chart.part
            xml = etree.fromstring(chart_part.blob)
            self.assertEqual(xml.xpath('//c:legend/c:legendPos/@val', namespaces=NS), ['r'])
            self.assertEqual(xml.xpath('//c:barChart/c:barDir/@val', namespaces=NS), ['col'])
            self.assertEqual(xml.xpath('//c:ser/c:tx//c:pt/c:v/text()', namespaces=NS), ['样本量'])
            self.assertEqual(xml.xpath('//c:ser/c:cat//c:pt/c:v/text()', namespaces=NS), ['A', 'B'])
            self.assertEqual([float(v) for v in xml.xpath('//c:ser/c:val//c:pt/c:v/text()', namespaces=NS)], [2, 5])
            self.assertEqual(xml.xpath('//c:dLbls/c:showVal/@val', namespaces=NS), ['1'])
            self.assertEqual(xml.xpath('//c:title//a:t/text()', namespaces=NS), ['个'])
            book = load_workbook(BytesIO(chart_part.chart_workbook.xlsx_part.blob), read_only=True)
            try:
                rows = list(book.active.values)
                self.assertEqual(rows[0][1], '样本量')
                self.assertEqual(rows[1:], [('A', 2), ('B', 5)])
            finally:
                book.close()

    def test_normal_height_narrow_multiseries_line_and_unthemed_layouts_keep_their_key(self):
        multi = {**DATA, 'series': [*DATA['series'], {'name': '对照', 'values': [1, 3]}]}
        cases = [(chart(w=360), DATA, THEME, 'right'), (chart(h=96), DATA, THEME, 'right'),
                 (chart(h=112), DATA, THEME, 'top'), (chart(w=320), DATA, THEME, 'top'),
                 (chart(), multi, THEME, 'top'),
                 (chart(), {**DATA, 'categories': ['A', 'B', 'C'],
                            'series': [{'name': '样本量', 'values': [2, 5, 3]}]}, THEME, 'top'), (chart(kind='line'), DATA, THEME, 'top'),
                 (chart(), DATA, None, 'bottom')]
        for item, data, theme, expected in cases:
            with self.subTest(item=item, theme=bool(theme), series=len(data['series'])):
                node = data_object(item, data, theme)
                metadata = json.loads(node[0].text)
                self.assertTrue(metadata['show_legend'])
                self.assertEqual(metadata['legend_position'], expected)
