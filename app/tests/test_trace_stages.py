import json,sqlite3,unittest
from contextlib import contextmanager
from pptflow.agent.trace_stages import stage_trace
from pptflow.agent.trace_flow import execution_flow


class Store:
    def __init__(self):
        self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row
        self.db.executescript('CREATE TABLE events(run_id,type,payload,created,seq);CREATE TABLE steps(run_id,name,result,files);')
    @contextmanager
    def connection(self):yield self.db
    def event(self,type,value,second):self.db.execute('INSERT INTO events VALUES(?,?,?,?,?)',('run',type,json.dumps(value),f'2026-12-02T10:00:{second:02d}+00:00',second))
    def receipt(self,name,value):self.db.execute('INSERT INTO steps VALUES(?,?,?,?)',('run',name,json.dumps(value),'{}'))


class StageTrace(unittest.TestCase):
    def test_configured_skill_is_not_falsely_reported_as_invoked(self):
        store=Store();store.event('stage.refinement',dict(progress=dict(stageId='refinement')),1)
        store.event('step.started',dict(activeStep='turn-01:native-template-review-1-P04',stage='检查真实页图'),2)
        store.receipt('turn-01:native-template-review-1-P04',dict(status='page_reviewed'))
        store.event('step.completed',dict(completedStep='turn-01:native-template-review-1-P04'),5)
        metadata=dict(skillBundle=dict(workflow=dict(stages=[dict(stageId='refinement',skills=['editor@1'])]),skills=[dict(skillId='editor',revision=1,title='精修方法',instructions='Frozen version')]))
        stages=stage_trace(store,None,dict(id='run',action='agent',status='completed'),metadata)
        stage=next(s for s in stages if s['id']=='refinement')
        self.assertEqual(stage['status'],'completed');self.assertEqual(stage['steps'][0]['seconds'],3)
        self.assertEqual(stage['invocations'],[]);self.assertEqual(stage['configuredSkills'][0]['instructions'],'Frozen version')
        self.assertEqual(next(s for s in stages if s['id']=='design')['status'],'not_run')

    def test_upload_receipts_stay_in_planning_and_interrupted_step_is_preserved(self):
        store=Store();store.event('step.started',dict(activeStep='publish',stage='保存上传资料'),1)
        stages=stage_trace(store,None,dict(id='run',action='upload',status='interrupted'),{})
        planning=next(s for s in stages if s['id']=='planning')
        self.assertEqual(planning['steps'][0]['status'],'interrupted')
        self.assertFalse(next(s for s in stages if s['id']=='production')['steps'])

    def test_codex_tool_and_nested_export_use_their_actual_stage(self):
        store=Store()
        for i,(name,title) in enumerate([('codex:tool-1-abc','ppt_save_design'),('codex:publish-build:office','PowerPoint 导出'),('codex:tool-2-xyz:publish-build:export-preview','准备网页预览')],1):
            store.event('step.started',dict(activeStep=name,stage=title),i)
            store.receipt(name,dict(status='exported'))
        stages=stage_trace(store,None,dict(id='run',action='agent',status='completed'),{},
            [dict(step='codex:tool-1-abc',tool='ppt_save_design',stageId='design')])
        self.assertEqual(stages[1]['steps'][0]['id'],'codex:tool-1-abc')
        self.assertEqual(stages[4]['steps'][0]['id'],'codex:publish-build:office')
        self.assertEqual(stages[4]['steps'][1]['id'],'codex:tool-2-xyz:publish-build:export-preview')
        self.assertFalse(stages[2]['steps'])

    def test_failed_tool_validation_is_visible_without_success_receipt(self):
        store=Store();store.event('tool.failed',dict(progress=dict(stageId='refinement',tool='ppt_patch',toolStep='codex:tool-2',toolError='Unknown object')),1)
        stages=stage_trace(store,None,dict(id='run',action='agent',status='running'),{})
        step=stages[3]['steps'][0];self.assertEqual(step['status'],'error');self.assertEqual(step['outcome'],'Unknown object')
        completed=stage_trace(store,None,dict(id='run',action='agent',status='completed',result=dict(driver='codex',quality=dict(status='passed'))),{})
        self.assertEqual(completed[3]['status'],'completed_with_history');self.assertEqual(completed[3]['steps'][0]['status'],'error')

    def test_model_requests_are_bound_by_operation_never_by_nearby_time(self):
        stages=[dict(id='production',steps=[dict(id='codex:tool-image',stageId='production',title='ppt_generate_image')])]
        attempts=[dict(id='a',model='image-model',role='image',status='returned',operation='run:codex:tool-image'),
            dict(id='b',model='main-model',role='codex',status='returned',startedAt=100),
            dict(id='c',model='main-model',role='legacy',status='unknown')]
        trace=dict(runId='run',driver='codex',stageTrace=stages,usage=dict(attempts=attempts))
        flow=execution_flow(trace,dict(imageModel=dict(endpoint='https://user:secret@example.com/v1/images?key=secret',protocol='openai-images')))
        self.assertEqual([r['id'] for r in flow['unassignedRequests']],['b','c'])
        self.assertEqual(stages[0]['providerRequests'][0]['host'],'example.com')
        self.assertNotIn('secret',json.dumps(flow))
        self.assertEqual(stages[0]['steps'][0]['tool'],'ppt_generate_image')

    def test_provider_attempt_persists_exact_step_binding(self):
        from types import SimpleNamespace
        from pptflow.agent.usage import current_run,provider_attempt
        from pptflow.agent.mutation import operation
        store=Store();store.db.execute('CREATE TABLE provider_attempts(id,run_id,model,role,status,record)')
        scope=current_run.set(SimpleNamespace(check=lambda:None,store=store,run_id='run',limit=10))
        binding=operation.set('run:codex:tool-image')
        try:
            with provider_attempt('image-model','image') as record:record['usage']={'total_tokens':12}
            result=json.loads(store.db.execute('SELECT record FROM provider_attempts').fetchone()[0])
            self.assertEqual(result['operation'],'run:codex:tool-image');self.assertEqual(result['outcome'],'returned')
        finally:operation.reset(binding);current_run.reset(scope)
