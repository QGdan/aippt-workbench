"""Frozen color roles, @22 capability inheritance, and template-free @23 authoring."""
import ast
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from pptflow.agent.codex_driver import frozen_methods
from pptflow.agent.codex_tools import PptTools, PageInput, publication_current
from pptflow.agent.goal import GoalRequest
from pptflow.agent.inspection import registered_workflows, skill_detail
from pptflow.agent.skills import load_bundle
from pptflow.agent.stage_methods import production_bundle
from pptflow.agent.upstream_studio import StudioDirection
from pptflow.runtime import APP, read_json, sha256, write_json
from pptflow.workbench import ModelSession, Workbench, start_project


FROZEN_22 = {
    "app/agent-skills/ppt-art-director-v9/SKILL.md": "c521503e1a6c05eb8e2ab0046399cb818e068c23521af906828bdfb2b4b7d081",
    "app/agent-skills/ppt-upstream-author-v9/SKILL.md": "60b626bf2eb306b1af8ddc7b3f762187cb758edb60f8cca98ae037b12431ea19",
    "app/agent-skills/ppt-art-director-v9/skill.json": "99789aa2e2375e4bf608d253bda0f9253bbca86d4358fdc703031eb418afb10f",
    "app/agent-skills/ppt-upstream-author-v9/skill.json": "0b572bafa6dabd757a06ee28b9827de43a90614407e0b69126c13c0e80c38519",
    "app/agent-skills/workflows/presentation-v22.json": "bed39ff67a37b0103dee311a5273fa493035d434ee866deee102d59eed5e4c2f"
}


