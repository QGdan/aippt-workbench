"""Targeted transport/scope tests; real model validation is a separate workbench run."""
import io,json,os,unittest
from types import SimpleNamespace
from unittest.mock import patch
from pptflow.mcp import serve_stdio
from pptflow.agent.codex_driver import returned_usage,chat_tool_images,Broker
from pptflow.agent.codex_tools import PptTools,PatchInput,validate_asset_links,inline_schema,PageInput,ContextInput
from pptflow.agent.goal import GoalRequest


class StreamTransport(unittest.TestCase):
    def test_heartbeat_only_is_unknown_but_delayed_split_event_is_data(self):
        from pptflow.agent.codex_driver import StreamProgress,stream_idle_ms
        self.assertEqual(stream_idle_ms({}),600000)
        progress=StreamProgress()
        progress.feed(b': PING\r\n\r\n'*32+b'da',324)
        self.assertIn('结果未知',progress.failure())
        progress.feed(b'ta: {"choices":[]}\n\n',325.1)
        self.assertFalse(progress.failure())
        self.assertEqual(progress.summary(),dict(commentLines=32,dataLines=1,firstDataSeconds=325.1))


    def test_comment_only_eof_is_not_success_or_retried(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import MagicMock
        from pptflow.agent import codex_driver
        config=dict(model='test',protocol='chat-completions',endpoint='https://fixture.invalid/v1')
        with TemporaryDirectory() as temp, patch.object(codex_driver.http,'build_opener') as opener:
            broker=Broker.__new__(Broker)
            broker.ctx=MagicMock(folder=Path(temp),metadata={'model':config})
            broker.ctx.bench.model.credentials.return_value=(config,'test-secret')
            broker.requests=0
            broker.tools=MagicMock()
            response=opener.return_value.open.return_value.__enter__.return_value
            response.read1.side_effect=[b': PING\n\n',b'']
            handler=MagicMock(wfile=io.BytesIO())
            with self.assertRaisesRegex(ConnectionError,'结果未知'):
                broker.proxy(handler,dict(stream=True,messages=[]))
            opener.return_value.open.assert_called_once()
            self.assertEqual(handler.wfile.getvalue(),b': PING\n\n')
            stats=json.loads((Path(temp)/'provider/0001/usage.json').read_text())
            self.assertEqual(stats['stream']['dataLines'],0)
            self.assertIsNone(stats['usage'])


class FrozenSvgContext(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        from pptflow.runtime import read_json
        from pptflow.template_library import pack_folder
        from pptflow.workbench import start_project
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);start_project(self.root)
        folder=pack_folder('business-review');pack=read_json(folder/'pack.json')
        pack['layouts']=[dict(layout,path='workbench/business-review/'+layout['file'],svg=(folder/layout['file']).read_text(encoding='utf-8')) for layout in pack['layouts']]
        self.metadata=dict(contextContractVersion=2,svgTemplateContextVersion=1,templatePackages=[pack],
            outlineSnapshot={'outline':{'pages':[{'slideId':'P05','title':'合成关系图'}]}},
            skillBundle={'workflow':{'revision':21},'skills':[{'skillId':'ppt-art-director','revision':8,'mcpTools':['ppt_context']}]})
        self.ctx=SimpleNamespace(root=self.root,folder=self.root/'codex',request=GoalRequest(goal='one page',mode='create'),metadata=self.metadata)
        self.tools=PptTools(self.ctx)
        self.path='workbench/business-review/templates/diagram.svg'

    def read(self,**arguments):
        model=self.tools.calls['ppt_context'][0];offset=0;parts=[]
        while True:
            result=self.tools.context(model.model_validate(dict(arguments,offset=offset)))
            if result.get('format')!='json-fragment':return result
            self.assertLessEqual(len(result['text'].encode('utf-8')),4000)
            parts.append(result['text']);offset=result['nextOffset']
            if offset is None:return json.loads(''.join(parts))

    def test_new_schema_catalog_and_four_content_slots_use_frozen_svg(self):
        from hashlib import sha256
        from pptflow.agent.codex_tools import SvgContextInput
        self.assertIs(self.tools.calls['ppt_context'][0],SvgContextInput)
        wire={v['name']:v for v in self.tools.catalog()}
        self.assertIn('templatePath',wire['ppt_context']['inputSchema']['properties'])
        nested=wire['ppt_invoke_skill']['inputSchema']['oneOf'][0]['properties']['arguments']
        self.assertIn('templatePath',nested['properties'])
        self.assertIn('ONLY an adapted native-pptx',wire['ppt_context']['description'])
        catalog=self.read(method='templates');self.assertEqual(len(catalog['templates'][0]['layouts']),11)
        self.assertEqual(self.read()['svgTemplateContext']['templates'],catalog['templates'])
        self.assertIn('templates',self.read()['methods'])
        self.assertEqual(next(l for l in catalog['templates'][0]['layouts'] if l['path']==self.path)['role'],'diagram')
        layout=next(l for l in self.metadata['templatePackages'][0]['layouts'] if l['path']==self.path)
        layout['svg']=layout['svg'].replace('{{title-0}}','冻结中文🙂'*1000)
        with patch('pptflow.agent.native_workspace.template_svg',side_effect=AssertionError('must never read current templates')):
            result=self.read(templatePath=self.path)
        self.assertEqual(result['svg'],layout['svg'])
        self.assertEqual(result['svgSha256'],sha256(layout['svg'].encode('utf-8')).hexdigest())
        slots={s['id']:s for s in result['templateContract']['slots']}
        self.assertEqual(set(slots),{'footer','title','input1','input2','hub','output'})
        for ident,bounds in {'input1':'64 234 280 140','input2':'64 443 280 140','hub':'490 338 300 120','output':'982 339 220 170'}.items():
            self.assertEqual(slots[ident],dict(id=ident,type='body',bounds=bounds,carrierTag='text'))
        self.assertEqual(result['templateContract']['identity']['data-pptx-layout'],'diagram')

    def test_reference_selectors_precede_object_text_search(self):
        for method in ('templates','template'):
            self.assertEqual(self.read(method=method,text='第6页，不是项目对象'),self.read(method='templates'))
        self.assertEqual(self.read(templatePath=self.path,text='not an object')['path'],self.path)
        self.assertEqual(self.read(method='workbench',text='not an object')['svg'],self.read(method='workbench')['svg'])
        with self.assertRaisesRegex(ValueError,'已保存设计不存在'):self.read(method='savedDesign',text='object search must not win')
        with self.assertRaisesRegex(ValueError,'Unknown method'):self.read(method='unknown',text='object search must not win')
        with self.assertRaisesRegex(ValueError,'sourceSlide is only.*templatePath'):self.read(sourceSlide=6)
        with self.assertRaisesRegex(ValueError,'Read one'):self.read(method='templates',sourceSlide=6)
        with self.assertRaisesRegex(ValueError,'Read one'):self.read(templatePath=self.path,slideId='P05')
        self.assertEqual(self.read(slideId='P05',role='nonexistent')['objects'],[])

    def test_layout_paths_cannot_read_other_files_or_unfrozen_templates(self):
        for path in ('../project.json',str(self.root/'project.json'),'templates/diagram.svg','workbench/other/templates/diagram.svg'):
            with self.subTest(path=path),self.assertRaisesRegex(ValueError,'Unknown frozen SVG templatePath'):
                self.read(templatePath=path)
        layout=next(l for l in self.metadata['templatePackages'][0]['layouts'] if l['path']==self.path)
        layout.pop('svg')
        with self.assertRaisesRegex(ValueError,'has no source'):self.read(templatePath=self.path)
        self.metadata['templatePackages'][0]['mode']='native-pptx'
        self.assertEqual(self.read(method='templates')['templates'],[])

    def test_missing_capability_preserves_old_schema_and_failed_selectors(self):
        self.metadata.pop('svgTemplateContextVersion');self.tools=PptTools(self.ctx)
        catalog={v['name']:v for v in self.tools.catalog()}
        self.assertIs(self.tools.calls['ppt_context'][0],ContextInput)
        self.assertNotIn('templatePath',catalog['ppt_context']['inputSchema']['properties'])
        self.assertNotIn('svgTemplateContext',self.read())
        self.assertEqual(self.read(method='template',text=self.path),{'objects':[]})
        with self.assertRaisesRegex(ValueError,'No original template in this task'):self.read(sourceSlide=6)
        with self.assertRaisesRegex(ValueError,'Unknown method'):self.read(method='templates')
        with self.assertRaises(ValueError):self.read(templatePath=self.path)

    def test_new_task_freezes_capability_without_launching_model(self):
        import sys
        from pptflow.workbench import Workbench,ModelSession
        from pptflow.runtime import sha256
        config=dict(agentStateDir=str(self.root/'state'),python=sys.executable)
        model=ModelSession(dict(model='fixture',protocol='chat-completions',endpoint='https://fixture.test/v1/chat/completions',apiKeyEnv=''))
        bench=Workbench(self.root,config,None,model)
        data=json.dumps(dict(goal='只检查宿主合同冻结',mode='improve',driver='codex')).encode()
        with patch.object(bench,'_launch',side_effect=lambda job,lease:lease.close()) as launch:
            job=bench.submit('agent',sha256(self.root/'project.json'),data,'','','','freeze-svg-context')
            metadata,frozen_input=bench.store.request(self.root,job['id'])
            self.assertEqual(metadata['svgTemplateContextVersion'],2)
            self.assertEqual(metadata['contextContractVersion'],3)
            self.assertEqual(bench.submit('agent',sha256(self.root/'project.json'),data,'','','','freeze-svg-context')['id'],job['id'])
            self.assertEqual(launch.call_count,1)
            self.assertEqual(bench.store.request(self.root,job['id']),(metadata,frozen_input))


class FirstDraftStyle(unittest.TestCase):
    setUp=FrozenSvgContext.setUp
    read=FrozenSvgContext.read

    def test_first_draft_flag_freezes_only_when_explicit_and_does_not_lock_followup_edits(self):
        import sys
        from pptflow.workbench import Workbench,ModelSession
        from pptflow.runtime import sha256
        bench=Workbench(self.root,dict(agentStateDir=str(self.root/'state'),python=sys.executable),None,
            ModelSession(dict(model='fixture',protocol='chat-completions',endpoint='https://fixture.test/v1/chat/completions',apiKeyEnv='')))
        outline=dict(self.metadata['outlineSnapshot'],revision=1)
        with patch.object(bench,'_launch',side_effect=lambda job,lease:lease.close()),patch('pptflow.planning.draft.read_outline',return_value=outline),patch('pptflow.template_library.snapshot',return_value=self.metadata['templatePackages']):
            for flag in (None,False,True):
                data=json.dumps(dict(goal='冻结首稿范围',mode='create',driver='codex',workflowRef='presentation@22',outlineRevision=1,**({} if flag is None else {'firstDraftOnly':flag})),ensure_ascii=False).encode()
                job=bench.submit('agent',sha256(self.root/'project.json'),data,'','','','first-draft-'+str(flag))
                metadata,frozen=bench.store.request(self.root,job['id'])
                self.assertEqual(frozen,data)
                self.assertEqual(GoalRequest.model_validate_json(frozen).firstDraftOnly,bool(flag))
                self.assertEqual(metadata['automaticModelRepairs'],not flag)
                self.assertEqual(metadata['executionRoute']['automaticModelRepairs'],not flag)
                parent=bench.store.update(self.root,job['id'],status='completed',result={'summary':'metadata only'})
            child=bench.followup_task(parent['id'],dict(revision=parent['revision'],projectToken=sha256(self.root/'project.json'),instruction='现在定向精修'),'first-draft-edit')
            _,frozen=bench.store.request(self.root,child['id']);request=GoalRequest.model_validate_json(frozen)
            self.assertEqual(request.mode,'improve');self.assertFalse(request.firstDraftOnly)

    def test_first_publication_blocks_mutations_including_skill_wrapper_but_keeps_inspection(self):
        from unittest.mock import Mock
        from pptflow.agent.codex_tools import Empty
        from pptflow.runtime import read_json,write_json
        self.ctx.request=GoalRequest(goal='只看首稿',mode='create',firstDraftOnly=True)
        self.ctx.bench=SimpleNamespace(store=Mock());self.ctx.job={'id':'run'};self.ctx.name='codex'
        self.ctx.step=lambda name,title,action,**kw:action()
        mutations=('ppt_map_data','ppt_save_design','ppt_write_page','ppt_fill_template_page','ppt_generate_image','ppt_patch','ppt_publish')
        self.ctx.metadata['skillBundle']={'workflow':{'revision':22,'stages':[{'stageId':'production','skills':['writer@1']}]},
            'skills':[{'skillId':'writer','revision':1,'title':'writer','mcpTools':list(mutations)}]}
        handlers={name:Mock(return_value={'status':'ready'}) for name in mutations}
        for name,handler in handlers.items():self.tools.calls[name]=(Empty,'fixture',handler)
        # A failed pre-publication attempt is still editable; an actual receipt locks it.
        handlers['ppt_publish'].return_value={'status':'needs_attention'}
        self.tools.call('ppt_publish',{},'failed');self.tools.call('ppt_write_page',{},'before')
        receipt={'status':'exported','buildId':'first','officeReport':'render/first/office-result.json','quality':{'status':'needs_attention'}}
        def publish(_):write_json(self.ctx.folder/'published.json',receipt);return receipt
        self.tools.calls['ppt_publish']=(Empty,'fixture',publish)
        self.tools.call('ppt_publish',{},'first')
        before=(self.ctx.folder/'published.json').read_bytes()
        for handler in handlers.values():handler.reset_mock()
        for name in mutations:
            with self.subTest(tool=name),self.assertRaisesRegex(ValueError,'FIRST_DRAFT_ONLY'):
                self.tools.call(name,{},'blocked-'+name)
        with self.assertRaisesRegex(ValueError,'FIRST_DRAFT_ONLY'):
            self.tools.call('ppt_invoke_skill',{'skillRef':'writer@1','tool':'ppt_patch','arguments':{}},'wrapped')
        for handler in handlers.values():handler.assert_not_called()
        (self.root/'first.png').write_bytes(b'published page fixture')
        for name in ('ppt_context','ppt_view','ppt_check','ppt_record_review'):
            value={'imageFile':'first.png'} if name=='ppt_view' else {'status':'needs_attention'}
            self.tools.calls[name]=(Empty,'fixture',Mock(return_value=value))
            self.assertFalse(self.tools.call(name,{},'read-'+name)['isError'])
        self.assertEqual((self.ctx.folder/'published.json').read_bytes(),before)
        self.assertEqual(read_json(self.ctx.folder/'published.json')['quality']['status'],'needs_attention')
        for mode,flag in (('create',False),('improve',True)):
            self.ctx.request=GoalRequest(goal='旧流程或后续精修',mode=mode,firstDraftOnly=flag)
            self.tools.call('ppt_patch',{},mode)
        self.assertEqual(handlers['ppt_patch'].call_count,2)

    def test_composition_default_and_hand_choices_share_visible_frozen_principles(self):
        from copy import deepcopy
        from pydantic import ValidationError
        from pptflow.agent.codex_context import composition_styles,freeze_first_draft_style
        request=GoalRequest(goal='默认自动',mode='create')
        self.assertEqual(request.compositionStyle,'auto')
        self.assertNotIn('compositionStyle',request.model_dump(mode='json'))
        self.assertEqual([s['id'] for s in composition_styles()],['auto','template','editorial','swiss'])
        pack=self.metadata['templatePackages'][0];before=deepcopy(pack)
        for original in (False,True):
            candidate=dict(pack,mode='native-pptx') if original else pack
            for style in composition_styles():
                with self.subTest(original=original,style=style['id']):
                    frozen=freeze_first_draft_style([candidate],style['id'])
                    self.assertEqual(frozen['composition'],style)
                    self.assertEqual(frozen['templates'][0]['palette'],pack['theme']['colors'])
                    self.assertEqual(frozen['templates'][0]['originalTemplate'],original)
                    self.assertIn('不重排原版',frozen['originalPolicy'])
        automatic=freeze_first_draft_style([pack])['composition']
        self.assertIn('原版相符时沿用其网格',automatic['rules'][0])
        self.assertIn('实际角色与路径',automatic['rules'][1])
        self.assertIn('选择依据',automatic['rules'][2])
        self.assertNotEqual(freeze_first_draft_style([],'editorial')['composition']['rules'],freeze_first_draft_style([],'swiss')['composition']['rules'])
        self.assertEqual(pack,before)
        with self.assertRaises(ValidationError):GoalRequest(goal='不支持',compositionStyle='unknown')
        with self.assertRaises(ValueError):freeze_first_draft_style([],'unknown')

    def test_local_theme_snapshots_cover_blue_gold_and_missing_theme_in_both_routes(self):
        from copy import deepcopy
        from pptflow.agent.codex_context import freeze_first_draft_style
        from test_template_packs import historical_snapshot
        builtin=historical_snapshot('business-review')[0]
        expected=dict(
            paper={'background':'#F7F6F2','onSurface':'#142A43','onSurfaceToken':'dark'},
            dark={'background':'#142A43','onSurface':'#FFFFFF','onSurfaceToken':'inverse'},
            accent={'background':'#B77526','onSurface':'#142A43','onSurfaceToken':'dark'})
        for original in (False,True):
            for themed in (False,True):
                with self.subTest(original=original,themed=themed):
                    pack=deepcopy(builtin)
                    if original:pack.update(id='local-original',mode='native-pptx',adaptation={'pages':[]})
                    if not themed:pack.pop('theme')
                    before=deepcopy(pack);frozen=freeze_first_draft_style([pack]);row=frozen['templates'][0]
                    self.assertEqual(pack,before)
                    self.assertEqual((frozen['revision'],frozen['scope']),(5,'new-or-free-native-objects'))
                    self.assertIn('ppt_save_design before requesting',frozen['designGuidance'])
                    self.assertTrue(any('放入讲稿' in rule for rule in frozen['rules']))
                    self.assertEqual(row['originalTemplate'],original)
                    self.assertEqual(row['resourceHash'],builtin['resourceHash'])
                    self.assertEqual(row['palette'],builtin['theme']['colors'] if themed else {})
                    self.assertEqual(row['typography'],builtin['theme']['typography'] if themed else {})
                    if themed:
                        self.assertEqual({k:row['roles']['surfaces'][k] for k in expected},expected)
                        self.assertEqual(row['roles']['ink'],'#172B43')
                        self.assertEqual(row['roles']['accent'],'#B77526')
                    else:self.assertEqual(row['roles'],{'surfaces':{}})
                    self.assertIn('原版页优先沿用',frozen['rules'][0])
                    self.assertIn('图层',frozen['rules'][0])
                    self.assertIn('缺失',frozen['missingTheme'])
        self.assertEqual(freeze_first_draft_style([])['templates'],[])

    def test_auto_candidates_keep_separate_fonts_and_palette_without_mutation(self):
        from pptflow.agent.codex_context import freeze_first_draft_style
        from test_template_packs import historical_snapshot
        packs=[historical_snapshot('business-review')[0],historical_snapshot('editorial-story')[0]]
        frozen=freeze_first_draft_style(packs)
        self.assertEqual([p['typography']['heading'] for p in frozen['templates']],['Microsoft YaHei','SimSun'])
        self.assertEqual([p['roles']['accent'] for p in frozen['templates']],['#B77526','#AF432B'])
        packs[0]['theme']['colors']['ink']='#FF0000';packs[0]['theme']['typography']['body']='changed'
        self.assertEqual(frozen['templates'][0]['palette']['ink'],'#172B43')
        self.assertEqual(frozen['templates'][0]['typography']['body'],'Microsoft YaHei')

    def test_new_context_discovers_saved_advice_and_old_context_does_not_backfill(self):
        from pptflow.agent.codex_context import freeze_first_draft_style
        for original in (False,True):
            with self.subTest(original=original):
                pack=self.metadata['templatePackages'][0]
                if original:pack.update(mode='native-pptx',adaptation={'pages':[]})
                self.tools=PptTools(self.ctx)
                self.assertNotIn('firstDraftStyle',self.read())
                self.assertNotIn('firstDraftStyle',self.read(method='visualStyle'))
                self.assertNotIn('firstDraftStyle',self.read(slideId='P05'))
                frozen=freeze_first_draft_style([pack]);self.metadata['firstDraftStyle']=frozen
                # Changed live theme and saved design cannot replace frozen recommendations.
                self.tools.theme={'colors':{'accent':'#FF0000'}}
                self.assertEqual(self.read()['firstDraftStyle']['read'],'ppt_context(method=visualStyle)')
                self.assertEqual(self.read(method='visualStyle')['firstDraftStyle'],frozen)
                self.assertEqual(self.read(slideId='P05')['firstDraftStyle']['scope'],'new-or-free-native-objects')
                self.metadata.pop('firstDraftStyle')

    def test_submit_freezes_local_snapshots_and_followup_inherits_without_backfill(self):
        import sys
        from pptflow import __version__
        from copy import deepcopy
        from pptflow.workbench import Workbench,ModelSession
        from pptflow.runtime import sha256
        from pptflow.agent.codex_context import freeze_first_draft_style
        bench=Workbench(self.root,dict(agentStateDir=str(self.root/'state'),python=sys.executable),None,
            ModelSession(dict(model='fixture',protocol='chat-completions',endpoint='https://fixture.test/v1/chat/completions',apiKeyEnv='')))
        builtin=self.metadata['templatePackages'][0]
        original=dict(deepcopy(builtin),id='local-original',mode='native-pptx',adaptation={'pages':[]})
        outline=dict(self.metadata['outlineSnapshot'],revision=1)
        with patch.object(bench,'_launch',side_effect=lambda job,lease:lease.close()),patch('pptflow.planning.draft.read_outline',return_value=outline):
            for index,packs in enumerate(([builtin],[original],[],[dict(original,theme={})])):
                with self.subTest(index=index),patch('pptflow.template_library.snapshot',return_value=packs):
                    preference=('auto','template','editorial','swiss')[index]
                    data=json.dumps(dict(goal='只冻结本地风格快照',mode='create',driver='codex',workflowRef='presentation@22',outlineRevision=1,compositionStyle=preference)).encode()
                    job=bench.submit('agent',sha256(self.root/'project.json'),data,'','','','style-'+str(index))
                    metadata,frozen_input=bench.store.request(self.root,job['id'])
                    self.assertEqual(metadata['productVersion'],__version__)
                    expected=freeze_first_draft_style(packs,preference)
                    self.assertEqual(metadata['firstDraftStyle'],expected)
                    self.assertEqual(metadata['skillBundle']['workflow']['revision'],22)
                    parent=bench.store.update(self.root,job['id'],status='completed',result={'summary':'metadata only'})
                    request=dict(revision=parent['revision'],projectToken=sha256(self.root/'project.json'),instruction='继续当前任务')
                    with patch('pptflow.agent.workbench.freeze_first_draft_style',side_effect=AssertionError('followup must inherit')):
                        child=bench.followup_task(parent['id'],request,'style-child-'+str(index))
                    child_meta,_=bench.store.request(self.root,child['id'])
                    self.assertEqual(child_meta['productVersion'],__version__)
                    self.assertEqual(child_meta['firstDraftStyle'],expected)
                    self.assertEqual(bench.store.request(self.root,job['id']),(metadata,frozen_input))
                    bench.store.update(self.root,child['id'],status='completed',result={'summary':'metadata only'})
            # A saved revision-1 contract is inherited byte-for-byte, without the new preference.
            legacy=deepcopy(expected);legacy['revision']=1
            legacy.pop('composition');legacy.pop('originalPolicy')
            legacy_metadata=dict(deepcopy(metadata),firstDraftStyle=legacy)
            job,lease=bench.store.create(self.root,'legacy-style','legacy-style','agent',sha256(self.root/'project.json'),data,legacy_metadata,'legacy style');lease.close()
            parent=bench.store.update(self.root,job['id'],status='completed',result={'summary':'metadata only'})
            request=dict(revision=parent['revision'],projectToken=sha256(self.root/'project.json'),instruction='保留旧风格合同')
            with patch('pptflow.agent.workbench.freeze_first_draft_style',side_effect=AssertionError('no migration')):
                child=bench.followup_task(parent['id'],request,'legacy-style-child')
            child_meta,_=bench.store.request(self.root,child['id'])
            self.assertEqual(child_meta['firstDraftStyle'],legacy)
            self.assertNotIn('composition',child_meta['firstDraftStyle'])
            bench.store.update(self.root,child['id'],status='completed',result={'summary':'metadata only'})
            # A pre-existing task without the field also keeps it absent in its child.
            old_metadata=deepcopy(metadata);old_metadata.pop('firstDraftStyle')
            job,lease=bench.store.create(self.root,'old-style','old-style','agent',sha256(self.root/'project.json'),data,old_metadata,'historical task');lease.close()
            self.assertNotIn('firstDraftStyle',bench.store.request(self.root,job['id'])[0])
            parent=bench.store.update(self.root,job['id'],status='completed',result={'summary':'metadata only'})
            request=dict(revision=parent['revision'],projectToken=sha256(self.root/'project.json'),instruction='保留旧冻结方法')
            with patch('pptflow.agent.workbench.freeze_first_draft_style',side_effect=AssertionError('no backfill')):
                child=bench.followup_task(parent['id'],request,'old-style-child')
            self.assertNotIn('firstDraftStyle',bench.store.request(self.root,child['id'])[0])


class PaletteProfiles(unittest.TestCase):
    setUp=FrozenSvgContext.setUp
    read=FrozenSvgContext.read

    def test_profiles_have_real_roles_and_measured_contrast(self):
        from pptflow.agent.codex_context import contrast_ratio,freeze_first_draft_style,palette_profiles
        self.assertEqual(contrast_ratio('#000000','#FFFFFF'),21)
        self.assertEqual(contrast_ratio('#123456','#123456'),1)
        self.assertAlmostEqual(contrast_ratio('#777777','#FFFFFF'),4.478089,places=5)
        for invalid in ('FFFFFF','#FFF','#12345678','red',None):
            with self.assertRaises(ValueError):contrast_ratio(invalid,'#FFFFFF')
        profiles=palette_profiles()
        self.assertEqual(len({p['id'] for p in profiles}),len(profiles))
        for profile in profiles:
            with self.subTest(profile=profile['id']):
                self.assertTrue(profile['title']);self.assertIsInstance(profile['guidance'],str)
                for color in profile['roles'].values():self.assertRegex(color,r'^#[0-9A-F]{6}$')
                policy=freeze_first_draft_style([],content=profile['id'])['palettePolicy']
                self.assertEqual(policy['profile'],profile)
                for check in policy['contrastChecks']:
                    self.assertTrue(check['passes'],check)
                    ratio=contrast_ratio(profile['roles'][check['foreground']],profile['roles'][check['background']])
                    self.assertGreaterEqual(ratio,check['minimum'])
        profiles[0]['roles']['paper']='#000000'
        self.assertNotEqual(palette_profiles()[0]['roles']['paper'],'#000000')

    def test_selection_uses_intent_before_subject_and_composition(self):
        from pptflow.agent.codex_context import freeze_first_draft_style
        cases=[('auto','技术方案','slate-blue'),('swiss','无指定','slate-blue'),
               ('editorial','无指定','warm-clay'),('auto',{'brief':{'purpose':'医疗公共服务'}},'pine-teal'),
               ('auto','文化遗产','warm-clay'),('auto','charts and research','slate-blue'),
               ('editorial','医疗项目使用蓝色','slate-blue'),('swiss','文化主题，深色背景','night-blue')]
        for preference,content,id in cases:
            with self.subTest(content=content):
                frozen=freeze_first_draft_style([],preference,content=content)
                self.assertEqual(frozen['palettePolicy']['profile']['id'],id)
                self.assertTrue(frozen['palettePolicy']['selection'])
                self.assertEqual(frozen['templates'],[])
                rules=' '.join(frozen['palettePolicy']['rules'])
                for phrase in ('一个装饰强调色','success/warning/danger/info','线型','不能仅靠红绿','不透明文字衬底'):
                    self.assertIn(phrase,rules)

    def test_original_theme_keeps_its_hex_even_when_contrast_fails(self):
        from copy import deepcopy
        from pptflow.agent.codex_context import freeze_first_draft_style
        pack=dict(id='manual-original',revision=1,mode='native-pptx',theme=dict(
            colors=dict(paper='#FFFFFF',ink='#EEEEEE',muted='#DDDDDD',accent='#FFFFAA'),typography={}))
        before=deepcopy(pack)
        for preference in ('auto','template','editorial','swiss'):
            frozen=freeze_first_draft_style([pack],preference,content='深色背景')
            self.assertEqual(frozen['palettePolicy']['mode'],'template')
            self.assertNotIn('profile',frozen['palettePolicy'])
            row=frozen['templates'][0]
            self.assertEqual(row['palette'],pack['theme']['colors'])
            self.assertTrue(any(not c['passes'] for c in row['contrastChecks']))
        self.assertEqual(pack,before)
        pack.pop('theme')
        frozen=freeze_first_draft_style([pack])
        self.assertEqual(frozen['templates'][0]['palette'],{})
        self.assertEqual(frozen['templates'][0]['contrastChecks'],[])
        self.assertNotIn('profile',frozen['palettePolicy'])

    def test_no_template_context_and_native_table_use_frozen_palette(self):
        from pptflow.agent.codex_context import contrast_ratio,freeze_first_draft_style
        from pptflow.agent.native_workspace import NativeObject,data_object,tag
        self.metadata['templatePackages']=[]
        for id in ('slate-blue','night-blue'):
            frozen=freeze_first_draft_style([],content=id);self.metadata['firstDraftStyle']=frozen
            self.tools=PptTools(self.ctx)
            method=self.read(method='visualStyle');overview=self.read()
            self.assertEqual(method['firstDraftStyle'],frozen)
            colors=frozen['palettePolicy']['profile']['roles']
            self.assertEqual(method['theme']['colors'],colors)
            self.assertEqual(overview['themeSummary']['colors'],colors)
            item=NativeObject(id='table',kind='table',dataRef='test',box=dict(x=0,y=0,w=600,h=250))
            table=data_object(item,dict(categories=['A'],series=[dict(name='value',values=[1])]),self.tools.theme)
            style=json.loads(table.find(tag('metadata')).text)['style']
            self.assertEqual(style['header_fill'],colors['accent'])
            self.assertEqual(style['header_text'],colors['onAccent'])
            self.assertGreaterEqual(contrast_ratio(style['header_text'],style['header_fill']),4.5)
        legacy=dict(frozen);legacy.pop('palettePolicy');legacy['revision']=3
        self.metadata['firstDraftStyle']=legacy;self.tools=PptTools(self.ctx)
        self.assertIsNone(self.tools.theme)
        self.assertEqual(self.read(method='visualStyle')['firstDraftStyle'],legacy)
        self.assertNotIn('palettePolicy',legacy)
        self.metadata.pop('firstDraftStyle');self.tools=PptTools(self.ctx)
        self.assertNotIn('firstDraftStyle',self.read(method='visualStyle'))

    def test_submit_freezes_goal_and_brief_selection_without_reading_evidence(self):
        import sys
        from pptflow.workbench import Workbench,ModelSession
        from pptflow.runtime import sha256
        bench=Workbench(self.root,dict(agentStateDir=str(self.root/'state'),python=sys.executable),None,
            ModelSession(dict(model='fixture',protocol='chat-completions',endpoint='https://fixture.test/v1/chat/completions',apiKeyEnv='')))
        outline=dict(revision=1,outline=dict(title='公共服务',brief=dict(purpose='生态项目'),
            pages=[dict(slideId='P05',title='证据中出现深色背景不应影响主题')]))
        data=json.dumps(dict(goal='制作内容稿',mode='create',driver='codex',outlineRevision=1,workflowRef='presentation@22')).encode()
        with patch.object(bench,'_launch',side_effect=lambda job,lease:lease.close()),patch('pptflow.planning.draft.read_outline',return_value=outline),patch('pptflow.template_library.snapshot',return_value=[]):
            job=bench.submit('agent',sha256(self.root/'project.json'),data,'','','','palette-submit')
        metadata,_=bench.store.request(self.root,job['id'])
        self.assertEqual(metadata['firstDraftStyle']['palettePolicy']['profile']['id'],'pine-teal')

    def test_design_library_api_adds_profiles_and_keeps_existing_fields(self):
        from unittest.mock import MagicMock
        from pptflow.agent.codex_context import palette_profiles
        from pptflow.design_library import summary
        from pptflow.workbench import serve
        responses=[]
        def server_factory(address,handler_type):
            server=MagicMock(server_port=0);server.__enter__.return_value=server
            def request():
                handler=handler_type.__new__(handler_type)
                handler.path='/api/design-library';handler.headers={'Host':'127.0.0.1:0'}
                handler.respond=lambda status,value:responses.append((status,value))
                handler.do_GET()
            server.serve_forever.side_effect=request
            return server
        with patch('pptflow.workbench.ThreadingHTTPServer',side_effect=server_factory),patch('pptflow.workbench.ModelSession'),patch('pptflow.workbench.ImageModelSession'),patch('sys.stdout',io.StringIO()):
            serve(self.root,dict(agentStateDir=str(self.root/'api-state')),0)
        status,value=responses.pop()
        self.assertEqual(status,200)
        self.assertEqual(value['paletteProfiles'],palette_profiles())
        self.assertEqual(value['styles'],summary())
        self.assertIn('compositionStyles',value);self.assertIn('upstream',value)


class FirstDraftInput(unittest.TestCase):
    setUp=FrozenSvgContext.setUp
    read=FrozenSvgContext.read

    def use_workflow(self,revision,**metadata):
        from pptflow.agent.stage_methods import production_bundle
        from unittest.mock import Mock
        self.metadata.update(skillBundle=production_bundle('presentation@'+str(revision)),**metadata)
        self.ctx.job={'id':'replay'};self.ctx.name='codex'
        self.ctx.bench=SimpleNamespace(store=Mock())
        self.ctx.step=lambda name,title,fn,**kwargs:fn()
        self.tools=PptTools(self.ctx)

    def test_normal_create_entry_freezes_v22_and_replays_v21_without_model(self):
        import sys
        from pptflow.workbench import Workbench,ModelSession
        from pptflow.runtime import sha256
        model=ModelSession(dict(model='fixture',protocol='chat-completions',endpoint='https://fixture.test/v1/chat/completions',apiKeyEnv=''))
        bench=Workbench(self.root,dict(agentStateDir=str(self.root/'state'),python=sys.executable),None,model)
        outline=dict(self.metadata['outlineSnapshot'],revision=1)
        with patch.object(bench,'_launch',side_effect=lambda job,lease:lease.close()) as launch,patch('pptflow.planning.draft.read_outline',return_value=outline):
            for workflow,revision in ((None,22),('presentation@21',21)):
                request=dict(goal='只核对同一图文页首稿输入',mode='create',driver='codex',templateId='business-review',outlineRevision=1)
                if workflow:request['workflowRef']=workflow
                data=json.dumps(request).encode();request_id='first-draft-'+str(revision)
                job=bench.submit('agent',sha256(self.root/'project.json'),data,'','','',request_id)
                metadata,frozen_input=bench.store.request(self.root,job['id'])
                self.assertEqual(metadata['skillBundle']['workflow']['revision'],revision)
                self.assertEqual((metadata['contextContractVersion'],metadata['svgTemplateContextVersion']),(3,2))
                self.assertEqual(metadata['outlineSnapshot'],outline)
                self.assertEqual(metadata['executionRoute']['id'],'svg-native')
                self.assertEqual(metadata['automaticModelRepairs'],True)
                self.assertEqual(len(metadata['templatePackages'][0]['layouts']),11)
                self.assertEqual(bench.submit('agent',sha256(self.root/'project.json'),data,'','','',request_id)['id'],job['id'])
                self.assertEqual(bench.store.request(self.root,job['id']),(metadata,frozen_input))
                bench.store.update(self.root,job['id'],status='cancelled')
            self.assertEqual(launch.call_count,2)

    def test_exact_tool8_denial_remains_frozen_and_new_author_reads_contract(self):
        from copy import deepcopy
        from pptflow.agent.codex_tools import WORKBENCH_AUTHORING
        # Astra 7104f77d…/codex/tools/8-9d368650bc3f/input.json.
        call=dict(skillRef='ppt-upstream-author@8',tool='ppt_context',arguments={'method':'workbench'})
        self.use_workflow(21)
        old=deepcopy(self.metadata['skillBundle'])
        with self.assertRaisesRegex(ValueError,'not authorized by the frozen workflow'):
            self.tools.call('ppt_invoke_skill',call,8)
        self.assertEqual(self.metadata['skillBundle'],old)
        self.assertEqual(self.read(method='workbench'),WORKBENCH_AUTHORING)
        self.use_workflow(22,contextContractVersion=3,svgTemplateContextVersion=2)
        old_author=next(s for s in old['skills'] if s['skillId']=='ppt-upstream-author')
        new_author=next(s for s in self.metadata['skillBundle']['skills'] if s['skillId']=='ppt-upstream-author')
        self.assertEqual(new_author['mcpTools'],[*old_author['mcpTools'],'ppt_context'])
        self.assertEqual(new_author['tools'],old_author['tools'])
        wrapper=next(t for t in self.tools.catalog() if t['name']=='ppt_invoke_skill')
        self.assertIn('ppt-upstream-author@9',wrapper['description'])
        pairs={(c['properties']['skillRef']['const'],c['properties']['tool']['const']) for c in wrapper['inputSchema']['oneOf']}
        self.assertIn(('ppt-upstream-author@9','ppt_context'),pairs)
        self.assertIn(('ppt-upstream-author@9','ppt_write_page'),pairs)
        self.assertNotIn(('ppt-upstream-author@9','ppt_save_design'),pairs)
        result=self.tools.call('ppt_invoke_skill',dict(call,skillRef='ppt-upstream-author@9'),8)
        value=json.loads(result['content'][0]['text'])
        self.assertEqual(value['result'],self.read(method='workbench'))
        self.assertIn('aspect ratio',value['result']['firstDraft'])
        self.assertEqual(value['callStatus'],'completed')
        with self.assertRaisesRegex(ValueError,'not authorized'):
            self.tools.call('ppt_invoke_skill',dict(call,skillRef='ppt-upstream-author@9',tool='ppt_save_design'),9)

    def test_new_catalog_summarizes_real_slots_without_inventing_photo_areas(self):
        self.use_workflow(22,contextContractVersion=3,svgTemplateContextVersion=2)
        catalog=self.read(method='templates');text=json.dumps(catalog)
        self.assertNotIn('<svg',text)
        for layout in catalog['templates'][0]['layouts']:
            self.assertNotIn('templateContract',layout)
            actual=self.read(templatePath=layout['path'])['templateContract']['slots']
            summary=layout['contentArea']
            self.assertEqual(summary['imageSlots'],[])
            self.assertEqual(summary['slots'],[dict(id=s['id'],kind=s['type'],bounds=s['bounds'],carrier=s['carrierTag']) for s in actual])
        self.assertGreater(len(text.encode('utf8')),4000)
        self.metadata['svgTemplateContextVersion']=1
        self.assertNotIn('contentArea',self.read(method='templates')['templates'][0]['layouts'][0])
        self.assertEqual(self.read(templatePath=self.path)['templateContract']['identity']['data-pptx-layout'],'diagram')

    def test_real_vendor_picture_slots_and_v1_frozen_catalog(self):
        from pptflow.runtime import APP
        from pptflow.agent.native_workspace import template_contract,xml
        from pptflow.agent.codex_context import frozen_svg_templates
        base=APP/'vendor/ppt-master/templates/layouts/presentation_core/templates'
        cases={
            '09_picture_caption.svg':{'picture-caption-picture-slot':'64 64 752 592'},
            '17_two_picture_caption.svg':{'two-picture-left-picture-slot':'64 152 552 320','two-picture-right-picture-slot':'664 152 552 320'}}
        self.use_workflow(22,contextContractVersion=3,svgTemplateContextVersion=2)
        pack=self.metadata['templatePackages'][0]
        pack['layouts']=[dict(path='frozen/'+name,title=name,role='picture-caption',svg=(base/name).read_text(encoding='utf8')) for name in cases]
        with patch('pptflow.agent.native_workspace.template_svg',side_effect=AssertionError('only frozen SVG allowed')):
            for entry in self.read(method='templates')['templates'][0]['layouts']:
                name=entry['title'];summary=entry['contentArea'];expected=cases[name]
                self.assertEqual(summary['imageSlots'],list(expected))
                contract=self.read(templatePath=entry['path'])['templateContract']
                pictures=[s for s in contract['slots'] if s['id'] in expected]
                self.assertEqual({s['id']:s['bounds'] for s in pictures},expected)
                self.assertTrue(all(s['type']=='picture' and s['carrierTag']=='image' for s in pictures))
                source=next(l['svg'] for l in pack['layouts'] if l['path']==entry['path'])
                decorations=xml(source).xpath('//*[local-name()="rect"]/@id')
                self.assertTrue(decorations)
                self.assertTrue(set(decorations).isdisjoint(summary['imageSlots']))
            self.metadata['svgTemplateContextVersion']=1
            old=self.read(method='templates')
            self.assertEqual(old,frozen_svg_templates([pack]))
            self.assertTrue(all(set(l)=={'path','title','role'} for l in old['templates'][0]['layouts']))
            for layout in pack['layouts']:
                self.assertEqual(self.read(templatePath=layout['path'])['templateContract'],template_contract(layout['path'],layout['svg']))

    def test_explicit_image_carrier_only_and_same_photo_page_inputs(self):
        from pptflow.runtime import read_json,sha256
        from PIL import Image
        self.use_workflow(22,contextContractVersion=3,svgTemplateContextVersion=2)
        svg='<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720"><rect id="background" width="1280" height="720"/><path id="photo-like-art" d="M0 0L10 10"/><g id="illustration" data-pptx-placeholder="body" data-pptx-bounds="0 0 900 600"><path data-pptx-carrier="true" d="M0 0L10 10"/></g><g id="photo" data-pptx-placeholder="image" data-pptx-bounds="64 180 752 440"><image data-pptx-carrier="true"/></g><g id="caption" data-pptx-placeholder="body" data-pptx-bounds="860 180 340 440"><text data-pptx-carrier="true"/></g></svg>'
        layout=dict(path='frozen/picture-caption.svg',title='图片与说明',role='narrative',svg=svg)
        self.metadata['templatePackages'][0]['layouts']=[layout]
        photo=self.root/'source-photo.png';Image.new('RGB',(960,640)).save(photo)
        spec=read_json(self.root/'project.json')
        spec['sources']=[dict(sourceId='photo-source',path='source-photo.png',sha256=sha256(photo),kind='image')]
        spec['assetManifest']['assets']=[dict(assetId='uploaded-photo',kind='image',path='source-photo.png',sha256=sha256(photo),sourceId='photo-source',provenance='用户上传')]
        # Context reads use a supplied project; model calls and page generation are absent.
        with patch('pptflow.agent.codex_tools.load_project',return_value=SimpleNamespace(model_dump=lambda **kw:spec)):
            current=self.read(method='templates')['templates'][0]['layouts'][0]['contentArea']
            self.assertEqual(current['imageSlots'],['photo'])
            self.assertEqual([s['id'] for s in current['slots']],['illustration','photo','caption'])
            image=self.read(assetId='uploaded-photo')
            self.assertEqual((image['width'],image['height'],image['sourceId']),(960,640,'photo-source'))
            self.assertEqual(self.read(templatePath=layout['path'])['svg'],svg)
            new_page=self.read(slideId='P05');new_guide=self.read(method='workbench')
            self.metadata.update(contextContractVersion=2,svgTemplateContextVersion=1)
            self.assertEqual(self.read(slideId='P05'),new_page)
            self.assertEqual(self.read(assetId='uploaded-photo'),image)
            self.assertNotIn('firstDraft',self.read(method='workbench'))
            self.assertIn('independent SVG',new_guide['firstDraft'])


class CodexPpt(unittest.TestCase):
    def test_new_catalog_describes_line_and_period_after_schema_expansion(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            ctx=SimpleNamespace(folder=Path(directory),request=GoalRequest(goal='one',mode='create'),metadata={'contextContractVersion':2,'outlineSnapshot':{'outline':{'pages':[{'slideId':'P03'}]}}})
            tools=PptTools(ctx);catalog={v['name']:v for v in tools.catalog()}
            self.assertIn('data-workbench-object',catalog['ppt_write_page']['description'])
            self.assertIn('chartType',catalog['ppt_write_page']['description'])
            period=catalog['ppt_map_data']['inputSchema']['properties']['datasets']['items']['properties']['period']
            self.assertIn('shared by every',period['description'])

    def test_compact_contract_example_materializes_native_line_chart(self):
        import tempfile
        from pathlib import Path
        from pptflow.agent.codex_tools import WORKBENCH_AUTHORING
        from pptflow.agent.native_workspace import materialize_objects,xml
        from pptflow.runtime import runtime
        contract=WORKBENCH_AUTHORING['chart'];item=dict(contract['nativeObject'],dataRef='sample')
        source='<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720" lang="zh-CN"><rect width="1280" height="720" fill="#fff"/>'+contract['marker']+'</svg>'
        page=PageInput(slideId='P03',designExplanation='折线图',svg=source,nativeObjects=[item])
        dataset=dict(datasetId='sample',categories=['4月','5月'],categoryLabel='月份',series=[dict(name='完成',values=[288,320])],unit='件',period=None,synthetic=True)
        with tempfile.TemporaryDirectory() as directory:
            result=materialize_objects(page.svg,page.nativeObjects,[dataset],Path(directory),runtime())
            self.assertFalse(xml(result).xpath('//*[@data-workbench-object]'))
            self.assertIn('data-pptx',result)

    def test_compact_contract_is_bounded_and_legacy_remains_paginated(self):
        from pptflow.agent.codex_context import context_part,CONTEXT_BYTES
        from pptflow.agent.codex_tools import WORKBENCH_AUTHORING
        from pptflow.agent.studio_context import authoring_methods
        compact=json.dumps(WORKBENCH_AUTHORING,ensure_ascii=False,separators=(',',':')).encode()
        self.assertLess(len(compact),CONTEXT_BYTES)
        old=authoring_methods('editorial',data=True)['data'];first=context_part('method',old)
        self.assertIsNotNone(first['nextOffset']);chunks=[first['text']];offset=first['nextOffset']
        while offset is not None:
            part=context_part('method',old,offset);chunks.append(part['text']);offset=part['nextOffset']
        self.assertEqual(json.loads(''.join(chunks)),old)
        self.assertIn('data-workbench-object',WORKBENCH_AUTHORING['chart']['marker'])

    def test_review_accepts_existing_host_warning_vocabulary(self):
        from pptflow.agent.codex_reviews import ReviewFinding
        value=ReviewFinding(slideId='P01',category='existing_out_of_scope',severity='warning',problem='existing frame warning',fix='preserve scope')
        self.assertEqual((value.category,value.severity),('delivery','advisory'))
        with self.assertRaises(ValueError):ReviewFinding(category='unknown',severity='warning',problem='x',fix='x')
    def test_module_bounds_overlap_is_advisory_but_real_errors_remain(self):
        from pptflow.agent.upstream_studio import classify_svg_gate
        overlap='g1 overlaps g2; keep ordinary direct-root module zones disjoint beyond tolerance'
        invalid='Invalid chart data reference'
        report=dict(summary=dict(errors=1),categories=dict(blocking=dict(count=2,issues=[dict(file='a.svg',message=overlap),dict(file='a.svg',message=invalid)])),files=[dict(errors=[overlap,invalid],warnings=[])])
        result=classify_svg_gate(report)
        self.assertEqual(result['categories']['blocking']['issues'],[dict(file='a.svg',message=invalid)])
        self.assertEqual(result['summary']['errors'],1)
        self.assertEqual(report['categories']['blocking']['count'],2)

    def test_mcp_patch_decodes_object_strings_but_keeps_literal_text(self):
        from pptflow.agent.codex_tools import patch_operations
        request=PatchInput(operations=[dict(slideId='P03',elementId='headline',op='setBox',value='{"w":850}'),dict(slideId='P03',elementId='headline',op='setText',value='{"w":850}')])
        result=patch_operations(request);self.assertEqual(result[0]['value'],dict(w=850));self.assertEqual(result[1]['value'],'{"w":850}')
        tools=object.__new__(PptTools);tools.calls={'ppt_patch':(PatchInput,'patch',None)}
        schema=tools.catalog()[0]['inputSchema']['properties']['operations']['items']['properties']['value']
        self.assertEqual(schema['type'],'string');self.assertNotIn('anyOf',schema)
        with self.assertRaisesRegex(ValueError,'JSON object'):patch_operations(PatchInput(operations=[dict(slideId='P03',elementId='headline',op='setBox',value='850')]))

    def test_context_object_selectors_notes_and_pagination(self):
        import tempfile
        from copy import deepcopy
        from pathlib import Path
        spec=dict(deck=dict(slides=[dict(slideId='P01',headline='标题',notes='页面备注',elements=[
            dict(id='headline',type='text',text='完整标题',style='heading',boxPt=dict(x=1,y=2,w=3,h=4)),
            dict(id='trend',type='chart',text='预约趋势',boxPt=dict(x=5,y=6,w=7,h=8)),
            dict(id='long',type='text',text='分页内容🙂'*1500)])]),theme=dict(textStyles={'heading':dict(fontSize=24)}))
        template=dict(sourceSlide=9,textRoles={'84':'metric-value','85':'body'},texts=[
            dict(shapeId=84,text='87.0%',groupPath=[89,82],boxPt=dict(x=91,y=140,w=92,h=48)),
            dict(shapeId=85,text='说明',groupPath=[89,82],boxPt=dict(x=91,y=218,w=232,h=65))])
        tools=object.__new__(PptTools);tools.pages=[dict(slideId='P01',title='冻结标题',notes='冻结备注')]
        tools.native_template=True;tools.pack={'id':'synthetic'}
        with tempfile.TemporaryDirectory() as directory:
            tools.folder=Path(directory)/'authoring';tools.ctx=SimpleNamespace(root='unused',request=GoalRequest(goal='edit',mode='improve'),metadata={})
            with patch('pptflow.agent.codex_tools.load_project',return_value=SimpleNamespace(model_dump=lambda **_:deepcopy(spec))),patch('pptflow.agent.template_adaptation.catalog',return_value=[template]):
                query=lambda **kwargs:tools.context(ContextInput(**kwargs))
                self.assertEqual(query(slideId='P01',role='chart')['objects'][0]['elementId'],'trend')
                title=query(slideId='P01',role='title')['objects'][0]
                self.assertEqual(title['patchAddress'],dict(slideId='P01',elementId='headline'))
                self.assertEqual(title['style'],dict(fontSize=24))
                self.assertEqual(query(slideId='P01',elementId='trend',text='趋势')['objects'][0]['elementId'],'trend')
                self.assertEqual(query(slideId='P01',elementId='missing')['objects'],[])
                original=query(sourceSlide=9,shapeId=84,text='87',role='metric-value')
                self.assertEqual(original['texts'][0]['groupPath'],[89,82])
                self.assertEqual(query(sourceSlide=9,shapeId=84,role='body')['texts'],[])
                parts=[];offset=0
                while True:
                    part=query(slideId='P01',elementId='long',offset=offset)
                    parts.append(part['text'])
                    if part['nextOffset'] is None:break
                    offset=part['nextOffset']
                self.assertEqual(json.loads(''.join(parts))['objects'][0]['text'],spec['deck']['slides'][0]['elements'][2]['text'])
                spec['deck']['slides'][0]['elements'][2]['text']='短正文'
                page=query(slideId='P01')
                self.assertNotIn('notes',page['outline']);self.assertTrue(page['outline']['notesPresent'])
                self.assertNotIn('notes',page['slide']);self.assertTrue(page['slide']['notesPresent'])
                full=query(slideId='P01',includeNotes=True)
                self.assertEqual(full['outline']['notes'],'冻结备注')
                self.assertEqual(full['slide']['notes'],'页面备注')

    def test_context_fragments_preserve_every_utf8_character(self):
        from pptflow.agent.codex_context import context_part,CONTEXT_BYTES
        source={'原文':'逐字核对🙂\n'*3000};offset=0;parts=[]
        while True:
            result=context_part('source',source,offset);parts.append(result['text'])
            self.assertLessEqual(len(result['text'].encode('utf-8')),CONTEXT_BYTES)
            if result['nextOffset'] is None:break
            self.assertGreater(result['nextOffset'],offset);offset=result['nextOffset']
        self.assertEqual(json.loads(''.join(parts)),source)
        with self.assertRaisesRegex(ValueError,'nextOffset'):context_part('source',source,3)

    def test_create_overview_omits_large_manuals_and_returns_frozen_unbuilt_page(self):
        import tempfile
        from pathlib import Path
        tools=object.__new__(PptTools);tools.pages=[dict(slideId='P01',title='冻结标题',notes='原文备注')];tools.theme={}
        spec=dict(deck=dict(slides=[]),sources=[],documents=[dict(text='large'*20000)],datasets=[],assetManifest=dict(assets=[]))
        with tempfile.TemporaryDirectory() as directory:
            tools.folder=Path(directory)/'authoring';tools.ctx=SimpleNamespace(folder=Path(directory),request=GoalRequest(goal='create',mode='create'),root='unused',metadata={})
            with patch('pptflow.agent.codex_tools.load_project',return_value=SimpleNamespace(model_dump=lambda **_:spec)):
                overview=tools.context(ContextInput());page=tools.context(ContextInput(slideId='P01'))
            self.assertNotIn('project',overview);self.assertNotIn('documents',overview)
            tools.ctx.metadata['contextContractVersion']=2
            with patch('pptflow.agent.codex_tools.load_project',return_value=SimpleNamespace(model_dump=lambda **_:spec)):
                compact=tools.context(ContextInput())
            self.assertIsInstance(compact,dict);self.assertIn('authoringContract',compact);self.assertNotEqual(compact.get('format'),'json-fragment')
            self.assertEqual(page['outline']['title'],'冻结标题');self.assertIsNone(page['slide'])

    def test_stage_review_keeps_rounds_and_binds_only_current_image_evidence(self):
        import tempfile
        from pathlib import Path
        from pptflow.agent.codex_reviews import record_review,StageReview
        from pptflow.runtime import write_json,sha256,read_json
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);folder=root/'codex';(root/'project.json').write_text('{}');(root/'page.png').write_bytes(b'page')
            ctx=SimpleNamespace(root=root,folder=folder,metadata={'model':{'model':'test'},'outlineSnapshot':{}})
            write_json(folder/'published.json',dict(buildId='new',projectToken=sha256(root/'project.json')))
            write_json(folder/'tools/1/output.json',dict(buildId='new',slideId='P03',imageFile='page.png',sha256=sha256(root/'page.png')))
            write_json(folder/'tools/2/output.json',dict(buildId='old',slideId='P04',imageFile='page.png',sha256=sha256(root/'page.png')))
            spec=SimpleNamespace(model_dump=lambda **_:dict(deck=dict(slides=[dict(slideId='P03'),dict(slideId='P04')])))
            with patch('pptflow.agent.codex_reviews.load_project',return_value=spec):
                review=StageReview(stageId='refinement',round=1,summary='已查看目标页',reviewedSlides=['P03'])
                record_review(ctx,review);saved=read_json(folder/'reviews/refinement-001.json')
                self.assertEqual(list(saved['pageImagesRead']),['P03']);self.assertEqual(saved['status'],'passed')
                self.assertTrue(record_review(ctx,review)['reused']);self.assertEqual(len(list((folder/'reviews').glob('*.json'))),1)
                (root/'project.json').write_text('{"changed":true}')
                record_review(ctx,review.model_copy(update={'round':2}))
                self.assertFalse(read_json(folder/'reviews/refinement-002.json')['buildCurrent'])
                self.assertEqual(read_json(folder/'reviews/refinement-002.json')['pageImagesRead'],{})
                next_round=record_review(ctx,review.model_copy(update={'summary':'新一轮复查','round':1}))
                self.assertEqual(next_round['round'],3);self.assertTrue((folder/'reviews/refinement-001.json').is_file())

    def test_scoped_edit_context_omits_unrelated_objects_and_authoring_manuals(self):
        spec=dict(deck=dict(slides=[dict(slideId='P03',headline='趋势',elements=[dict(type='chart',dataRef='trend',boxPt=dict(x=10,y=20,w=300,h=200))]),
            dict(slideId='P04',headline='其他页',elements=[dict(type='chart',dataRef='other')])]),
            datasets=[dict(datasetId='trend'),dict(datasetId='other')],assetManifest=dict(assets=[]))
        tools=object.__new__(PptTools)
        tools.ctx=SimpleNamespace(root='unused',request=GoalRequest(goal='只改标题',driver='codex',reviewSlides=['P03']))
        with patch('pptflow.agent.codex_tools.load_project',return_value=SimpleNamespace(model_dump=lambda **_:spec)):
            value=tools.context(ContextInput())
        self.assertEqual([p['slideId'] for p in value['project']['deck']['slides']],['P03'])
        self.assertEqual(value['project']['datasets'],[dict(datasetId='trend')])
        self.assertEqual(value['project']['deck']['slides'][0]['elements'][0]['boxPt'],dict(x=10,y=20,w=300,h=200))
        self.assertNotIn('methods',value)
        self.assertEqual(len(spec['deck']['slides']),2)

    def test_mcp_images_use_user_multimodal_parts_after_all_tool_replies(self):
        source=[dict(role='assistant',tool_calls=[dict(id='a'),dict(id='b')]),
            dict(role='tool',tool_call_id='a',content=[dict(type='text',text='page'),dict(type='image_url',image_url=dict(url='data:image/png;base64,abc'))]),
            dict(role='tool',tool_call_id='b',content='other result')]
        result=chat_tool_images(source)
        self.assertEqual([m['role'] for m in result],['assistant','tool','tool','user'])
        self.assertEqual(result[1]['content'],'page')
        self.assertEqual(result[-1]['content'][-1]['type'],'image_url')
        self.assertIsInstance(source[1]['content'],list)

    def test_mcp_schema_exposes_nested_native_chart_contract_without_refs(self):
        from pptflow.agent.codex_tools import DataMapInput
        with self.assertRaises(ValueError):DataMapInput(datasets=[])
        self.assertIn('datasets',inline_schema(DataMapInput.model_json_schema())['required'])
        schema=inline_schema(PageInput.model_json_schema())
        item=schema['properties']['nativeObjects']['items']
        self.assertIn('kind',item['required'])
        self.assertEqual(item['properties']['box']['required'],['x','y','w','h'])
        self.assertNotIn('$ref',json.dumps(schema))

    def test_svg_assets_cannot_read_arbitrary_paths_or_fetch_remote_files(self):
        validate_asset_links('<svg xmlns="http://www.w3.org/2000/svg"><image href="asset:scene"/></svg>')
        for href in ('https://example.com/photo.png','file:///C:/private.txt','C:/private.png'):
            with self.assertRaises(ValueError):validate_asset_links('<svg xmlns="http://www.w3.org/2000/svg"><image href="'+href+'"/></svg>')

    def test_stdio_handshake_and_unknown_method_are_valid_jsonrpc(self):
        incoming='\n'.join(json.dumps(v) for v in [
            dict(jsonrpc='2.0',id=1,method='initialize',params=dict(protocolVersion='2024-11-05')),
            dict(jsonrpc='2.0',method='notifications/initialized'),
            dict(jsonrpc='2.0',id=2,method='unknown')])
        output=io.StringIO()
        with patch.dict(os.environ,{'PPTFLOW_CODEX_TOKEN':'local-test-only'}),patch('sys.stdin',io.StringIO(incoming)),patch('sys.stdout',output):
            serve_stdio('http://127.0.0.1:12345')
        messages=[json.loads(v) for v in output.getvalue().splitlines()]
        self.assertEqual(len(messages),2)
        self.assertEqual(messages[0]['result']['capabilities'],{'tools':{}})
        self.assertEqual(messages[1]['error']['code'],-32601)
        with self.assertRaises(ValueError):serve_stdio('https://example.com')

    def test_usage_retains_supplier_fields_without_inventing_missing_cache(self):
        raw=b'data: {"choices":[]}\n\ndata: {"usage":{"prompt_tokens":10,"completion_tokens":2,"total_tokens":12}}\n\ndata: [DONE]\n'
        self.assertEqual(returned_usage(raw),dict(prompt_tokens=10,completion_tokens=2,total_tokens=12))
        self.assertIsNone(returned_usage(b'data: [DONE]\n'))

    def test_old_requests_keep_old_driver_and_scoped_patch_cannot_touch_another_page(self):
        self.assertEqual(GoalRequest(goal='new').model_dump(mode='json')['driver'],'codex')
        self.assertEqual(GoalRequest(goal='new',driver='codex').driver,'codex')
        tools=object.__new__(PptTools)
        tools.ctx=SimpleNamespace(root='unused',request=GoalRequest(goal='edit P03',mode='improve',driver='codex',reviewSlides=['P03']),metadata={})
        spec=SimpleNamespace(model_dump=lambda **_:dict(deck=dict(revision=1)))
        with patch('pptflow.agent.codex_tools.load_project',return_value=spec):
            with self.assertRaisesRegex(ValueError,'outside requested pages'):
                tools.patch(PatchInput(operations=[dict(slideId='P04',elementId='headline',op='setText',value='wrong page')]))
        shared=dict(deck=dict(revision=1,slides=[dict(slideId=s,elements=[dict(id='chart',type='chart',dataRef='shared')]) for s in ('P03','P04')]))
        with patch('pptflow.agent.codex_tools.load_project',return_value=SimpleNamespace(model_dump=lambda **_:shared)):
            with self.assertRaisesRegex(ValueError,'Shared chart data'):
                tools.patch(PatchInput(operations=[dict(slideId='P03',elementId='chart',op='updateData',value=dict(categories=['new']))]))


if __name__=='__main__':unittest.main()
