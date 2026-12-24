import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
from pptflow.agent.codex_driver import restore_tool_schemas
from pptflow.agent.codex_tools import PptTools,InvokeSkill
from pptflow.agent.codex_reviews import StageReview

class SchemaAndSkill(unittest.TestCase):
    def test_schema_reaches_both_wire_protocols(self):
        schema=StageReview.model_json_schema()
        catalog=[dict(name='ppt_record_review',inputSchema=schema)]
        for tool in ({'type':'function','function':{'name':'mcp__ppt__ppt_record_review','parameters':{}}}, {'type':'function','name':'mcp__ppt__ppt_record_review','parameters':{}}):
            payload={'tools':[tool]};restore_tool_schemas(payload,catalog)
            target=tool.get('function',tool)
            self.assertEqual(target['parameters']['properties']['stageId']['enum'],['planning','design','production','refinement','delivery'])
            self.assertEqual(target['parameters']['$defs']['ReviewFinding']['properties']['category']['enum'],['fact','visual','delivery'])

    def test_wrapper_catalog_and_provider_keep_nested_review_enum(self):
        tool=PptTools.__new__(PptTools)
        tool.ctx=SimpleNamespace(metadata={'skillBundle':{'skills':[{'skillId':'deliver','revision':5,'mcpTools':['ppt_record_review']}]}})
        tool.calls={'ppt_record_review':(StageReview,'review',None),'ppt_invoke_skill':(InvokeSkill,'invoke',None)}
        catalog=tool.catalog()
        self.assertEqual([item['name'] for item in catalog],['ppt_invoke_skill'])
        wrapper=next(item for item in catalog if item['name']=='ppt_invoke_skill')
        self.assertEqual(wrapper['inputSchema']['type'],'object')
        branch=wrapper['inputSchema']['oneOf'][0]
        self.assertEqual(branch['properties']['arguments']['properties']['findings']['items']['properties']['category']['enum'],['fact','visual','delivery'])
        payload={'tools':[{'type':'function','function':{'name':'mcp__ppt__ppt_invoke_skill','parameters':{}}}]}
        restore_tool_schemas(payload,catalog)
        self.assertEqual(payload['tools'][0]['function']['parameters'],wrapper['inputSchema'])

    def test_create_v17_exposes_authoring_and_repair_through_wrapper(self):
        from pathlib import Path
        from pptflow.agent.skills import load_bundle
        bundle=load_bundle('presentation@17').model_dump(mode='json')
        ctx=SimpleNamespace(folder=Path('unused'),request=SimpleNamespace(mode='create'),metadata={'skillBundle':bundle,'outlineSnapshot':{'outline':{'pages':[{'slideId':'P03'}]}}})
        with patch.object(Path,'mkdir'):
            tool=PptTools(ctx)
        self.assertIn('ppt_write_page',tool.calls)
        self.assertIn('ppt_patch',tool.calls)
        catalog=tool.catalog()
        self.assertEqual({item['name'] for item in catalog},{'ppt_context','ppt_invoke_skill'})
        wrapper=next(item for item in catalog if item['name']=='ppt_invoke_skill')
        self.assertIn('ppt_write_page',[branch['properties']['tool']['const'] for branch in wrapper['inputSchema']['oneOf']])

    def test_yahei_symbol_width_uses_installed_bold_font(self):
        from pptflow.agent.svg_export import local_yahei_advances
        from svg_to_pptx.drawingml import utils, elements
        import json
        from pathlib import Path
        fonts=local_yahei_advances(Path('C:/Windows/Fonts'))
        if 'bold' not in fonts:self.skipTest('Microsoft YaHei bold is not installed')
        utils._FONT_ADVANCES_CACHE=json.loads(Path(utils.__file__).with_name('font_advances.json').read_text(encoding='utf-8'))['families']
        run=dict(text='≥90%',font_family='Microsoft YaHei',font_weight='bold',font_size=38)
        old=elements.estimate_single_line_text_frame_width([run])
        utils._FONT_ADVANCES_CACHE['microsoft yahei']=fonts
        actual=elements.estimate_single_line_text_frame_width([run])
        self.assertGreater(actual,old)
        self.assertIn('≥',fonts['bold']['advances'])

    def test_only_latest_current_blocking_review_blocks_completion(self):
        import json, tempfile
        from pathlib import Path
        from pptflow.agent.codex_driver import current_blocking_reviews
        with tempfile.TemporaryDirectory() as directory:
            folder=Path(directory);reviews=folder/'reviews';reviews.mkdir()
            def save(name,build,token,round,severity):
                (reviews/name).write_text(json.dumps({'stageId':'delivery','round':round,'buildId':build,'projectToken':token,'findings':[{'severity':severity}]}),encoding='utf8')
            save('delivery-001.json','new','token',1,'blocking')
            save('delivery-002.json','old','other',2,'blocking')
            self.assertEqual(len(current_blocking_reviews(folder,'new','token')),1)
            save('delivery-003.json','new','token',3,'advisory')
            self.assertEqual(current_blocking_reviews(folder,'new','token'),[])

    def test_same_session_repairs_and_process_errors_do_not_retry(self):
        import json, tempfile
        from pathlib import Path
        from contextlib import ExitStack
        from pptflow.agent.codex_driver import run_codex
        for fails in (False, True):
            with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
                root=Path(directory); (root/'project.json').write_text('{"revision":1}',encoding='utf8')
                build=root/'build';build.mkdir();(build/'project.json').write_text('{}',encoding='utf8')
                bench=SimpleNamespace(root=root,store=Mock())
                request=SimpleNamespace(mode='create',goal='one page')
                metadata={'model':{'model':'fixture','protocol':'chat-completions'},'config':{'python':'python'},'layouts':None,'skillBundle':{'workflow':{'revision':17},'skills':[]}}
                project=SimpleNamespace(brief=SimpleNamespace(model_dump=lambda **kw:{}),model_dump=lambda **kw:{})
                server=Mock();server.server_port=12345
                stack.enter_context(patch('pptflow.agent.codex_driver.load_project',return_value=project))
                stack.enter_context(patch('pptflow.agent.codex_driver.Broker'))
                stack.enter_context(patch('pptflow.agent.codex_driver.ThreadingHTTPServer',return_value=server))
                stack.enter_context(patch('pptflow.agent.codex_driver.Thread'))
                stack.enter_context(patch('pptflow.agent.codex_driver.launch_arguments',side_effect=lambda workspace,prompt,session_id=None:[session_id or 'new']))
                stack.enter_context(patch('pptflow.agent.codex_driver.current_run'))
                stack.enter_context(patch('pptflow.compiler.find_build',return_value=build))
                quality=stack.enter_context(patch('pptflow.checks.check_presentation',side_effect=[{'status':'needs_attention','issues':[{'severity':'error','code':'office_text_overflow'}]},{'status':'passed','issues':[]}]))
                calls=[]
                def launch(args,stdout,**kw):
                    calls.append(args[0]);folder=root/'ai-runs'/'run'/'codex'
                    stdout.write((json.dumps({'type':'thread.started','thread_id':'same-thread'})+'\n').encode());stdout.flush()
                    if not fails:
                        (folder/'published.json').write_text(json.dumps({'buildId':'build'+str(len(calls))}),encoding='utf8')
                        if len(calls)==2:(root/'project.json').write_text('{"revision":2}',encoding='utf8')
                    return SimpleNamespace(returncode=1 if fails else 0,poll=lambda:1 if fails else 0)
                stack.enter_context(patch('pptflow.agent.codex_driver.subprocess.Popen',side_effect=launch))
                if fails:
                    with self.assertRaisesRegex(ValueError,'Codex CLI未完成'):run_codex(bench,{'id':'run'},request,metadata,None)
                    self.assertEqual(calls,['new']);quality.assert_not_called()
                else:
                    result=run_codex(bench,{'id':'run'},request,metadata,None)
                    self.assertEqual(calls,['new','same-thread'])
                    self.assertEqual(result['status'],'goal_completed')

    def test_first_draft_keeps_overflow_quality_and_never_launches_paid_repair(self):
        import json,tempfile
        from pathlib import Path
        from contextlib import ExitStack
        from pptflow.runtime import sha256,read_json,write_json
        from pptflow.agent.goal import GoalRequest
        from pptflow.agent.codex_driver import run_codex
        # Exact failure: first Office publication needs_attention with title overflow.
        for flag,already_published in ((True,False),(True,True),(False,False),(None,False)):
            with self.subTest(flag=flag,already_published=already_published),tempfile.TemporaryDirectory() as directory,ExitStack() as stack:
                root=Path(directory);(root/'project.json').write_text('{}',encoding='utf8')
                build=root/'build';build.mkdir();(build/'project.json').write_text('{}',encoding='utf8')
                folder=root/'ai-runs/run/codex';folder.mkdir(parents=True)
                metadata={'model':{'model':'fixture','protocol':'chat-completions'},'config':{'python':'python'},
                    'layouts':None,'executionRoute':{'id':'svg-native'},'outlineSnapshot':{'outline':{'pages':[]}},
                    'skillBundle':{'workflow':{'revision':22},'skills':[]}}
                request=GoalRequest(goal='保留首稿，不精修',mode='create',**({} if flag is None else {'firstDraftOnly':flag}))
                project=SimpleNamespace(brief=SimpleNamespace(model_dump=lambda **kw:{}),model_dump=lambda **kw:{})
                bench=SimpleNamespace(root=root,store=Mock());server=Mock();server.server_port=12345
                receipt=dict(status='exported',buildId='first',officeReport='render/first/office-result.json',
                    projectToken=sha256(root/'project.json'),pageInputs={'hash':'unchanged'})
                if already_published:write_json(folder/'published.json',receipt)
                for name,value in [('load_project',project),('Broker',Mock()),('ThreadingHTTPServer',server),('Thread',Mock()),('current_run',Mock())]:
                    stack.enter_context(patch('pptflow.agent.codex_driver.'+name,return_value=value) if name!='current_run' else patch('pptflow.agent.codex_driver.current_run'))
                stack.enter_context(patch('pptflow.compiler.find_build',return_value=build))
                stack.enter_context(patch('pptflow.agent.codex_tools.publication_current',return_value={'current':True}))
                stack.enter_context(patch('pptflow.agent.codex_tools.page_inputs',return_value={'hash':'unchanged'}))
                first_quality={'status':'needs_attention','issues':[{'severity':'error','code':'office_text_overflow','slideId':'P01','elementId':'title'}]}
                quality=stack.enter_context(patch('pptflow.checks.check_presentation',side_effect=[first_quality,{'status':'passed','issues':[]}]))
                prompts=[];calls=[]
                stack.enter_context(patch('pptflow.agent.codex_driver.launch_arguments',side_effect=lambda workspace,prompt,session_id=None:prompts.append(prompt) or [session_id or 'new']))
                def launch(args,stdout,**kw):
                    calls.append(args[0]);stdout.write(b'{"type":"thread.started","thread_id":"same-thread"}\n');stdout.flush()
                    write_json(folder/'published.json',dict(receipt,buildId='first' if len(calls)==1 else 'repaired'))
                    return SimpleNamespace(returncode=0,poll=lambda:0)
                stack.enter_context(patch('pptflow.agent.codex_driver.subprocess.Popen',side_effect=launch))
                result=run_codex(bench,{'id':'run'},request,metadata,None)
                if flag:
                    self.assertEqual(calls,[] if already_published else ['new'])
                    self.assertEqual(result['quality'],first_quality)
                    self.assertEqual(result['status'],'codex_needs_repair')
                    self.assertEqual(result['buildId'],'first');self.assertEqual(quality.call_count,1)
                    self.assertEqual(read_json(folder/'published.json'),receipt)
                    if prompts:self.assertIn('FIRST_DRAFT_ONLY is the explicit task scope',prompts[0])
                else:
                    self.assertEqual(calls,['new','same-thread'])
                    self.assertEqual(result['status'],'goal_completed')
                    self.assertEqual(result['buildId'],'repaired')

    def test_v21_to_v23_final_prompts_keep_page_contract_after_route_selection(self):
        import tempfile
        from pathlib import Path
        from contextlib import ExitStack
        from pptflow.agent.codex_driver import run_codex
        cases = [(r,m,s,False) for r in (21,22,23) for m,s in [('create',False),('create',True),('improve',False)]]
        for revision,mode,saved,compact in cases + [(23,'create',False,True)]:
            with self.subTest(revision=revision,mode=mode,saved=saved,compact=compact),tempfile.TemporaryDirectory() as directory,ExitStack() as stack:
                root=Path(directory);(root/'project.json').write_text('{}',encoding='utf8');prompts=[]
                metadata={'contextContractVersion':3 if revision in (22,23) else 2,'model':{'model':'fixture','protocol':'chat-completions'},'config':{'python':'python'},'executionRoute':{'id':'template-fill'},'skillBundle':{'workflow':{'revision':revision},'skills':[]}}
                if compact:
                    metadata.update(contextContractVersion=4, templatePackages=[], executionRoute={'id':'svg-native'})
                if saved:metadata['savedDraft']={'repairSlides':['P01']}
                project=SimpleNamespace(brief=SimpleNamespace(model_dump=lambda **kw:{}),model_dump=lambda **kw:{})
                bench=SimpleNamespace(root=root,store=Mock());server=Mock();server.server_port=12345
                stack.enter_context(patch('pptflow.agent.codex_driver.load_project',return_value=project))
                stack.enter_context(patch('pptflow.agent.codex_driver.inherited_draft_preflight'))
                stack.enter_context(patch('pptflow.agent.codex_driver.Broker'))
                stack.enter_context(patch('pptflow.agent.codex_driver.ThreadingHTTPServer',return_value=server))
                stack.enter_context(patch('pptflow.agent.codex_driver.Thread'))
                stack.enter_context(patch('pptflow.agent.codex_driver.current_run'))
                stack.enter_context(patch('pptflow.agent.codex_driver.launch_arguments',side_effect=lambda workspace,prompt,session_id=None:prompts.append(prompt) or ['fake']))
                stack.enter_context(patch('pptflow.agent.codex_driver.subprocess.Popen',return_value=SimpleNamespace(returncode=1,poll=lambda:1)))
                with self.assertRaisesRegex(ValueError,'Codex CLI未完成'):run_codex(bench,{'id':'run'},SimpleNamespace(mode=mode,goal='goal'),metadata,None)
                self.assertEqual(len(prompts),1)
                if mode=='create':
                    self.assertIn('blueprintRevision',prompts[0]);self.assertIn('svg-native',prompts[0]);self.assertIn('no required quota',prompts[0])
                if compact:
                    self.assertIn('Skip the empty template catalog', prompts[0])
                    self.assertNotIn('paginated frozen template catalog', prompts[0])
                if saved:self.assertIn('ONLY these pages',prompts[0])
                if mode=='improve':self.assertIn('native-edit patch only requested objects',prompts[0])
                self.assertEqual('For the first draft read' in prompts[0],revision in (22,23) and mode=='create' and not saved)

    def test_v21_skill_attention_not_stage_pass(self):
        import json
        from pathlib import Path
        tool=PptTools.__new__(PptTools);store=Mock()
        tool.ctx=SimpleNamespace(folder=Path('.'),root='root',job={'id':'job'},bench=SimpleNamespace(store=store),metadata={'skillBundle':{'skills':[{'skillId':'test','revision':1,'title':'test','mcpTools':['ppt_check']}], 'workflow':{'revision':21,'stages':[{'stageId':'delivery','skills':['test@1']}]}}})
        tool.calls={'ppt_check':None,'ppt_invoke_skill':None}
        with patch('pptflow.agent.codex_tools.write_json'),patch('pptflow.agent.codex_tools.read_json',return_value={'status':'needs_attention'}),patch.object(tool,'call',return_value={'content':[]}):
            result=tool.invoke_skill({'skillRef':'test@1','tool':'ppt_check','arguments':{}},'case')
        record=json.loads(result['content'][0]['text'])
        self.assertEqual(record['callStatus'],'completed');self.assertEqual(record['artifactStatus'],'needs_attention')
        self.assertEqual(next(call.kwargs['progress']['status'] for call in store.update.call_args_list if call.args[2]=='agent.skill'),'needs_attention')

    def test_v21_review_without_page_images_marks_visual_unchecked(self):
        import tempfile
        from pathlib import Path
        from pptflow.agent.codex_reviews import record_review
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'project.json').write_text('{}',encoding='utf8');folder=root/'run';folder.mkdir()
            ctx=SimpleNamespace(root=root,folder=folder,metadata={'model':{'model':'fixture'},'skillBundle':{'workflow':{'revision':21}},'outlineSnapshot':{'outline':{'pages':[{'slideId':'P01'}]}}})
            project=SimpleNamespace(model_dump=lambda **kw:{'deck':{'slides':[]}})
            with patch('pptflow.agent.codex_reviews.load_project',return_value=project):
                result=record_review(ctx,StageReview(stageId='production',summary='checked',reviewedSlides=['P01']))
            self.assertEqual(result['visualStatus'],'not_checked');self.assertEqual(result['reviewStatus'],'needs_attention')

    def test_v21_stale_authored_pages_cannot_reuse_old_view_as_current(self):
        import tempfile
        from pathlib import Path
        from pptflow.agent.codex_reviews import record_review
        from pptflow.runtime import write_json,sha256
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'project.json').write_text('{}',encoding='utf8');folder=root/'run';folder.mkdir()
            image=root/'page.png';image.write_bytes(b'old-image')
            write_json(folder/'published.json',dict(projectToken=sha256(root/'project.json'),buildId='old'))
            write_json(folder/'tools'/'view'/'output.json',dict(slideId='P01',buildId='old',imageFile='page.png',sha256=sha256(image)))
            ctx=SimpleNamespace(root=root,folder=folder,metadata={'model':{'model':'fixture'},'skillBundle':{'workflow':{'revision':21}},'outlineSnapshot':{'outline':{'pages':[{'slideId':'P01'}]}}})
            project=SimpleNamespace(model_dump=lambda **kw:{'deck':{'slides':[]}})
            with patch('pptflow.agent.codex_reviews.load_project',return_value=project),patch('pptflow.agent.codex_tools.publication_current',return_value={'current':False}):
                result=record_review(ctx,StageReview(stageId='production',summary='checked',reviewedSlides=['P01']))
            self.assertEqual(result['visualStatus'],'not_checked');self.assertEqual(result['actualImagesRead'],[])

    def test_skill_dispatch_only_success_records_invocation(self):
        tool=PptTools.__new__(PptTools); store=Mock();step=Mock(side_effect=lambda name,title,fn,**kw:fn())
        tool.ctx=SimpleNamespace(folder=__import__('pathlib').Path('.'),root='root',job={'id':'job'},bench=SimpleNamespace(store=store),step=step,metadata={'skillBundle':{'skills':[{'skillId':'test','revision':1,'title':'test','mcpTools':['ppt_check']}], 'workflow':{'stages':[{'stageId':'delivery','skills':['test@1']}]}}})
        tool.calls={'ppt_check':None,'ppt_invoke_skill':None}
        with patch('pptflow.agent.codex_tools.write_json') as write,patch('pptflow.agent.codex_tools.read_json',return_value={'status':'ok'}),patch.object(tool,'call',return_value={'content':[]}):
            returned=tool.invoke_skill({'skillRef':'test@1','tool':'ppt_check','arguments':{}},'1-a')
            import json
            self.assertEqual(json.loads(returned['content'][0]['text']),write.call_args_list[-1].args[1])
        events=[c.args[2] for c in store.update.call_args_list]
        self.assertIn('agent.skill',events)
        store.reset_mock()
        with patch('pptflow.agent.codex_tools.write_json'),patch.object(tool,'call',side_effect=ValueError('failed')):
            with self.assertRaises(ValueError):tool.invoke_skill({'skillRef':'test@1','tool':'ppt_check','arguments':{}},'2-b')
        self.assertNotIn('agent.skill',[c.args[2] for c in store.update.call_args_list])
        with patch('pptflow.agent.codex_tools.write_json'):
            with self.assertRaises(ValueError):tool.invoke_skill({'skillRef':'test@1','tool':'ppt_publish','arguments':{}},'3-c')

if __name__=='__main__':unittest.main()