class ColorWorkflow(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / 'project'
        start_project(self.root)
        self.pages = [dict(slideId='P01', title='风险需核对', notes='原始限定保留')]
        self.metadata = dict(
            skillBundle=production_bundle('presentation@23'),
            outlineSnapshot={'outline': {'pages': self.pages}},
            executionRoute={'id': 'svg-native'}, templatePackages=[],
            contextContractVersion=3, svgTemplateContextVersion=2, config={})
        self.ctx = SimpleNamespace(root=self.root, folder=self.root/'codex',
            request=GoalRequest(goal='单页色调', mode='create', driver='codex'),
            metadata=self.metadata, job={'id': 'local'}, name='codex',
            bench=SimpleNamespace(store=Mock()))
        self.ctx.step = lambda name, title, action, **kw: action()
        self.tools = PptTools(self.ctx)

    def direction(self):
        return StudioDirection.model_validate(dict(
            rationale='无模板，选择浅底以保持正文清楚', visualStyle='editorial',
            palette=dict(background='#F7F8FA', body='#17212E', secondary='#526171',
                         accent='#005FA3', risk='#A32D28'),
            typography={'body': 'Microsoft YaHei'}, motif='content', templatePack='',
            pages=[dict(slideId='P01', visualBlueprint='浅底深字，风险配“待确认”，不用颜色单独区分',
                relationship='文字及符号冗余', blueprint=dict(
                    readerQuestion='风险是什么', takeaway='风险需核对', dominantVisual='文字与状态',
                    evidencePlacement='notes', adjacentContrast='沿用角色色',
                    pageMode='svg-native', layoutRef=None))]))

    def read(self, **selectors):
        parts = []
        offset = 0
        while True:
            model = self.tools.calls['ppt_context'][0]
            result = self.tools.context(model.model_validate(dict(selectors, offset=offset)))
            if result.get('format') != 'json-fragment':
                return result
            parts.append(result['text'])
            offset = result['nextOffset']
            if offset is None:
                return json.loads(''.join(parts))

    def test_registry_keeps_22_frozen_and_resolves_23_skills(self):
        for path, expected in FROZEN_22.items():
            with self.subTest(path=path):
                self.assertEqual(hashlib.sha256((APP.parent/path).read_bytes()).hexdigest(), expected)
        old = load_bundle('presentation@22')
        new = load_bundle('presentation@23')
        self.assertEqual(new.workflow.productionProfile, old.workflow.productionProfile)
        self.assertEqual(new.workflow.templateWorkspace, old.workflow.templateWorkspace)
        self.assertEqual(new.workflow.templateThemes, old.workflow.templateThemes)
        self.assertEqual([s.stageId for s in new.workflow.stages], [s.stageId for s in old.workflow.stages])
        for previous, current in zip(old.workflow.stages, new.workflow.stages):
            expected = [r.replace('ppt-art-director@9', 'ppt-art-director@10')
                         .replace('ppt-upstream-author@9', 'ppt-upstream-author@10') for r in previous.skills]
            self.assertEqual(current.skills, expected)
        self.assertIn('presentation@25', [w['ref'] for w in registered_workflows()])
        for name in ('ppt-art-director', 'ppt-upstream-author'):
            prior = skill_detail(name+'@9')
            current = skill_detail(name+'@10')
            self.assertTrue(current['instructions'].startswith(prior['instructions'].rstrip()))
            self.assertEqual(current['tools'], prior['tools'])
            self.assertEqual(current['mcpTools'], prior['mcpTools'])
            for required in ('background', 'body', 'secondary', 'accent', 'risk',
                             '4.5:1', '3:1', '文字/符号冗余', 'Office', '视觉未查', '未选模板'):
                self.assertIn(required, current['instructions'])

    def test_every_22_revision_membership_inherits_to_23(self):
        # A registered bundle alone cannot catch a silently omitted runtime branch.
        for path in (APP/'src/pptflow/agent').glob('*.py'):
            if path.name == 'codex_context.py':
                continue
            tree = ast.parse(path.read_text(encoding='utf-8-sig'))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Compare):
                    continue
                for operator, comparator in zip(node.ops, node.comparators):
                    if not isinstance(operator, (ast.In, ast.NotIn)) or not isinstance(comparator, (ast.Tuple, ast.List, ast.Set)):
                        continue
                    values = [part.value for part in comparator.elts if isinstance(part, ast.Constant)]
                    for previous, current in ((22, 23), ('presentation@22', 'presentation@23')):
                        if previous in values:
                            with self.subTest(file=path.name, line=node.lineno):
                                self.assertIn(current, values)

    def test_tool_schemas_and_permissions_match_22_for_native_and_empty_packs(self):
        native = dict(id='local', mode='native-pptx', theme={}, adaptation={'pages': [{'sourceSlide': 1}]})
        for packs in ([], [native]):
            with self.subTest(native=bool(packs)):
                catalogs = []
                for revision in (22, 23):
                    metadata = deepcopy(self.metadata)
                    metadata.update(skillBundle=production_bundle('presentation@'+str(revision)), templatePackages=packs)
                    tool = PptTools(SimpleNamespace(**{**vars(self.ctx), 'metadata': metadata}))
                    catalogs.append({item['name']: item for item in tool.catalog()})
                self.assertEqual(catalogs[0].keys(), catalogs[1].keys())
                for name in catalogs[0]:
                    if name != 'ppt_invoke_skill':
                        self.assertEqual(catalogs[0][name], catalogs[1][name])
                wrapper = json.dumps(catalogs[1]['ppt_invoke_skill'], ensure_ascii=False)
                self.assertIn('ppt-upstream-author@10', wrapper)
                self.assertIn('ppt-art-director@10', wrapper)
        body, receipts = frozen_methods(self.metadata)
        self.assertIn('色调设计', body)
        self.assertEqual({r['ref'] for r in receipts},
                         {'ppt-art-director@10', 'ppt-upstream-author@10', 'ppt-deck-editor@6', 'ppt-deliver@6'})

    def test_audience_notes_reach_export_without_changing_frozen_outline(self):
        from pptflow.agent.codex_context import freeze_first_draft_style
        self.assertNotIn('speakerNotesAppend', self.tools.calls['ppt_write_page'][0].model_fields)
        self.metadata['skillBundle'] = production_bundle('presentation@24')
        self.metadata['firstDraftStyle'] = freeze_first_draft_style([], audience_notes=True)
        self.tools = PptTools(self.ctx)
        self.assertEqual(self.metadata['firstDraftStyle']['revision'], 6)
        self.tools.design(self.direction())
        page = self.tools.calls['ppt_write_page'][0](slideId='P01',
            blueprintRevision=self.read(slideId='P01')['blueprintRevision'],
            svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720"><text x="80" y="160" font-size="32" fill="#17212E">主题</text></svg>',
            speakerNotesAppend='图片署名与说明', designExplanation='图文页')
        self.tools.write_page(page)
        self.assertEqual(self.tools.delivery_pages()[0]['notes'], '原始限定保留\n\n图片署名与说明')
        self.assertEqual(self.pages[0]['notes'], '原始限定保留')
        self.assertNotIn('图片署名', (self.tools.folder/'svg_output/001.svg').read_text(encoding='utf8'))
        self.metadata['templatePackages'] = [dict(id='local', mode='native-pptx', theme={}, adaptation={'pages':[{'sourceSlide':1}]})]
        tool = PptTools(self.ctx)
        data = tool.calls['ppt_fill_template_page'][0](slideId='P01', sourceSlide=1, texts=[],
            speakerNotesAppend='模板来源', explanation='原版')
        with patch.object(tool, 'require_blueprint'), patch('pptflow.agent.template_adaptation.validate_page'):
            tool.fill_template(data)
        self.assertEqual(tool.delivery_pages()[0]['notes'], '原始限定保留\n\n模板来源')

    def test_every_24_revision_membership_inherits_to_25(self):
        # Keep all later behavior gates in newly created tasks aligned with @24.
        for path in (APP/'src/pptflow/agent').glob('*.py'):
            if path.name == 'codex_context.py':
                continue
            tree=ast.parse(path.read_text(encoding='utf-8-sig'))
            for node in ast.walk(tree):
                if not isinstance(node,ast.Compare):continue
                for operator,comparator in zip(node.ops,node.comparators):
                    if not isinstance(operator,(ast.In,ast.NotIn)) or not isinstance(comparator,(ast.Tuple,ast.List,ast.Set)):continue
                    values=[part.value for part in comparator.elts if isinstance(part,ast.Constant)]
                    for previous,current in ((24,25),('presentation@24','presentation@25')):
                        if previous in values:
                            with self.subTest(file=path.name,line=node.lineno):self.assertIn(current,values)

    def test_no_template_design_write_and_stale_blueprint(self):
        self.assertEqual(self.read(method='templates')['templates'], [])
        self.assertEqual(self.tools.design(self.direction())['status'], 'design_saved')
        direction = self.read(method='savedDesign')
        self.assertEqual(direction['palette'], self.direction().palette)
        current = self.read(slideId='P01')
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" lang="zh-CN">'
               '<rect width="1280" height="720" fill="#F7F8FA"/>'
               '<text x="80" y="160" fill="#17212E" font-size="32">风险需核对</text>'
               '<text x="80" y="240" fill="#A32D28" font-size="28">△ 待确认</text></svg>')
        page = PageInput(slideId='P01', blueprintRevision='stale', svg=svg, designExplanation='浅底深字')
        with self.assertRaisesRegex(ValueError, 'BLUEPRINT_STALE'):
            self.tools.write_page(page)
        page.blueprintRevision = current['blueprintRevision']
        self.assertEqual(self.tools.write_page(page)['status'], 'page_ready')
        saved = read_json(self.tools.folder/'pages/P01/authored.json')
        self.assertEqual(saved['blueprintRevision'], current['blueprintRevision'])
        self.assertIn('dependencyHash', saved)
        self.assertIn('<text', (self.tools.folder/'svg_output/001.svg').read_text(encoding='utf-8'))
        self.assertEqual((self.tools.folder/'notes/001.md').read_text(encoding='utf-8'), self.pages[0]['notes'])
        invalid = self.direction()
        invalid.pages[0].blueprint.pageMode = 'template'
        invalid.pages[0].blueprint.layoutRef = 1
        with self.assertRaisesRegex(ValueError, '模板蓝图'):
            self.tools.design(invalid)

    def test_first_publication_stops_mutation_through_new_skill(self):
        self.ctx.request = self.ctx.request.model_copy(update={'firstDraftOnly': True})
        write_json(self.ctx.folder/'published.json', {'buildId': 'first'})
        with self.assertRaisesRegex(ValueError, 'FIRST_DRAFT_ONLY'):
            self.tools.call('ppt_invoke_skill', dict(skillRef='ppt-upstream-author@10',
                tool='ppt_write_page', arguments={}), 1)

    def test_no_model_submission_and_saved_draft_keep_23(self):
        bench = Workbench(self.root, dict(agentStateDir=str(self.root/'state'), python=sys.executable),
            None, ModelSession(dict(model='fixture', protocol='chat-completions',
                                   endpoint='https://fixture.invalid/v1/chat/completions', apiKeyEnv='')))
        outline = dict(revision=1, outline={'pages': self.pages})
        request = dict(goal='无模板单页', mode='create', driver='codex', workflowRef='presentation@23',
                       outlineRevision=1, firstDraftOnly=True)
        with patch.object(bench, '_launch', side_effect=lambda job, lease: lease.close()), \
             patch('pptflow.planning.draft.read_outline', return_value=outline), \
             patch('pptflow.template_library.snapshot', return_value=[]):
            parent = bench.submit('agent', sha256(self.root/'project.json'),
                                  json.dumps(request).encode(), '', '', '', 'color-parent')
            metadata, frozen = bench.store.request(self.root, parent['id'])
            self.assertNotIn('planning', [s['stageId'] for s in metadata['skillBundle']['workflow']['stages']])
            self.assertEqual(metadata['executionRoute']['id'], 'svg-native')
            self.assertFalse(metadata['automaticModelRepairs'])
            self.assertIn('firstDraftStyle', metadata)
            ctx = SimpleNamespace(**{**vars(self.ctx), 'folder': self.root/'ai-runs'/parent['id']/'codex',
                                     'metadata': metadata})
            self.assertEqual(metadata['contextContractVersion'], 4)
            tool = PptTools(ctx)
            model = tool.calls['ppt_context'][0]
            compact = tool.context(model())
            self.assertEqual(compact['svgTemplateContext']['templates'], [])
            self.assertNotIn('readLayout', compact['svgTemplateContext'])
            self.assertEqual(compact['authoringContract']['read'], 'ppt_context(method=workbench)')
            contract = tool.context(model(method='workbench'))
            self.assertEqual(contract, self.read()['authoringContract'])  # contract 3 in the frozen fixture
            self.assertIn('readLayout', self.read()['svgTemplateContext'])
            self.tools = tool
            with patch('pptflow.agent.studio_context.authoring_methods', side_effect=AssertionError('unused references')):
                style = self.read(method='visualStyle')['firstDraftStyle']
            self.assertEqual(dict(style, designGuidance=metadata['firstDraftStyle']['designGuidance']),
                             metadata['firstDraftStyle'])
            self.assertNotIn('designGuidance', style)
            tool.design(self.direction())
            page = tool.context(tool.calls['ppt_context'][0].model_validate({'slideId': 'P01'}))
            tool.write_page(PageInput(slideId='P01', blueprintRevision=page['blueprintRevision'],
                svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720"><text x="80" y="160" fill="#17212E">风险需核对</text></svg>',
                designExplanation='浅底深字'))
            parent = bench.store.update(self.root, parent['id'], status='failed', message='local candidate')
            child = bench.followup_task(parent['id'], dict(revision=parent['revision'],
                projectToken=sha256(self.root/'project.json'), instruction='定向核对当前页',
                mode='create', savedDraft=True, repairSlides=['P01']), 'color-child')
        child_meta, child_input = bench.store.request(self.root, child['id'])
        self.assertEqual(GoalRequest.model_validate_json(child_input).workflowRef, 'presentation@23')
        self.assertEqual(child_meta['skillBundle']['workflow']['revision'], 23)
        self.assertEqual(child_meta['firstDraftStyle'], metadata['firstDraftStyle'])
        self.assertEqual(child_meta['savedDraft']['repairSlides'], ['P01'])
        self.assertEqual(bench.store.request(self.root, parent['id']), (metadata, frozen))

    def test_publication_proof_and_actual_visual_status_inherit_22(self):
        import test_codex_page_contract as contract
        fixture = contract.CurrentPageContract()
        fixture.setUp()
        self.addCleanup(fixture.tearDown)
        _, _, _, receipt = fixture.office_receipts(21)
        fixture.tool.ctx.metadata['skillBundle']['workflow']['revision'] = 23
        self.assertTrue(publication_current(fixture.root, fixture.folder, fixture.tool.ctx.metadata)['current'])
        receipt.pop('deliveryProof')
        write_json(fixture.folder/'published.json', receipt)
        self.assertIsNone(publication_current(fixture.root, fixture.folder, fixture.tool.ctx.metadata)['current'])
        from pptflow.agent.codex_reviews import record_review, StageReview
        self.metadata['model'] = {'model': 'fixture'}
        review = record_review(self.ctx, StageReview(stageId='production', summary='未看图不能判视觉通过', reviewedSlides=['P01']))
        self.assertEqual(review['visualStatus'], 'not_checked')
        self.assertEqual(review['reviewStatus'], 'needs_attention')
