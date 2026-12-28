"""Read-only method provenance and operation evidence for the control center."""
import json,sqlite3,tempfile,unittest
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from pptflow.agent.trace_flow import method_trace,receipt_office_report,execution_graph
from pptflow.agent.inspection import step_detail,collect_build_receipts,codex_tool_order


class Receipts:
    def __init__(self,root):
        self.root=root;self.db=sqlite3.connect(':memory:');self.db.row_factory=sqlite3.Row
        self.db.execute('CREATE TABLE steps(run_id,name,result,files)')
        self.db.execute('CREATE TABLE events(run_id,type,payload,created,seq)')
    def get(self,root,run_id):
        if root!=self.root or run_id!='run':raise ValueError('Other project/run')
        return {'status':'failed'}
    @contextmanager
    def connection(self):yield self.db
    def step(self,root,run_id,name):
        row=self.db.execute('SELECT result FROM steps WHERE run_id=? AND name=?',(run_id,name)).fetchone()
        return json.loads(row[0]) if row else None


class TraceDetails(unittest.TestCase):
    def test_style_evidence_keeps_frozen_inputs_separate_from_saved_design(self):
        from copy import deepcopy
        from pptflow.agent.trace_flow import first_draft_style_evidence
        with tempfile.TemporaryDirectory() as directory:
            metadata=dict(productVersion='1.20.0',decisionDriver='codex-cli-v1',
                skillBundle=dict(workflow=dict(workflowId='presentation',revision=22)),
                templatePackages=[dict(id='local-pack',title='原版',revision=3)],
                firstDraftStyle=dict(revision=2,composition=dict(id='auto',title='自动')))
            trace=dict(runId='run',designSource='ai-runs/run/codex/authoring/design.json',
                design=dict(visualStyle='swiss-minimal',templatePack='local-pack',rationale='采用对齐网格比较相同口径的证据。'))
            before=deepcopy(metadata)
            value=first_draft_style_evidence(directory,trace,metadata,{'driver':'codex','compositionStyle':'editorial'},{})
            self.assertEqual(value['productVersion'],'1.20.0')
            self.assertEqual(value['workflowRef'],'presentation@22')
            self.assertEqual(value['templates'][0]['revision'],3)
            self.assertEqual(value['preference']['id'],'auto')
            self.assertEqual(value['savedDesign']['visualStyle'],'swiss-minimal')
            self.assertEqual(value['savedDesign']['template']['revision'],3)
            self.assertEqual(value['savedDesign']['rationale'],trace['design']['rationale'])
            self.assertEqual(value['savedDesign']['source'],trace['designSource'])
            self.assertIsNone(value['driver']['actual'])
            self.assertEqual(value['production'],[])
            self.assertEqual(metadata,before)
            # Missing historical values stay unknown; current product/default style are not backfilled.
            old=first_draft_style_evidence(directory,dict(runId='old'),{}, {},{})
            self.assertIsNone(old['productVersion']);self.assertIsNone(old['workflowRef'])
            self.assertIsNone(old['preference']);self.assertIsNone(old['driver']['actual'])
            self.assertNotIn('rationale',old['savedDesign'])
            requested=first_draft_style_evidence(directory,dict(runId='old'),{}, {'compositionStyle':'swiss'},{})
            self.assertEqual(requested['preference'],dict(id='swiss',source='saved request'))

    def test_style_evidence_requires_driver_execution_and_successful_page_receipts(self):
        from pptflow.agent.trace_flow import first_draft_style_evidence
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);folder=root/'ai-runs/run/codex';folder.mkdir(parents=True)
            (folder/'driver-input.json').write_text('{"driver":"codex-cli"}',encoding='utf8')
            trace=dict(runId='run',design=dict(rationale=' ',pages=[dict(slideId='P02',blueprint={'pageMode':'template'})]),actions=[
                dict(step='codex:tool-1',tool='ppt_write_page',slideId='P01'),
                dict(step='codex:tool-2',tool='ppt_fill_template_page',slideId='P02')])
            value=first_draft_style_evidence(root,trace,dict(decisionDriver='codex-cli-v1'),dict(driver='codex'),{})
            self.assertIsNone(value['driver']['actual']);self.assertEqual(value['production'],[])
            self.assertNotIn('rationale',value['savedDesign'])
            (folder/'events.jsonl').write_text('invalid old line\nnull\n{"type":"thread.started"}\n',encoding='utf8')
            value=first_draft_style_evidence(root,trace,{},dict(driver='codex'),{
                'codex:tool-1':dict(status='page_ready'),'codex:tool-2':dict(status='tool_error')})
            self.assertEqual(value['driver']['actual'],'codex')
            self.assertIn('codex/events.jsonl:thread.started',value['driver']['evidence'])
            self.assertEqual(value['production'],[dict(slideId='P01',tool='ppt_write_page',stepId='codex:tool-1',mode='svg-native')])

    def test_task_trace_and_graph_expose_the_same_run_style_evidence(self):
        from pptflow import __version__
        from pptflow.agent.inspection import task_trace
        from pptflow.agent.store import TaskStore
        from pptflow.workbench import start_project
        from pptflow.runtime import sha256 as file_hash,write_json
        from pptflow.agent.stage_methods import production_bundle
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)/'project';start_project(root);store=TaskStore(Path(directory)/'state')
            metadata=dict(productVersion='1.20.0',decisionDriver='codex-cli-v1',skillBundle=production_bundle('presentation@22'),
                firstDraftStyle=dict(revision=2,composition=dict(id='auto',title='自动')),templatePackages=[])
            request=json.dumps(dict(goal='合成单页风格证据',driver='codex',mode='create')).encode()
            run,lease=store.create(root,'style','style','agent',file_hash(root/'project.json'),request,metadata,'合成验证');lease.close()
            store.update(root,run['id'],status='failed',result=dict(status='failed'))
            folder=root/'ai-runs'/run['id']/'codex'
            write_json(folder/'authoring/design.json',dict(visualStyle='editorial',rationale='真实保存的合成说明。',pages=[],palette={},typography={},templatePack=''))
            trace=task_trace(store,root,run['id'])
            self.assertEqual(trace['styleEvidence']['productVersion'],__version__)
            self.assertEqual(store.get(root,run['id'])['requestSha256'],file_hash(root/'agent-runs'/run['id']/'request.json'))
            self.assertEqual(trace['styleEvidence']['savedDesign']['rationale'],'真实保存的合成说明。')
            self.assertIsNone(trace['styleEvidence']['driver']['actual'])
            graph=execution_graph(store,root,run['id'])
            self.assertEqual(next(n for n in graph['nodes'] if n['type']=='task')['styleEvidence'],trace['styleEvidence'])
            self.assertEqual(store.request(root,run['id'])[0]['firstDraftStyle'],metadata['firstDraftStyle'])
            # An authentic historical request can lack the field; reading must not backfill it.
            legacy,_=store.request(root,run['id']);legacy.pop('productVersion')
            request_path=root/'agent-runs'/run['id']/'request.json'
            write_json(request_path,legacy)
            store.update(root,run['id'],requestSha256=file_hash(request_path))
            before=request_path.read_bytes()
            self.assertIsNone(task_trace(store,root,run['id'])['styleEvidence']['productVersion'])
            self.assertNotIn('productVersion',store.request(root,run['id'])[0])
            self.assertEqual(request_path.read_bytes(),before)

    def test_incomplete_frozen_bundle_remains_readable_without_inventing_skill(self):
        from pptflow.agent.inspection import saved_workflow_summary
        from pptflow.agent.stage_methods import production_bundle
        from pptflow.runtime import read_json
        from pathlib import Path
        bundle=production_bundle('presentation@18')
        bundle['workflow']=read_json(Path(__file__).resolve().parents[1]/'agent-skills/workflows/presentation-v19.json')
        summary,warning=saved_workflow_summary(bundle)
        missing=[s for stage in summary['stages'] for s in stage['skills'] if s.get('missing')]
        self.assertEqual([s['ref'] for s in missing],['ppt-content-plan@1'])
        self.assertTrue(warning)

    def test_failed_office_receipt_is_distinct_from_structure_pass(self):
        from pptflow.agent.inspection import failed_office_attempts
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);render=root/'builds'/'build1'/'render'/'render1';render.mkdir(parents=True)
            (render/'office-result.json').write_text(json.dumps({'status':'failed','error':'open failed'}),encoding='utf8')
            actions=[dict(tool='ppt_publish',status='error',step='publish',message='Office rendering failed; see '+str(render/'command.log'))]
            result=failed_office_attempts(root,actions)
            self.assertEqual([(x['buildId'],x['status'],x['error']) for x in result],[('build1','failed','open failed')])

    def test_stale_or_unknown_publication_propagates_to_build_node(self):
        from unittest.mock import patch
        from pptflow.agent.inspection import reconcile_publication_receipts
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);store=Receipts(root)
            for current in (False,None):
                receipts=[dict(buildId='build1',stepId=None,current=True)]
                reconcile_publication_receipts(receipts,dict(buildId='build1',current=current))
                trace=dict(revision=1,status='completed',stageTrace=[],methodTrace=[],receiptBuilds=receipts)
                with patch('pptflow.agent.inspection.task_trace',return_value=trace):graph=execution_graph(store,root,'run')
                self.assertIs(next(n for n in graph['nodes'] if n['type']=='build')['current'],current)
            receipts=[dict(buildId='build1',stepId=None,current=True)]
            reconcile_publication_receipts(receipts,dict(status='unpublished',current=False))
            self.assertFalse(receipts[0]['current'])

    def test_parent_round_operations_keep_original_run_and_explicit_relation(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);current='a'*32;parent='b'*32
            class Store:
                @contextmanager
                def connection(self):
                    db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row;db.execute('CREATE TABLE events(run_id,seq)')
                    try:yield db
                    finally:db.close()
                def get(self,root,ident):return dict(revision=1,action='agent',status='completed',parentRunId=parent if ident==current else None)
                def request(self,root,ident):return ({},b'')
            def trace(store,root,ident):return dict(revision=1,status='completed',stageTrace=[dict(title='制作',steps=[dict(id='step-'+ident[0],title='操作',tool='ppt_context',status='completed',stageId='production')])],methodTrace=[])
            with patch('pptflow.agent.inspection.task_trace',side_effect=trace),patch('pptflow.agent.inspection.step_detail',return_value={'input':None,'result':None}):graph=execution_graph(Store(),root,current)
            old=next(n for n in graph['nodes'] if n.get('runId')==parent and n['type']=='operation');self.assertEqual(old['stepId'],'step-b')
            self.assertTrue(any(e['type']=='followup' and e['source']=='prior:'+parent and e['target']=='task' for e in graph['edges']))
            self.assertFalse(any(e['type']=='sequence' and e['source'].startswith('round:') and e['target'].startswith('step:') for e in graph['edges']))

    def test_outline_origin_requires_exact_saved_snapshot(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);run='a'*32;outline_run='c'*32;snapshot={'runId':outline_run,'revision':2,'outline':{'title':'大纲','pages':[{}]}}
            class Store:
                saved=snapshot
                @contextmanager
                def connection(self):
                    db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row;db.execute('CREATE TABLE events(run_id,seq)')
                    try:yield db
                    finally:db.close()
                def get(self,root,ident):return {'revision':1,'action':'agent','status':'completed'} if ident==run else {'action':'outline-save','status':'completed'}
                def request(self,root,ident):return ({'outlineSnapshot':snapshot},b'')
                def step(self,root,ident,name):return self.saved
            trace=dict(revision=1,status='completed',stageTrace=[],methodTrace=[]);store=Store()
            with patch('pptflow.agent.inspection.task_trace',return_value=trace):
                node=next(n for n in execution_graph(store,root,run)['nodes'] if n['type']=='outline');self.assertEqual(node['label'],'用户保存的大纲');self.assertEqual(node['relatedRunId'],outline_run)
                store.saved={'revision':3};node=next(n for n in execution_graph(store,root,run)['nodes'] if n['type']=='outline');self.assertNotIn('relatedRunId',node);self.assertEqual(node['label'],'已保存大纲输入')

    def test_skill_start_does_not_prove_invocation_and_success_binds_child(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);store=Receipts(root);metadata=dict(stageMethods=dict(stageId='production',skills=[dict(ref='author@6',title='作者',instructions='body',tools=['old'],mcpTools=['ppt_write_page'])]))
            payload=lambda status:json.dumps({'progress':{'status':status,'skills':[{'ref':'author@6'}],'operationId':'codex:tool-1-skill-2'}})
            store.db.execute('INSERT INTO events VALUES(?,?,?,?,?)',('run','agent.skill',payload('running'),'t',1))
            before=method_trace(root,'run',metadata,store=store)[0];self.assertNotEqual(before['state'],'invoked');self.assertEqual(before['tools'],['ppt_write_page'])
            store.db.execute('INSERT INTO events VALUES(?,?,?,?,?)',('run','agent.skill',payload('completed'),'t',2))
            after=method_trace(root,'run',metadata,store=store)[0];self.assertEqual(after['state'],'invoked');self.assertEqual(after['boundSteps'],['codex:tool-1-skill-2'])

    def test_graph_uses_wrapper_result_for_exact_parent_child(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);store=Receipts(root)
            parent=dict(id='codex:tool-1',title='Skill',tool='ppt_invoke_skill',status='completed',stageId='production')
            child=dict(id='codex:tool-1-skill-2',title='填充原页',tool='ppt_fill_template_page',status='completed',stageId='production')
            trace=dict(revision=1,status='completed',stageTrace=[dict(title='制作',steps=[parent,child])],methodTrace=[])
            def details(store,root,run,step):return {'input':None,'result':{'status':'skill_invoked','childStep':child['id']} if step==parent['id'] else {'status':'template_page_ready','slideId':'P01'}}
            with patch('pptflow.agent.inspection.task_trace',return_value=trace),patch('pptflow.agent.inspection.step_detail',side_effect=details):graph=execution_graph(store,root,'run')
            self.assertTrue(any(e['type']=='parent_call' and e['source']=='step:'+parent['id'] and e['target']=='step:'+child['id'] for e in graph['edges']))
            self.assertTrue(any(e['type']=='produces' and e['source']=='step:'+child['id'] and e['target']=='page:P01' for e in graph['edges']))

    def test_stage_projection_preserves_wrapper_identity_for_child_edge(self):
        from unittest.mock import patch
        from pptflow.agent.trace_stages import stage_trace
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);store=Receipts(root);parent='codex:tool-1';child='codex:tool-1-skill-2'
            for seq,name in enumerate((parent,child),1):
                payload=json.dumps({'activeStep':name,'stage':'执行工具'})
                store.db.execute('INSERT INTO events VALUES(?,?,?,?,?)',('run','step.started',payload,f'2026-12-04T10:00:0{seq}+00:00',seq))
            result={'status':'skill_invoked','tool':'ppt_check','childStep':child}
            store.db.execute('INSERT INTO steps VALUES(?,?,?,?)',('run',parent,json.dumps(result),'{}'))
            store.db.execute('INSERT INTO steps VALUES(?,?,?,?)',('run',child,json.dumps({'status':'checked','tool':'ppt_check'}),'{}'))
            actions=[dict(step=parent,tool='ppt_invoke_skill',stageId='delivery')]
            stages=stage_trace(store,root,dict(id='run',action='agent',status='completed'),{},actions)
            steps=[step for stage in stages for step in stage['steps']]
            self.assertEqual(next(x for x in steps if x['id']==parent)['tool'],'ppt_invoke_skill')
            trace=dict(revision=1,status='completed',stageTrace=stages,methodTrace=[])
            def detail(store,root,run,step):return {'input':None,'result':result if step==parent else {}}
            with patch('pptflow.agent.inspection.task_trace',return_value=trace),patch('pptflow.agent.inspection.step_detail',side_effect=detail):graph=execution_graph(store,root,'run')
            self.assertEqual([(e['source'],e['target']) for e in graph['edges'] if e['type']=='parent_call'],[('step:'+parent,'step:'+child)])

    def test_flow_sources_require_exact_upload_receipt_and_frozen_bytes(self):
        from unittest.mock import patch
        from pptflow.runtime import sha256
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);run='a'*32;upload='b'*32;file=root/'agent-runs'/upload/'inputs'/'data.csv';file.parent.mkdir(parents=True);file.write_text('month,value\n1,2',encoding='utf8')
            snapshot=root/'agent-runs'/run/'project.initial.json';snapshot.parent.mkdir(parents=True);snapshot.write_text(json.dumps({'sources':[{'sourceId':'data','path':file.relative_to(root).as_posix(),'sha256':sha256(file)}]}),encoding='utf8')
            class Store:
                @contextmanager
                def connection(self):
                    db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row;db.executescript("CREATE TABLE events(run_id,seq);CREATE TABLE steps(run_id,name,result);");db.execute('INSERT INTO steps VALUES(?,?,?)',(upload,'publish',json.dumps({'sourceId':'data','published':True})))
                    try:yield db
                    finally:db.close()
                def get(self,root,ident):return {'revision':1,'action':'agent','status':'attention'} if ident==run else {'action':'upload','status':'completed','result':{'sourceId':'data','published':True}}
                def request(self,root,ident):return ({'outlineSnapshot':{'runId':'reused-business-input','outline':{'title':'Saved','pages':[{}]}}},b'') if ident==run else ({'sourceId':'data','filename':'data.csv'},b'')
            trace=dict(revision=1,status='attention',stageTrace=[],methodTrace=[])
            with patch('pptflow.agent.inspection.task_trace',return_value=trace):
                result=execution_graph(Store(),root,run);source=next(n for n in result['nodes'] if n['type']=='source');outline=next(n for n in result['nodes'] if n['type']=='outline')
                self.assertEqual(source['relatedRunId'],upload);self.assertEqual(outline['label'],'复用大纲输入')
                file.write_text('changed',encoding='utf8');result=execution_graph(Store(),root,run);source=next(n for n in result['nodes'] if n['type']=='source');self.assertNotIn('relatedRunId',source)

    def test_receipts_follow_numeric_tool_order_and_keep_latest_check(self):
        paths=[Path('10-b/input.json'),Path('2-a/input.json')]
        self.assertEqual([p.parent.name for p in sorted(paths,key=codex_tool_order)],['2-a','10-b'])
        actions=[dict(step='tool-2',tool='ppt_publish',buildId='b',officeReport='render/first/office-result.json',quality=dict(projectToken='p',issues=[dict(message='old')])),dict(step='tool-10',tool='ppt_check',buildId='b',quality=dict(projectToken='p',issues=[dict(message='new')]))]
        result=collect_build_receipts(actions,'p',['b'])[0]
        self.assertEqual(result['stepId'],'tool-10');self.assertEqual(result['producingStepId'],'tool-2')
        self.assertEqual(result['quality']['issues'][0]['message'],'new');self.assertEqual(result['officeReport'],'render/first/office-result.json')

    def test_graph_cursor_reads_all_events_and_invalidates_on_project_change(self):
        from unittest.mock import patch
        from hashlib import sha256 as digest
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);project=root/'project.json';project.write_text('{}',encoding='utf8');store=Receipts(root)
            store.get=lambda root,run:dict(revision=150,status='completed')
            store.db.executemany('INSERT INTO events VALUES(?,?,?,?,?)',[('run','event','{}','2026-01-01',i) for i in range(1,151)])
            trace=dict(revision=150,status='completed',stageTrace=[],methodTrace=[])
            with patch('pptflow.agent.inspection.task_trace',return_value=trace) as inspect:
                graph=execution_graph(store,root,'run');self.assertEqual(graph['lastSeq'],150)
                token=digest(project.read_bytes()).hexdigest()
                self.assertTrue(execution_graph(store,root,'run',150,token)['unchanged']);self.assertEqual(inspect.call_count,1)
                project.write_text('{"changed":true}',encoding='utf8')
                self.assertFalse(execution_graph(store,root,'run',150,token)['unchanged']);self.assertEqual(inspect.call_count,2)

    def test_graph_distinguishes_stage_association_and_explicit_receipt(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);store=Receipts(root)
            trace=dict(revision=1,status='attention',stageTrace=[dict(id='production',title='制作',steps=[dict(id='one',title='制作',tool='ppt_write_page',status='completed',stageId='production')])],methodTrace=[dict(ref='author@1',state='loaded',stageIds=['production'],boundSteps=[])],receiptFindings=[dict(title='P03 文字越界',message='文字超出边界',severity='error',stepId='one')],buildId='build-one',actions=[dict(step='one',buildId='build-one')])
            with patch('pptflow.agent.inspection.task_trace',return_value=trace),patch('pptflow.agent.inspection.step_detail',return_value={'input':None,'result':None}):
                graph=execution_graph(store,root,'run')
            self.assertEqual([e['type'] for e in graph['edges'] if e['source']=='skill:author@1'],['stage_association'])
            self.assertEqual(next(n for n in graph['nodes'] if n['type']=='check')['status'],'error')
            self.assertEqual(graph['summary']['status'],'attention')

    def test_old_render_receipt_stays_bound_to_exact_build_and_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);dest=root/'builds'/'build-one';dest.mkdir(parents=True)
            (dest/'build.json').write_text('{}',encoding='utf8')
            (root/'manifest.json').write_text(json.dumps({'builds':['build-one','later']}),encoding='utf8')
            receipt=dict(status='rendered',buildId='build-one',render=str(dest/'render'/'earlier'))
            self.assertEqual(receipt_office_report(root,receipt),'render/earlier/office-result.json')
            receipt['render']=str(root/'outside')
            with self.assertRaises(ValueError):receipt_office_report(root,receipt)

    def test_freezing_is_not_loading_or_invoking_a_method(self):
        metadata=dict(stageMethods=dict(stageId='production',skills=[dict(ref='author@5',title='制作',instructions='frozen body',tools=['create_deck'])]))
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            self.assertEqual(method_trace(root,'run',metadata)[0]['state'],'frozen')
            file=root/'ai-runs/run/codex/driver-input.json';file.parent.mkdir(parents=True)
            file.write_text(json.dumps(dict(frozenMethods=[dict(ref='author@5',sha256='wrong')])),encoding='utf8')
            self.assertEqual(method_trace(root,'run',metadata)[0]['state'],'frozen')
            file.write_text(json.dumps(dict(frozenMethods=[dict(ref='author@5',sha256=sha256(b'frozen body').hexdigest())])),encoding='utf8')
            self.assertEqual(method_trace(root,'run',metadata)[0]['state'],'prepared')
            (file.parent/'events.jsonl').write_text('{"type":"thread.started","thread_id":"local-test"}\n',encoding='utf8')
            self.assertEqual(method_trace(root,'run',metadata)[0]['state'],'loaded')
            self.assertNotEqual(method_trace(root,'run',metadata,[dict(skillRef='author@5',step='turn-01')])[0]['state'],'invoked')
            store=Receipts(root)
            store.db.execute('INSERT INTO events VALUES(?,?,?,?,?)',('run','agent.skill',json.dumps(dict(progress=dict(operationId='turn-01',skills=[dict(ref='author@5')]))),'2026-12-04T00:00:00+00:00',1))
            method=method_trace(root,'run',metadata,[dict(skillRef='author@5',step='turn-01')],store=store)[0]
            self.assertEqual(method['state'],'invoked');self.assertEqual(method['boundSteps'],['turn-01'])

    def test_nested_step_does_not_borrow_parent_input_and_failure_is_readable(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);store=Receipts(root)
            decision=dict(action=dict(tool='invoke_skill',skillRef='editor@1',action=dict(tool='revise_slide',slideId='P01',instruction='改标题')))
            for name,result in [('turn-01:decision',decision),('turn-01:observation',{'status':'revised'}),('turn-01:context',{'status':'read'})]:
                store.db.execute('INSERT INTO steps VALUES(?,?,?,?)',('run',name,json.dumps(result),'{}'))
            outer=step_detail(store,root,'run','turn-01');child=step_detail(store,root,'run','turn-01:context')
            self.assertEqual(outer['result']['status'],'revised');self.assertIsNotNone(outer['input'])
            self.assertIsNone(child['input']);self.assertEqual(child['parentCall']['stepId'],'turn-01')
            with self.assertRaises(ValueError):step_detail(store,root,'run','turn-01:invented')
            store.db.execute('INSERT INTO events VALUES(?,?,?,?,?)',('run','tool.failed',json.dumps(dict(progress=dict(toolStep='codex:tool-failed',toolError='Invalid arguments'))),'2026-12-04T00:00:00+00:00',1))
            failed=step_detail(store,root,'run','codex:tool-failed')
            self.assertIsNone(failed['result']);self.assertEqual(failed['errors'][0]['message'],'Invalid arguments')
            self.assertEqual(failed['executionEvidence'],'failure_event')

    def test_saved_tool_input_and_result_are_bound_to_the_exact_operation(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);store=Receipts(root)
            file=root/'ai-runs/run/codex/tools/one/input.json';file.parent.mkdir(parents=True)
            file.write_text(json.dumps(dict(name='ppt_patch',arguments=dict(operations=[]))),encoding='utf8')
            store.db.execute('INSERT INTO steps VALUES(?,?,?,?)',('run','codex:tool-one','{"status":"patched"}','{}'))
            result=step_detail(store,root,'run','codex:tool-one')
            self.assertEqual(result['input']['name'],'ppt_patch');self.assertEqual(result['result']['status'],'patched')
            self.assertEqual(result['inputSource'],'saved_tool_input')
            with self.assertRaises(ValueError):step_detail(store,root,'run','codex:tool-../../outside')
            with self.assertRaises(ValueError):step_detail(store,root/'other','run','codex:tool-one')

    def test_old_local_receipt_does_not_invent_missing_input(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);store=Receipts(root)
            store.db.execute('INSERT INTO steps VALUES(?,?,?,?)',('run','local-build','{"status":"built"}','{}'))
            result=step_detail(store,root,'run','local-build')
            self.assertIsNone(result['input']);self.assertEqual(result['inputSource'],'not_recorded')
