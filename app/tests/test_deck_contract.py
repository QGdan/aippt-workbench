"""Single-page, in-memory checks for the shared contract; no services or model calls."""
import json
from types import SimpleNamespace
from unittest import TestCase

from pydantic import ValidationError

from pptflow.agent.codex_context import freeze_first_draft_style, palette_profiles
from pptflow.agent.deck_contract import Treatment, build_contract, inspect_page
from pptflow.agent.editorial_direction import freeze_direction
from pptflow.agent.reader_tasks import freeze


CHOICES = dict(imageTreatment='先全景定位，局部保留参照物。', chartTreatment='同单位共轴，精确核查用表。',
               rhythm='固定标题轴，观察与查阅交替。', exceptions='原版沿用原位，下一张自由页回到标题轴。')


def page(content, attrs=''):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" {attrs}>{content}</svg>'


class DeckContract(TestCase):
    def test_director_selects_treatment_not_a_new_palette(self):
        schema = Treatment.model_json_schema()
        self.assertEqual(set(schema['required']), set(CHOICES))
        self.assertTrue(all(field['description'] for field in schema['properties'].values()))
        for key, field in schema['properties'].items():
            self.assertEqual(field['maxLength'], 240)
            text = '字' * field['maxLength']
            model = Treatment.model_validate(CHOICES | {key: ' ' + text + ' '})
            self.assertEqual(getattr(model, key), text)
            with self.assertRaises(ValidationError):
                Treatment.model_validate(CHOICES | {key: text + '长'})
        for change in [dict(palette={}), dict(exceptions='  ')]:
            with self.assertRaises(ValidationError):
                Treatment.model_validate(CHOICES | change)

    def test_actual_frozen_reading_study_is_portable_and_has_no_page_copy(self):
        book = freeze(dict(purpose='会前阅读'), plain_data=True)
        outline = dict(pages=[dict(slideId='privateId', title='本地试排', bullets=['观察细节'])])
        art = freeze_direction(outline, book, {}, [], 'editorial')
        theme = dict(colors=palette_profiles()[-1]['roles'], typography=dict(heading='标题字', body='正文字'))
        tools = SimpleNamespace(theme=theme, knowledge=book, art=art)
        style = dict(palette=dict(background='#123', body='#456'), typography=dict(body='另一字体'))
        contract = build_contract(tools, style, Treatment(**CHOICES))
        self.assertEqual(contract, build_contract(tools, style, CHOICES))
        saved = json.dumps(contract, ensure_ascii=False, allow_nan=False)
        self.assertEqual(json.loads(saved), contract)
        self.assertNotIn('privateId', saved)
        self.assertEqual(contract['colors'], theme['colors'])
        self.assertEqual(contract['treatment'], CHOICES)
        self.assertIn('原版', contract['precedence'])
        typo = contract['typography']
        self.assertEqual(typo['families'], theme['typography'])
        self.assertEqual(typo['typePt'], book['typePt'])
        self.assertEqual(typo['typePt']['number'], book['typePt']['body'])
        self.assertAlmostEqual(typo['typePx']['title'] * .75, book['typePt']['title'], places=3)
        self.assertEqual(typo['leadingRatio'], book['spacing']['leading'])
        layout = contract['layout']
        m = book['spacing']['margin']
        self.assertEqual(layout['framePx'], [m, m, 1280-2*m, 720-2*m])
        self.assertNotIn('leading', layout['spacingPx'])
        study = art['pages']['privateId']['study1280']
        grid = layout['grid']
        self.assertEqual(grid['columns'], sum(art['pages']['privateId']['columns']))
        self.assertEqual(grid['spanXPx'], [study['lead'][0], study['context'][0]+study['context'][2]])
        self.assertEqual(grid['columnWidthPx']*grid['columns']+grid['gutterPx']*(grid['columns']-1),
                         grid['spanXPx'][1]-grid['spanXPx'][0])
        contract['colors'].clear()
        typo['typePt'].clear()
        self.assertTrue(theme['colors'] and book['typePt'])

    def test_template_surface_pairs_and_missing_roles_are_not_reinvented(self):
        theme = dict(colors=dict(paper='#FFFFFF', ink='#111111', accent='#222222', inverse='#FFFFFF'),
                     unresolvedSourceColors=['soft'])
        pack = dict(id='source', mode='native-pptx', revision=1, theme=theme)
        frozen = freeze_first_draft_style([pack])
        tools = SimpleNamespace(theme=theme, ctx=SimpleNamespace(metadata=dict(firstDraftStyle=frozen)))
        style = dict(templatePack='source', palette=dict(soft='#999999'))
        result = build_contract(tools, style, CHOICES)
        self.assertEqual(result['colors']['onAccent'], frozen['templates'][0]['roles']['surfaces']['accent']['onSurface'])
        self.assertNotIn('soft', result['colors'])
        self.assertEqual(result['typography']['families'], {})
        tools.theme = None
        result = build_contract(tools, dict(palette=dict(body='#abc', background='#FFF', accent='unknown')), CHOICES)
        self.assertEqual(result['colors'], dict(ink='#AABBCC', paper='#FFFFFF'))

    def setUp(self):
        tools = SimpleNamespace(theme=None, knowledge=dict(typePt=dict(title=30, body=19, qualification=15), plainData=True))
        self.contract = build_contract(tools, dict(palette=dict(body='#112233')), CHOICES)

    def test_reports_concrete_inherited_declarations_not_palette_scores(self):
        svg = page('''<g id="copy" transform="translate(40 20)" font-size="25.33px" fill="#123">
            <text>说明<tspan style="font-size:12pt;fill:#abcdef">限定</tspan></text>
            <text font-size="16" fill="#ABCDEF">重复</text></g>''')
        feedback = inspect_page(self.contract, svg)
        self.assertEqual(set(feedback), {'deviations', 'advisory'})
        rows = {v['kind']: v for v in feedback['deviations']}
        self.assertEqual(len(feedback['deviations']), 2)
        self.assertEqual(rows['color']['actual'], '#ABCDEF')
        self.assertEqual(rows['typePt'], dict(kind='typePt', elementId='copy', actualPt=12, referencePt=15,
                                             referenceRole='qualification'))
        clean = page('''<defs><path fill="#ABC"/></defs><text fill="#123" font-size="25.33px">正文</text>
            <g display="none"><text font-size="12pt">隐藏</text></g>
            <g data-pptx-replace-with="chart"><rect fill="#ABC"/></g><rect fill="url(#grad)"/>''')
        self.assertEqual(inspect_page(self.contract, clean), {})

    def test_plain_quantity_uses_body_reference_even_at_a_valid_title_size(self):
        mark = '<text font-size="40">约30万元</text>'
        row = inspect_page(self.contract, page(mark))['deviations'][0]
        self.assertEqual((row['actualPt'], row['referencePt']), (30, 19))
        self.assertEqual(inspect_page(self.contract, page(mark, 'data-pptx-page-role="cover"')), {})
        span = '<text font-size="40"><tspan>约30万元</tspan></text>'
        self.assertEqual(inspect_page(self.contract, page(span))['deviations'][0]['referencePt'], 19)
        self.assertEqual(inspect_page(self.contract, page(span.replace('<tspan>', '预算<tspan>'))), {})
        self.contract['typography']['plainData'] = False
        self.assertEqual(inspect_page(self.contract, page(mark)), {})

    def test_unmarked_foreground_is_not_a_free_page_on_hybrid_or_original_routes(self):
        svg = page('<rect fill="#abc"/>')
        style = dict(palette=dict(body='#123'))
        for meta in (dict(executionRoute=dict(id='hybrid')), dict(layoutSelections=dict(p=dict(sourceSlide=7)))):
            tools = SimpleNamespace(ctx=SimpleNamespace(metadata=meta))
            self.assertEqual(inspect_page(build_contract(tools, style, CHOICES), svg), {})
        meta = dict(executionRoute=dict(id='template-fill'), layoutSelections=dict(p=dict(sourceSlide=None)))
        tools = SimpleNamespace(ctx=SimpleNamespace(metadata=meta))
        self.assertIn('deviations', inspect_page(build_contract(tools, style, CHOICES), svg))

    def test_skip_fragments_bad_xml_and_template_layers(self):
        mark = '<rect fill="#abc"/>'
        for source in ('', '<svg>', mark, f'<svg>{mark}</svg>', page(mark).replace('1280', '640'),
                       page(mark, 'data-pptx-master="original"'), page(mark, 'data-pptx-layout="original"'),
                       page(f'<g data-pptx-layer="layout">{mark}</g>'),
                       page(f'<g data-pptx-placeholder="chart">{mark}</g>')):
            with self.subTest(source=source):
                self.assertEqual(inspect_page(self.contract, source), {})
