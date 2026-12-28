import json,sqlite3,unittest
from contextlib import contextmanager
from pptflow.agent.trace_stages import stage_trace
from pptflow.agent.trace_flow import execution_flow
from pptflow.agent.progress import execution_state


class Store:
    def __init__(self):
        self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row
        self.db.executescript('CREATE TABLE events(run_id,type,payload,created,seq);CREATE TABLE steps(run_id,name,result,files);')
    @contextmanager
    def connection(self):yield self.db
    def event(self,type,value,second):self.db.execute('INSERT INTO events VALUES(?,?,?,?,?)',('run',type,json.dumps(value),f'2026-12-02T10:00:{second:02d}+00:00',second))
    def receipt(self,name,value):self.db.execute('INSERT INTO steps VALUES(?,?,?,?)',('run',name,json.dumps(value),'{}'))


class StageTrace(unittest.TestCase):
    def test_saved_design_resolves_a_rejected_attempt_without_hiding_the_call(self):
        store=Store()
        parent='codex:tool-1-abcd'
        child=parent+'-skill-dcba'
        saved='codex:tool-2-dcba-skill-abcd'
        for name,tool in ((child,'ppt_save_design'),(parent,'ppt_invoke_skill')):
            store.event('tool.failed',dict(progress=dict(toolStep=name,tool=tool,stageId='design',toolError='wrong text')),1)
        store.event('step.started',dict(activeStep=saved,stage='设计',progress=dict(stageId='design')),2)
        store.event('step.completed',dict(completedStep=saved),3)
        store.receipt(saved,dict(status='design_saved'))
        actions=[dict(step=saved,tool='ppt_save_design',stageId='design')]
        stages=stage_trace(store,None,dict(id='run',action='agent',status='completed'),{},actions)
        design=next(row for row in stages if row['id']=='design')
        self.assertEqual(design['status'],'completed_with_history')
        self.assertEqual(design['historicalIssues'],1)
        self.assertEqual([s['resolvedBy'] for s in design['steps'] if s['status']=='error'],[saved,saved])
        flow=execution_flow(dict(runId='run',stageTrace=stages),{})
        self.assertEqual([(f['stepId'],f['historical']) for f in flow['observability']['findings']],[(child,True)])

    def test_corrected_review_stays_attention_and_requires_same_build_and_pages(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        ident='a'*32
        pub,failed,saved=[f'codex:tool-{i}-0123456789ab-skill-0123456789ab' for i in (1,2,3)]
        with TemporaryDirectory() as temp:
            for build,page,corrected in [('other','P01',False),('v1','P02',False),('v1','P01',True)]:
                store=Store()
                for name,p in ((failed,'P01'),(saved,page)):
                    path=Path(temp)/'ai-runs'/ident/'codex'/'tools'/name.split('tool-')[1]/'input.json'
                    path.parent.mkdir(parents=True,exist_ok=True)
                    path.write_text(json.dumps(dict(name='ppt_record_review',arguments=dict(
                        stageId='delivery',round=1,reviewedSlides=[p]))),encoding='utf-8')
                for key,n in ((pub,1),(saved,4)):
                    store.event('step.started',dict(activeStep=key,progress=dict(stageId='delivery')),n)
                    store.event('step.completed',dict(completedStep=key),n+1)
                store.event('tool.failed',dict(progress=dict(toolStep=failed,stageId='delivery',
                             tool='ppt_record_review',toolError='missing finding')),3)
                store.receipt(pub,dict(buildId='v1',status='exported'))
                store.receipt(saved,dict(buildId=build,status='review_saved',reviewStatus='needs_repair'))
                store.db.execute("UPDATE events SET run_id=?",(ident,))
                store.db.execute("UPDATE steps SET run_id=?",(ident,))
                actions=[dict(step=pub,tool='ppt_publish',stageId='delivery'),
                         dict(step=saved,tool='ppt_record_review',stageId='delivery')]
                stages=stage_trace(store,Path(temp),dict(id=ident,action='agent',status='completed'),{},actions)
                delivery=next(s for s in stages if s['id']=='delivery')
                self.assertEqual(delivery['status'],'attention' if corrected else 'error')
                rejected=next(s for s in delivery['steps'] if s['id']==failed)
                self.assertEqual(rejected.get('resolvedBy'),saved if corrected else None)

    def test_skill_call_and_pending_artifact_are_separate(self):
        for artifact in ('needs_attention','pending','failed','unverified','ready'):
            store=Store();name='codex:tool-1';store.event('step.started',dict(activeStep=name,stage='Skill'),1);store.event('step.completed',dict(completedStep=name),2)
            store.receipt(name,dict(status='skill_invoked',callStatus='completed',artifactStatus=artifact,tool='ppt_invoke_skill',childStep='codex:tool-1-skill-2',result={'status':artifact}))
            actions=[dict(step=name,tool='ppt_invoke_skill',stageId='production',status='attention' if artifact in ('needs_attention','pending','failed') else 'completed',callStatus='completed',artifactStatus=artifact)]
            stages=stage_trace(store,None,dict(id='run',action='agent',status='completed'),{},actions)
            stage=next(s for s in stages if s['id']=='production');step=next(s for s in stage['steps'] if s['id']==name)
            self.assertEqual(step['callStatus'],'completed');self.assertEqual(step['artifactStatus'],artifact)
            self.assertEqual(step['status'],'attention' if artifact in ('needs_attention','pending','failed') else 'completed')

    def test_progress_needs_matching_receipt_for_completion(self):
        store=Store()
        store.get=lambda root,run: dict(status='completed',action='agent',stage='done',progress=None)
        store.request=lambda root,run: ({},'{"mode":"improve"}')
        store.event('agent.skill',dict(progress=dict(stageId='design',status='running',tool='ppt_write_page',operationId='turn-01')),1)
        store.event('agent.skill',dict(progress=dict(stageId='production',status='running',tool='ppt_write_page',operationId='turn-02')),2)
        store.receipt('turn-01:decision',dict(action=dict(tool='invoke_skill',stageId='design',action=dict(tool='ppt_write_page'))))
        store.receipt('turn-01:observation',dict(status='generated'))
        result=execution_state(store,'.','run')
        stages={s['stageId']:s['status'] for s in result['stages']}
        self.assertEqual(stages['design'],'completed')
        self.assertEqual(stages['production'],'unknown')

    def test_missing_finish_and_preview_service_use_evidence(self):
        trace=dict(runId='run',status='completed',createdAt='2026-12-02T10:00:00+00:00',finishedAt='2026-12-02T10:01:00+00:00',stageTrace=[dict(id='design',steps=[dict(id='preview-label-123',stageId='design',title='标注',status='running',startedAt='2026-12-02T10:00:01+00:00'),dict(id='unknown-preview-123',stageId='design',title='未知',status='running')])])
        flow=execution_flow(trace,{})
        self.assertEqual(trace['stageTrace'][0]['steps'][0]['service'],'模板视觉标注 / 主模型')
        self.assertNotIn('service',trace['stageTrace'][0]['steps'][1])
        self.assertIsNone(flow['observability']['timeline'][0]['seconds'])

    def test_local_failure_is_retained_after_same_step_is_completed(self):
        store=Store();store.event('stage.local',dict(progress=dict(stageId='delivery')),1)
        store.event('step.started',dict(activeStep='local-office',stage='Office导图'),2)
        store.event('run.failed',dict(status='failed',error=dict(hint='自身会话尚未退出')),3)
        store.event('step.started',dict(activeStep='local-office',stage='Office导图'),6)
        store.event('step.completed',dict(completedStep='local-office'),8)
        store.receipt('local-office',dict(status='rendered'))
        stages=stage_trace(store,None,dict(id='run',action='render',status='completed'),{})
        step=stages[4]['steps'][0]
        self.assertEqual(step['seconds'],2)
        self.assertEqual(len(step['failures']),1)
        self.assertEqual(stages[4]['status'],'completed_with_history')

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
        self.assertEqual(completed[3]['status'],'error');self.assertEqual(completed[3]['steps'][0]['status'],'error')

    def test_direct_invocation_is_shown_even_without_internal_steps(self):
        store=Store();store.receipt('turn-01:observation',dict(status='read'))
        actions=[dict(step='turn-01',tool='read_slide',toolTitle='读取页面',stageId='refinement',status='completed')]
        stages=stage_trace(store,None,dict(id='run',action='agent',status='completed'),{},actions)
        call=stages[3]['steps'][0]
        self.assertEqual(call['tool'],'read_slide');self.assertEqual(call['kind'],'tool_call')
        self.assertIsNone(call['seconds'])

    def test_inflight_step_does_not_display_an_older_result_as_current_completion(self):
        store=Store();store.event('stage.local',dict(progress=dict(stageId='delivery')),1)
        store.event('step.started',dict(activeStep='office',stage='导图'),2)
        store.receipt('office',dict(status='rendered'));store.event('step.completed',dict(completedStep='office'),3)
        store.event('step.started',dict(activeStep='office',stage='导图'),6)
        stages=stage_trace(store,None,dict(id='run',action='render',status='running'),{})
        current=stages[4]['steps'][0]
        self.assertEqual(current['status'],'running');self.assertNotIn('finishedAt',current)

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
