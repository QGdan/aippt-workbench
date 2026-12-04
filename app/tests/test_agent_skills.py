"""Optional workflow/skill routing preserves the host's real tool and resume behavior."""
from pathlib import Path
import json
import unittest
from unittest.mock import patch

from test_agent_goal import GoalFixture, choice
from pptflow.agent.goal import run_goal
from pptflow.agent.skills import SkillBundle, SkillInvocation, SkillRuntime, load_bundle
from pptflow.agent.inspection import registered_workflows, task_trace
from pptflow.runtime import read_json
from pptflow.workbench import start_project


def invoke(stage, skill, tool, **arguments):
    return choice('invoke_skill', stageId=stage, skillRef=skill, action=dict(tool=tool, **arguments))


class SkillExecution(GoalFixture):
    def test_trace_never_infers_tool_completion_from_run_completion(self):
        bench=self.bench()
        with patch.object(bench,'_launch') as launch:job=self.submit(bench)
        launch.call_args.args[1].close()
        with bench.store.connection() as db:
            for turn in ('turn-01','turn-02'):
                decision=choice('read_slide',slideId='cover')
                db.execute('INSERT INTO steps VALUES(?,?,?,?)',(job['id'],turn+':decision',json.dumps(decision),'{}'))
            db.execute('INSERT INTO steps VALUES(?,?,?,?)',(job['id'],'turn-01:observation',json.dumps(dict(documents=[])),'{}'))
        bench.store.update(self.root,job['id'],status='completed')
        actions=task_trace(bench.store,self.root,job['id'])['actions']
        self.assertEqual(actions[0]['status'],'completed')
        self.assertEqual(actions[1]['status'],'interrupted')
        self.assertIn('尚无执行结果',actions[1]['message'])

    def test_review_findings_are_bound_to_saved_call_and_project_version(self):
        bench=self.bench()
        with patch.object(bench,'_launch') as launch:job=self.submit(bench,driver='codex',workflowRef='presentation@16')
        launch.call_args.args[1].close()
        directory=self.root/'ai-runs'/job['id']/'codex/reviews';directory.mkdir(parents=True)
        for round in (1,2):
            review=dict(stageId='production',round=round,projectToken=job['expectedToken'] if round==2 else 'old',findings=[dict(problem='文字被遮挡',fix='调整正文框')])
            (directory/f'production-{round:03d}.json').write_text(json.dumps(review),encoding='utf8')
        with bench.store.connection() as db:
            db.execute('INSERT INTO steps VALUES(?,?,?,?)',(job['id'],'codex:tool-review',json.dumps(dict(status='review_saved',stageId='production',round=2)),'{}'))
        reviews=task_trace(bench.store,self.root,job['id'])['stageReviews']
        self.assertFalse(reviews[0]['currentProject']);self.assertFalse(reviews[0]['latestInStage'])
        self.assertTrue(reviews[1]['currentProject']);self.assertTrue(reviews[1]['latestInStage'])
        self.assertEqual(reviews[1]['stepId'],'codex:tool-review');self.assertIsNone(reviews[0]['stepId'])

    def test_failed_codex_input_is_visible_without_a_success_receipt(self):
        bench=self.bench()
        with patch.object(bench,'_launch') as launch:
            job=self.submit(bench,driver='codex',workflowRef='presentation@16')
        launch.call_args.args[1].close()
        folder=self.root/'ai-runs'/job['id']/'codex/tools/invalid';folder.mkdir(parents=True)
        (folder/'input.json').write_text(json.dumps(dict(name='ppt_patch',arguments=dict(operations=[]),stageId='refinement')),encoding='utf8')
        bench.store.update(self.root,job['id'],'tool.failed',progress=dict(toolStep='codex:tool-invalid',tool='ppt_patch',toolError='Invalid arguments',stageId='refinement'))
        bench.store.update(self.root,job['id'],status='failed')
        trace=task_trace(bench.store,self.root,job['id'])
        action=next(a for a in trace['actions'] if a['step']=='codex:tool-invalid')
        self.assertEqual(action['status'],'error')
        step=next(s for stage in trace['stageTrace'] for s in stage['steps'] if s['id']==action['step'])
        self.assertEqual(step['tool'],'ppt_patch');self.assertEqual(step['status'],'error')

    def test_opt_in_workflow_invokes_revision_and_real_compilation(self):
        bench, seen = self.bench(), []
        outputs = [invoke('refine', 'deck-revise@1', 'revise_slide', slideId='cover', instruction='精简标题'),
                   self.patch_value(), invoke('deliver', 'deck-deliver@1', 'build_preview'),
                   choice('finish', summary='通过 skill 完成改稿与交付。')]
        with self.send(outputs, seen) as send:
            self.submit(bench, workflowRef='presentation@1')
            result = self.wait(bench)
        self.assertEqual(result['status'], 'completed', result)
        self.assertEqual(send.call_count, 4)
        self.assertEqual(seen[0]['workflowRuntime']['workflow']['workflowId'], 'presentation')
        self.assertEqual(seen[2]['history'][0]['action']['skillRef'], 'deck-revise@1')
        self.assertEqual(read_json(self.root/'project.json')['deck']['slides'][0]['headline'], '更清楚的标题')
        self.assertTrue((self.root/'builds'/result['result']['buildId']/'deck.pptx').is_file())
        metadata, _ = bench.store.request(self.root, result['id'])
        self.assertEqual(metadata['decisionDriver'], 'json-skills-v1')
        self.assertEqual(len(metadata['skillBundle']['skills']), 3)
        self.assertEqual(metadata['decisionContextVersion'],3)
        self.assertTrue(all('inputSchema' not in tool for tool in seen[0]['workflowRuntime']['toolCatalog'].values()))
        payload=json.loads(send.call_args_list[0].args[1]['messages'][1]['content'])
        self.assertIn('ReviseSlide',payload['outputSchema']['$defs'])
        self.assertIn('Return ONLY one valid JSON object',send.call_args_list[0].args[1]['messages'][0]['content'])
        self.assertIn('inputSchema',json.dumps(SkillRuntime(metadata['skillBundle']).context()))
        self.assertTrue(any(e['type']=='agent.skill' for e in bench.store.events(self.root, result['id'])))
        trace = task_trace(bench.store, self.root, result['id'])
        self.assertEqual([a['skillTitle'] for a in trace['actions'][:2]], ['页面精修','编译与交付'])
        self.assertEqual([a['tool'] for a in trace['actions']], ['revise_slide','build_preview','finish'])
        self.assertTrue(all(a['status']=='completed' for a in trace['actions']))
        self.assertEqual(trace['buildId'], result['result']['buildId'])
        self.assertNotIn('https://fixture.test', json.dumps(trace))
        self.assertNotIn('apiKey', json.dumps(trace))

    def test_resume_uses_frozen_skill_text_without_publishing_twice(self):
        bench = self.bench()
        with self.send([invoke('refine', 'deck-revise@1', 'revise_slide', slideId='cover', instruction='精简标题'),
                        self.patch_value(), invoke('deliver', 'deck-deliver@1', 'build_preview')]):
            with patch('pptflow.agent.workbench.build_project', side_effect=RuntimeError('interrupted compile')):
                job = self.submit(bench, workflowRef='presentation@1')
                self.assertEqual(self.wait(bench)['status'], 'failed')
        revision = read_json(self.root/'project.json')['deck']['revision']
        frozen, _ = bench.store.request(self.root, job['id'])
        restarted, seen = self.bench(), []
        with self.send([choice('finish', summary='已恢复 skill 执行。')], seen) as send:
            with patch('pptflow.agent.skills.load_bundle', side_effect=AssertionError('must not load changed local skills')):
                with patch('pptflow.agent.tools.suggest_patch', side_effect=AssertionError('must not edit twice')):
                    restarted.resume_task(job['id'])
                    result = self.wait(restarted)
        self.assertEqual(result['status'], 'completed', result)
        self.assertEqual(send.call_count, 1)
        self.assertEqual(read_json(self.root/'project.json')['deck']['revision'], revision)
        self.assertEqual(seen[0]['workflowRuntime']['skills'], frozen['skillBundle']['skills'])
        with patch('pptflow.agent.inspection.load_bundle', side_effect=AssertionError('history must use frozen workflow')):
            trace = task_trace(restarted.store, self.root, job['id'])
        self.assertEqual(trace['workflow']['title'], frozen['skillBundle']['workflow']['title'])

    def test_skill_cannot_bypass_stage_tool_or_task_scope(self):
        runtime = SkillRuntime(load_bundle('presentation@1'))
        invalid = [invoke('missing', 'deck-deliver@1', 'build_preview'),
                   invoke('refine', 'deck-deliver@1', 'build_preview'),
                   invoke('refine', 'deck-revise@1', 'build_preview'),
                   invoke('draft', 'deck-compose@1', 'create_deck', instruction='替换全部页面')]
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ValueError):
                runtime.resolve(SkillInvocation.model_validate(value['action']), 'improve')
        action = runtime.resolve(SkillInvocation.model_validate(invoke('deliver', 'deck-deliver@1', 'build_preview')['action']), 'improve')
        self.assertEqual(action.tool, 'build_preview')
        for value in (dict(tool='shell', path='outside'), dict(tool='build_preview', path='outside')):
            with self.assertRaises(ValueError):
                SkillInvocation.model_validate(dict(tool='invoke_skill', stageId='deliver', skillRef='deck-deliver@1', action=value))

    def test_policy_error_becomes_observation_without_calling_tool(self):
        bench, seen = self.bench(), []
        with self.send([invoke('refine', 'deck-revise@1', 'build_preview'),
                        choice('ask_user', question='请明确需要完善的页面。')], seen):
            with patch('pptflow.agent.workbench.build_project', side_effect=AssertionError('must not compile via an unlisted tool')):
                self.submit(bench, workflowRef='presentation@1')
                result = self.wait(bench)
        self.assertEqual(result['status'], 'waiting_input', result)
        self.assertEqual(seen[1]['history'][0]['observation']['status'], 'tool_error')
        trace = task_trace(bench.store, self.root, result['id'])
        self.assertEqual([a['status'] for a in trace['actions']], ['error','waiting_input'])
        other = self.base/'other';start_project(other)
        with self.assertRaises(ValueError):task_trace(bench.store, other, result['id'])

    def test_workflow_catalog_exposes_skills_and_tools_without_method_text(self):
        from pptflow.agent.routes import DEFAULT_WORKFLOW
        from pptflow.agent.skills import load_bundle
        workflows = registered_workflows()
        self.assertEqual([w['ref'] for w in workflows], [DEFAULT_WORKFLOW])
        skills = [s for stage in workflows[0]['stages'] for s in stage['skills']]
        self.assertEqual({s['ref'] for s in skills}, {f'{s.skillId}@{s.revision}' for s in load_bundle(DEFAULT_WORKFLOW).skills})
        self.assertNotIn('instructions', json.dumps(workflows))
        self.assertNotIn('inputSchema', json.dumps(workflows))

    def test_saved_decision_is_not_reported_as_success_before_tool_runs(self):
        bench = self.bench()
        with patch.object(bench, '_launch') as launch:
            job = self.submit(bench, workflowRef='presentation@1')
        launch.call_args.args[1].close()
        bench.store.finish_step(self.root, job['id'], 'turn-01:decision', invoke('deliver','deck-deliver@1','build_preview'), [])
        self.assertEqual(task_trace(bench.store,self.root,job['id'])['actions'][0]['status'], 'running')
        bench.store.update(self.root,job['id'],status='interrupted')
        self.assertEqual(task_trace(bench.store,self.root,job['id'])['actions'][0]['status'], 'interrupted')

    def test_unregistered_workflow_and_broken_references_rejected(self):
        bench = self.bench()
        for ref in ('unknown@1', '../outside@1'):
            with self.assertRaises(ValueError):
                self.submit(bench, workflowRef=ref)
        self.assertIsNone(bench.job)
        bundle = load_bundle('presentation@1').model_dump(mode='json')
        bundle['workflow']['stages'][0]['skills'] = ['missing@1']
        with self.assertRaises(ValueError):
            SkillBundle.model_validate(bundle)

    def test_custom_driver_returns_decisions_without_model_specific_files(self):
        class FixtureDriver:
            def decide(self, context, output_schema, directory: Path):
                return choice('finish', summary='外部驱动适配器完成交付。') if context['history'] else choice('build_preview')

        bench = self.bench()
        def with_driver(*args, **kwargs):
            return run_goal(*args, driver=FixtureDriver(), **kwargs)
        with patch('pptflow.agent.goal.run_goal', side_effect=with_driver):
            with patch('pptflow.providers.text.send_model', side_effect=AssertionError('custom driver owns decisions')):
                job = self.submit(bench)
                result = self.wait(bench)
        self.assertEqual(result['status'], 'completed', result)
        self.assertTrue((self.root/'ai-runs'/job['id']/'turn-01/decision/decision.json').is_file())


