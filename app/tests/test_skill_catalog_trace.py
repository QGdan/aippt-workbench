"""Deterministic capability catalog and on demand Skill help tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock
import json

from pptflow.agent.chapter_session import ScopedTools, scoped_context
from pptflow.agent.codex_tools import PptTools
from pptflow.agent.goal import GoalRequest
from pptflow.agent.routes import DEFAULT_WORKFLOW
from pptflow.agent.stage_methods import production_bundle
from pptflow.agent.tools import ToolContext


class SkillCatalogTrace(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        bundle = production_bundle(DEFAULT_WORKFLOW)
        self.skill = next(s for s in bundle['skills'] if s['skillId'] == 'ppt-svg-author')
        self.meta = dict(
            skillBundle=bundle,
            executionRoute=dict(id='svg-native'),
            outlineSnapshot=dict(outline=dict(pages=[dict(slideId='intro', title='intro', sourceIds=['report'])])),
            layoutSelections={'intro': dict(sourceSlide=None)},
            contextContractVersion=4,
        )
        bench = Mock()
        bench._step.side_effect = lambda job, name, title, fn, files=(), mutates=False: fn()
        self.ctx = ToolContext(
            bench, dict(id='local'), 'codex', root,
            GoalRequest(goal='确定性目录检查', mode='create', firstDraftOnly=True), {}, {}, self.meta,
            None, lambda _: None,
        )
        self.order = dict(
            id='30-chapter-001', role='chapter', pages=['intro'], style={}, mission='制作一页',
            sources=['report'], assets=[], skills=['ppt-svg-author'],
        )

    def scoped(self):
        return ScopedTools(PptTools(scoped_context(self.ctx, self.order)), self.order)

    def test_catalog_has_short_skill_capabilities_and_help_is_on_demand(self):
        scoped = self.scoped()
        catalog = scoped.catalog()
        help_tool = next(item for item in catalog if item['name'] == 'ppt_skill_help')
        self.assertIn('skillRef', help_tool['inputSchema']['properties'])
        self.assertNotIn(self.skill['instructions'], json.dumps(catalog, ensure_ascii=False))

        capability = scoped.directory.catalog
        skill_row = next(row for row in capability['skills'] if row['ref'] == f"{self.skill['skillId']}@{self.skill['revision']}")
        self.assertEqual(skill_row['mcpTools'], ['ppt_write_page'])
        tool_row = next(row for row in capability['tools'] if row['name'] == 'ppt_write_page')
        self.assertIn(f"{self.skill['skillId']}@{self.skill['revision']}", tool_row['providerSkillRefs'])
        self.assertEqual(skill_row['boundary'],self.skill['boundary'])
        self.assertNotIn(self.skill['instructions'],scoped.directory.prompt())

        response = scoped.call('ppt_skill_help', dict(skillRef=f"{self.skill['skillId']}@{self.skill['revision']}",includeBody=False), 'help-short')
        payload = json.loads(response['content'][0]['text'])
        self.assertNotIn('instructions', payload)
        self.assertEqual(payload['mcpTools'], ['ppt_write_page'])

        detailed = scoped.call('ppt_skill_help', dict(skillRef=f"{self.skill['skillId']}@{self.skill['revision']}", includeBody=True), 'help-full')
        detailed_payload = json.loads(detailed['content'][0]['text'])
        self.assertEqual(detailed_payload['instructions'], self.skill['instructions'])
        statuses = [event['status'] for event in scoped.directory.events if event['event'] == 'skill_help']
        self.assertEqual(statuses, ['requested', 'loaded'])

    def test_unassigned_and_undeclared_tools_are_rejected_for_help_and_invoke(self):
        scoped = self.scoped()
        with self.assertRaises(ValueError):
            scoped.check('ppt_skill_help', {'skillRef': 'ppt-resources@6'})
        with self.assertRaises(ValueError):
            scoped.check('ppt_invoke_skill', {
                'skillRef': 'ppt-resources@6', 'tool': 'ppt_prepare_resource', 'arguments': {},
            })
        with self.assertRaises(ValueError):
            scoped.check('ppt_invoke_skill', {
                'skillRef': f"{self.skill['skillId']}@{self.skill['revision']}", 'tool': 'ppt_prepare_resource', 'arguments': {},
            })
        rejected = [event for event in scoped.directory.events if event['status'] == 'rejected']
        self.assertEqual([event['reason'] for event in rejected], ['unassigned_skill', 'unassigned_skill', 'tool_not_declared'])


    def test_shared_writer_requires_own_method_for_each_page_and_no_cross_session_load(self):
        from pptflow.agent.worker_directory import route_methods
        self.meta['outlineSnapshot']['outline']['pages'].append(dict(slideId='flow',title='交接关系'))
        self.meta['layoutSelections']['flow']=dict(sourceSlide=None)
        self.meta['artDirection']=dict(pages={'intro':dict(kind='editorial'),'flow':dict(kind='mechanism')},sequence=[])
        skills,by_page=route_methods(self.meta,self.meta['outlineSnapshot']['outline']['pages'],[],[])
        self.assertEqual(skills,['ppt-brief-layout','ppt-svg-author','ppt-flow-diagram'])
        self.order.update(skills=skills,pages=['intro','flow'],writerPages=by_page)
        worker=self.scoped();args=dict(skillRef='ppt-flow-diagram@2',tool='ppt_write_page',arguments=dict(slideId='flow'))
        with self.assertRaisesRegex(ValueError,'先直接调用'):worker.call('ppt_invoke_skill',args,1)
        worker.call('ppt_skill_help',dict(skillRef=args['skillRef']),2)
        worker.check('ppt_invoke_skill',args)
        with self.assertRaisesRegex(ValueError,'该页不属于'):worker.check('ppt_invoke_skill',dict(args,arguments=dict(slideId='intro')))
        with self.assertRaisesRegex(ValueError,'先直接调用'):self.scoped().check('ppt_invoke_skill',args)
        locked=dict(self.meta,layoutSelections={'flow':dict(sourceSlide=6)})
        self.assertEqual(route_methods(locked,[dict(slideId='flow')],[],[])[0],['ppt-brief-layout','ppt-native-fill'])

    def test_catalog_is_not_a_load_or_call_and_failures_are_separate(self):
        from pptflow.agent.trace_flow import method_trace
        from pptflow.agent.chapter_session import refs
        from pptflow.runtime import write_json
        worker=self.scoped();folder=self.ctx.folder/'ai-runs/local/codex/orders/30-chapter-001'
        self.meta['orchestration']=dict(revision=5)
        write_json(folder/'state.json',dict(id='30-chapter-001',status='running'))
        write_json(folder/'assignment.json',dict(loadMode='on-demand',methods=refs([self.skill]),capabilityCatalog=worker.directory.catalog))
        worker.directory.path=folder/'capabilities.json'
        def row():return next(r for r in method_trace(self.ctx.folder,'local',self.meta) if r['ref']=='ppt-svg-author@1')
        self.assertEqual(row()['state'],'available');self.assertFalse(row()['catalogReturned'])
        worker.catalog();self.assertTrue(row()['catalogReturned']);self.assertFalse(row()['driverLoaded'])
        args=dict(skillRef='ppt-svg-author@1',tool='ppt_write_page',arguments=dict(slideId='intro'))
        with self.assertRaises(ValueError):worker.call('ppt_invoke_skill',args,1)
        self.assertEqual(row()['capabilityRejected'],1)
        worker.call('ppt_skill_help',dict(skillRef=args['skillRef']),2)
        self.assertEqual(row()['state'],'loaded');self.assertEqual(row()['invocationCount'],0)
        with self.assertRaises(ValueError):worker.call('ppt_invoke_skill',args,3)
        self.assertEqual(row()['capabilityFailed'],1);self.assertEqual(row()['capabilityRejected'],1)
        self.assertNotIn('instructions',worker.directory.path.read_text(encoding='utf8'))

    def test_provider_schema_restore_never_counts_as_discovery_or_loads_unused_methods(self):
        from pptflow.agent.codex_driver import restore_tool_schemas
        self.order['skills']=['ppt-brief-layout','ppt-svg-author']
        worker=self.scoped()
        def forwarded():
            fn=dict(name='mcp__ppt__ppt_invoke_skill',parameters={})
            restore_tool_schemas(dict(tools=[dict(type='function',function=fn)]),worker.model_catalog())
            return fn['parameters'].get('oneOf',[])
        self.assertEqual(forwarded(),[]);self.assertEqual(worker.directory.events,[])
        worker.catalog()
        worker.call('ppt_skill_help',dict(skillRef='ppt-brief-layout@1',includeBody=False),1)
        self.assertEqual(forwarded(),[])
        worker.call('ppt_skill_help',dict(skillRef='ppt-brief-layout@1'),2)
        self.assertEqual([c['properties']['tool']['const'] for c in forwarded()],['ppt_save_design'])
        worker.call('ppt_skill_help',dict(skillRef='ppt-svg-author@1'),3)
        self.assertEqual({c['properties']['tool']['const'] for c in forwarded()},{'ppt_save_design','ppt_write_page'})
        self.assertEqual(sum(e['event']=='tool_catalog' for e in worker.directory.events),1)
