"""Single-page editorial geometry only: no Office, services, image reads or models."""
from itertools import combinations
from types import SimpleNamespace
from unittest import TestCase
from xml.etree import ElementTree as ET

from pptflow.agent.deck_contract import build_contract, inspect_page
from pptflow.agent.design_decision import feedback
from pptflow.agent.editorial_direction import freeze_direction
from pptflow.agent.editorial_studies import studies
from pptflow.agent.layout_plan import validate_art
from pptflow.agent.page_gallery import Alternative
from pptflow.agent.reader_tasks import freeze
from pptflow.agent.type_scale import advance, inspect_svg


class EditorialStudies(TestCase):
    def setUp(self):
        self.page = dict(slideId='p1', title='未采用的旧标题', bullets=[
            '只统计 A & B 两段岸线，样本不超过 12.5%。',
            '水面反光减弱时更容易辨认岸线', '仅限本次观察，不代表全年。'])
        self.bp = dict(headline='从倒影中辨认岸线', designChoice=dict(relation='evidence'))
        self.book = freeze({}, plain_data=True, separate_duties=True)
        art = freeze_direction(dict(pages=[self.page]), self.book, {}, [], 'editorial')
        self.contract = build_contract(SimpleNamespace(knowledge=self.book, art=art),
            dict(palette=dict(background='#FAF6F0', body='#302925', accent='#A13E2B'),
                 typography=dict(heading='微软雅黑', body='Microsoft YaHei')),
            dict(imageTreatment='保留全景', chartTreatment='同轴', rhythm='观察与论证', exceptions='原版沿用'))

    def candidates(self, **kw):
        return list(studies(self.page, self.bp, self.contract, self.book, **kw))

    def check_geometry(self, alt):
        self.assertIsInstance(alt, Alternative)
        plan = alt.layoutPlan.model_dump(mode='json')
        validate_art(plan, dict(hierarchyVersion=1), alt)
        self.assertEqual(inspect_page(self.contract, alt.svg), {})
        self.assertEqual(inspect_svg(alt.svg, plan, self.book), [])
        review = feedback(self.book, self.page, {}, dict(self.bp, layoutPlan=plan,
                          designChoice=alt.designChoice.model_dump()))
        self.assertEqual(review['spacing'], [])
        self.assertEqual(review['capacity']['unbound'], [])
        self.assertEqual(review['capacity']['warnings'], [])
        root = ET.fromstring(alt.svg)
        self.assertEqual(root.get('viewBox'), '0 0 1280 720')
        self.assertEqual(len(root.findall('.//{*}rect')), 1)
        groups = root.findall('{*}g')
        boxes, copy, sizes = {}, {}, {}
        for g, row in zip(groups, alt.layoutPlan.flow, strict=True):
            self.assertEqual([g.get('id')], row.newIds)
            # The pinned checker reads root coordinates, not the translated local origin.
            self.assertEqual(tuple(map(float, g.get('data-pptx-bounds').split())), row.box)
            x, y, w, h = row.box
            self.assertGreaterEqual(min(x-64, y-48, 1216-x-w, 672-y-h), -.001)
            self.assertGreater(min(w, h), 0)
            boxes[g.get('id')] = row.box
            if not row.contentIds:
                self.assertEqual(row.newIds, ['photo'])
                continue
            key, = row.contentIds
            self.assertNotIn(key, copy)
            copy[key] = ''.join(g.itertext())
            last = 0
            for label in g.findall('{*}text'):
                px = sizes[key] = float(label.get('font-size'))
                bold = label.get('font-weight') == 'bold'
                family = label.get('font-family')
                self.assertEqual(family, '微软雅黑' if bold else 'Microsoft YaHei')
                line = label.text
                self.assertNotIn(line[0], '，。、；：）')
                if '12.5%' in line:
                    self.assertIn('不超过 12.5%', line)
                width = advance(line, px*.75, family, bold)
                self.assertLessEqual(float(label.get('x'))+width, w)
                baseline = float(label.get('y'))
                self.assertGreaterEqual(baseline-px, last)
                last = baseline+px*.25
                self.assertLessEqual(last, h)
        self.assertEqual(copy, dict(title=self.bp['headline'], **{
            f'b{i}': text for i, text in enumerate(self.page['bullets'], 1)}))
        for (x,y,w,h), (u,v,s,t) in combinations(boxes.values(), 2):
            self.assertTrue(x+w <= u or u+s <= x or y+h <= v or v+t <= y)
        return boxes, sizes

    def test_plate_and_caption_use_opposite_axes_without_cropping(self):
        for w,h in [(1600,900), (600,1000)]:
            with self.subTest(aspect=(w,h)):
                photo = dict(assetId='coast', width=w, height=h, path='not-opened.jpg')
                pair = self.candidates(photo=photo)
                self.assertEqual([name for name,_ in pair], ['主图旁注', '题图横读'])
                for _,alt in pair:
                    self.assertEqual(alt.assetPlan.mainSource, 'registered')
                    self.assertIn('coast', alt.assetNeeds[0])
                    image, = ET.fromstring(alt.svg).findall('.//{*}image')
                    self.assertEqual(image.get('href'), 'asset:coast')
                    self.assertAlmostEqual(float(image.get('width'))/float(image.get('height')), w/h)
                (a, sa), (b, sb) = [self.check_geometry(alt) for _,alt in pair]
                self.assertLess(a['photo'][0], a['title'][0])
                self.assertLess(b['title'][0], b['photo'][0])
                self.assertEqual(b['photo'][0], b['b1'][0])
                self.assertLess(sa['title'], sb['title'])

    def test_selected_claim_moves_from_lead_to_conclusion(self):
        pair = self.candidates(focus='b2')
        self.assertEqual([name for name,_ in pair], ['主张先行', '证据先行'])
        for _, alt in pair:
            self.assertEqual(alt.assetPlan.mainSource, 'editable')
            self.assertFalse(alt.assetNeeds)
            self.assertEqual([r.contentIds for r in alt.layoutPlan.flow if r.priority == 'primary'], [['b2']])
        (a, sa), (b, sb) = [self.check_geometry(alt) for _,alt in pair]
        self.assertLess(a['b2'][0], a['b1'][0])
        self.assertGreater(b['b2'][1], b['b3'][1]+b['b3'][3])
        self.assertGreater(sa['b2'], sb['b2'])
        self.assertGreater(sb['b2'], sb['b1'])

    def test_skip_only_the_unfit_path_and_never_guess_another_focus(self):
        self.page['bullets'][1] = 'W'*15+'的观察结果'
        (name, alt), = self.candidates(focus='b2')
        self.assertEqual(name, '证据先行')
        self.check_geometry(alt)
        self.page['bullets'][1] = 'W'*80
        with self.assertRaisesRegex(ValueError, '主张先行.*证据先行'):
            self.candidates(focus='b2')
        for invalid in [None, 'title', 'b4']:
            with self.assertRaisesRegex(ValueError, 'focus'):
                self.candidates(focus=invalid)