class FrozenCodexMethods(unittest.TestCase):
    def test_prompt_method_body_comes_from_frozen_task_bundle(self):
        from pptflow.agent.codex_driver import frozen_methods
        bundle=load_bundle('presentation@15').model_dump(mode='json')
        skill=next(s for s in bundle['skills'] if s['skillId']=='ppt-art-director')
        skill['instructions']='冻结任务的专属正文'
        body,receipts=frozen_methods(dict(skillBundle=bundle))
        self.assertIn('冻结任务的专属正文',body)
        self.assertIn('ppt-art-director@4',body)
        self.assertEqual(receipts[0]['sha256'],__import__('hashlib').sha256(skill['instructions'].encode()).hexdigest())


class FirstDraftReceipt(unittest.TestCase):
    def test_first_success_is_retained_across_later_exports(self):
        import tempfile
        from types import SimpleNamespace
        from pptflow.agent.office import record_first_draft
        from pptflow.runtime import write_json,read_json
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);folder=root/'ai-runs'/'job'/'codex';folder.mkdir(parents=True)
            ctx=SimpleNamespace(root=root,folder=folder,job={'id':'job'},name='codex:publish-1',request=SimpleNamespace(mode='create'),metadata={'skillBundle':{'workflow':{'revision':15},'skills':[]},'templatePackages':[]})
            for name in ('first','second'):
                build=root/'builds'/name;report=build/'render'/'office.json';report.parent.mkdir(parents=True)
                (build/'deck.pptx').write_bytes(name.encode());write_json(report,{'artifacts':[]})
                record_first_draft(ctx,build,{'officeReport':'render/office.json'})
            result=read_json(folder.parent/'first-draft.json')
            self.assertEqual(result['buildId'],'first')
            self.assertEqual(result['runId'],'job')
