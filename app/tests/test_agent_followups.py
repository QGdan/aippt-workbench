"""Completed runs become immutable parents of fresh, version-checked editing rounds."""
import json
from unittest.mock import patch

from test_agent_goal import GoalFixture, choice
from test_agent_skills import invoke
from pptflow.agent.models import TaskFollowup, TaskReply, TaskControl
from pptflow.agent.mutation import ProjectConflict, commit_project
from pptflow.agent.inspection import task_trace
from pptflow.runtime import read_json, write_json, sha256
from pptflow.workbench import Workbench, start_project


class SavedDraftFollowup(GoalFixture):
    def setUp(self):
        super().setUp()
        from pptflow.agent.stage_methods import production_bundle
        from pptflow.agent.codex_tools import stable_hash,dependency_hash
        self.bench_instance=self.bench()
        self.pages=[dict(slideId='P01',title='One',notes='A'),dict(slideId='P02',title='Two',notes='B')]
        bundle=production_bundle('presentation@18')
        meta=dict(skillBundle=bundle,outlineSnapshot={'outline':{'pages':self.pages}},executionRoute={'id':'svg-native'},templatePackages=[])
        data=json.dumps(dict(goal='create draft',mode='create',driver='codex',workflowRef='presentation@18')).encode()
        token=sha256(self.root/'project.json')
        self.parent,lease=self.bench_instance.store.create(self.root,'parent','fingerprint','agent',token,data,meta,'testing');lease.close()
        self.parent=self.bench_instance.store.update(self.root,self.parent['id'],status='failed',message='known failure')
        self.author=self.root/'ai-runs'/self.parent['id']/'codex'/'authoring';self.author.mkdir(parents=True)
        blueprint=dict(readerQuestion='q',takeaway='t',dominantVisual='v',mustKeepFacts=[],evidencePlacement='notes',assetNeeds=[],adjacentContrast='different',pageMode='svg-native',layoutRef=None,bindings={},editableRoles=[])
        design=dict(rationale='r',visualStyle='editorial',palette={},typography={},motif='m',templatePack='',pages=[dict(slideId=p['slideId'],visualBlueprint='v',relationship='r',template='',imagePrompt='',blueprint=blueprint) for p in self.pages])
        write_json(self.author/'design.json',design)
        from pptflow.contracts import load_project
        spec=load_project(self.root).model_dump(mode='json')
        for i,page in enumerate(design['pages'],1):
            folder=self.author/'pages'/page['slideId'];folder.mkdir(parents=True)
            saved=dict(slideId=page['slideId'],blueprintRevision=stable_hash(page),svg='<svg/>',nativeObjects=[],designExplanation='v')
            saved['dependencyHash']=dependency_hash(saved,spec,self.root,self.author);write_json(folder/'authored.json',saved)
            svg=self.author/'svg_output'/f'{i:03d}.svg';svg.parent.mkdir(exist_ok=True);svg.write_text('source',encoding='utf8')
        (self.author.parent/'published.json').write_text('{}',encoding='utf8')

    def request_saved(self):
        return dict(revision=self.parent['revision'],projectToken=sha256(self.root/'project.json'),instruction='repair one page',mode='create',savedDraft=True,repairSlides=['P01'])

    def test_saved_draft_inherits_only_authoring_and_frozen_scope(self):
        with patch.object(self.bench_instance,'_launch',side_effect=lambda job,lease:lease.close()):
            child=self.bench_instance.followup_task(self.parent['id'],self.request_saved(),'repair-one')
        meta,data=self.bench_instance.store.request(self.root,child['id'])
        self.assertEqual(meta['svgTemplateContextVersion'],2)
        parent_meta,_=self.bench_instance.store.request(self.root,self.parent['id'])
        self.assertNotIn('svgTemplateContextVersion',parent_meta)
        self.assertNotIn('firstDraftStyle',meta)
        self.assertEqual(meta['skillBundle']['workflow']['revision'],21)
        from pptflow.agent.skills import SkillBundle
        SkillBundle.model_validate(meta['skillBundle'])
        self.assertNotIn('planning',[s['stageId'] for s in meta['skillBundle']['workflow']['stages']])
        self.assertNotIn('ppt-content-plan',[s['skillId'] for s in meta['skillBundle']['skills']])
        self.assertIn(('ppt-art-director',8),[(s['skillId'],s['revision']) for s in meta['skillBundle']['skills']])
        self.assertIn(('ppt-upstream-author',8),[(s['skillId'],s['revision']) for s in meta['skillBundle']['skills']])
        self.assertEqual(task_trace(self.bench_instance.store,self.root,child['id'])['workflow']['revision'],21)
        self.assertEqual(meta['savedDraft']['repairSlides'],['P01'])
        self.assertEqual(set(meta['savedDraft']['baseline']['rows']),{'P02'})
        folder=self.root/'ai-runs'/child['id']/'codex'
        self.assertTrue((folder/'authoring/pages/P02/authored.json').is_file())
        self.assertFalse((folder/'published.json').exists());self.assertFalse((folder/'native-patch.json').exists())
        self.assertEqual(self.bench_instance.store.get(self.root,self.parent['id'])['status'],'failed')

    def test_saved_draft_inherits_frozen_style_without_regenerating_it(self):
        from pptflow.agent.codex_context import freeze_first_draft_style
        from pptflow.agent.store import TaskStore
        frozen=freeze_first_draft_style([])
        original_request=TaskStore.request
        def with_style(store,root,run_id):
            metadata,data=original_request(store,root,run_id)
            if run_id==self.parent['id']:metadata['firstDraftStyle']=frozen
            return metadata,data
        with patch.object(TaskStore,'request',with_style),patch.object(self.bench_instance,'_launch',side_effect=lambda job,lease:lease.close()),patch('pptflow.agent.workbench.freeze_first_draft_style',side_effect=AssertionError('saved draft must inherit')):
            child=self.bench_instance.followup_task(self.parent['id'],self.request_saved(),'repair-style')
        metadata,_=original_request(self.bench_instance.store,self.root,child['id'])
        self.assertEqual(metadata['firstDraftStyle'],frozen)

    def test_existing_native_patch_is_not_dropped(self):
        (self.author.parent/'native-patch.json').write_text('{}',encoding='utf8')
        with self.assertRaisesRegex(ProjectConflict,'原生补丁'):self.bench_instance.followup_task(self.parent['id'],self.request_saved(),'patch')

    def test_unknown_outcome_and_active_lease_rejected(self):
        from pptflow.agent.mutation import FileLease
        with patch('pptflow.agent.usage.usage_summary',return_value={'unknownRequests':1}):
            with self.assertRaisesRegex(ProjectConflict,'结果未知'):self.bench_instance.followup_task(self.parent['id'],self.request_saved(),'unknown')
        with FileLease(self.bench_instance.store.folder(self.root,self.parent['id'])/'worker.lock'):
            with self.assertRaises(ProjectConflict):self.bench_instance.followup_task(self.parent['id'],self.request_saved(),'active')



class FollowupTasks(GoalFixture):
    def parent(self, bench, workflow=False, mode='create'):
        build = invoke('deliver','deck-deliver@1','build_preview') if workflow else choice('build_preview')
        with self.send([build,choice('finish',summary='上一轮已完成，保留当前页面。')]):
            self.submit(bench,mode=mode,**({'workflowRef':'presentation@1'} if workflow else {}))
            result = self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        return result

    def request(self, parent, instruction='继续精简首页标题', **changes):
        return TaskFollowup(revision=parent['revision'],projectToken=sha256(self.root/'project.json'),instruction=instruction,**changes)

    def test_followup_keeps_parent_artifacts_and_frozen_skill_with_safe_default_scope(self):
        bench = self.bench()
        parent = self.parent(bench,workflow=True)
        parent_file = self.root/'builds'/parent['result']['buildId']/'deck.pptx'
        parent_hash = sha256(parent_file)
        frozen,_ = bench.store.request(self.root,parent['id'])
        cfg,key = self.model.connection
        self.model.connection = (cfg.model_copy(update={'model':'next-round-fixture'}),key)
        request = self.request(parent)
        seen=[]
        with self.send([invoke('refine','deck-revise@1','revise_slide',slideId='cover',instruction='继续精简标题'),
                        self.patch_value(),invoke('deliver','deck-deliver@1','build_preview'),
                        choice('finish',summary='下一轮修改已完成。')],seen) as send:
            with patch('pptflow.agent.skills.load_bundle',side_effect=AssertionError('must inherit frozen skill')):
                child = bench.followup_task(parent['id'],request,'followup-once')
                result = self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        self.assertNotEqual(child['id'],parent['id'])
        self.assertEqual((result['parentRunId'],result['rootRunId'],result['roundNumber']),(parent['id'],parent['id'],2))
        self.assertEqual(seen[0]['mode'],'improve')
        self.assertEqual(seen[0]['conversation']['rounds'][0]['goal'],'精简标题并更新可编辑文稿')
        metadata,data = bench.store.request(self.root,child['id'])
        self.assertEqual(metadata['skillBundle'],frozen['skillBundle'])
        self.assertEqual(metadata['model']['model'],'next-round-fixture')
        self.assertEqual(json.loads(data)['mode'],'improve')
        self.assertEqual(sha256(parent_file),parent_hash)
        self.assertEqual(bench.store.get(self.root,parent['id']),parent)
        with patch.object(bench,'_launch',side_effect=AssertionError('retry must return the existing child')):
            self.assertEqual(bench.followup_task(parent['id'],request,'followup-once')['id'],child['id'])
        self.assertEqual(send.call_count,4)
        self.assertEqual(task_trace(bench.store,self.root,parent['id'])['followups'][0]['id'],child['id'])

    def test_later_round_carries_user_requirements_answers_and_previous_results(self):
        bench = self.bench()
        with self.send([choice('ask_user',question='这次针对哪一页？')]):
            self.submit(bench)
            waiting = self.wait(bench)
        with self.send([choice('build_preview'),choice('finish',summary='保留首页结构并生成了文件。')]):
            bench.reply_task(waiting['id'],TaskReply(action='reply',revision=waiting['revision'],
                questionStep=waiting['result']['questionStep'],answer='保留首页结构。'),'initial-answer')
            parent = self.wait(bench)
        with self.send([choice('build_preview'),choice('finish',summary='第二轮已导出。')]):
            second = bench.followup_task(parent['id'],self.request(parent,'保持当前格式重新导出'),'round-two')
            second = self.wait(bench)
        seen=[]
        with self.send([choice('build_preview'),choice('finish',summary='第三轮已完成。')],seen):
            third = bench.followup_task(second['id'],self.request(second,'再检查一次可编辑输出'),'round-three')
            third = self.wait(bench)
        rounds = seen[0]['conversation']['rounds']
        self.assertEqual(third['roundNumber'],3)
        self.assertEqual(third['rootRunId'],parent['id'])
        self.assertEqual(third['parentRunId'],second['id'])
        self.assertEqual(rounds[0]['answers'][0]['answer'],'保留首页结构。')
        self.assertEqual(rounds[1]['goal'],'保持当前格式重新导出')
        self.assertEqual(seen[0]['goal'],'再检查一次可编辑输出')

    def test_followup_uses_reviewed_current_project_after_manual_edits(self):
        bench = self.bench();parent = self.parent(bench)
        stale = self.request(parent,'保留人工修改再导出')
        spec = read_json(self.root/'project.json');spec['brief']['purpose']='人工补充的当前主题'
        commit_project(self.root,sha256(self.root/'project.json'),spec)
        current_token = sha256(self.root/'project.json')
        with self.assertRaises(ProjectConflict):bench.followup_task(parent['id'],stale,'stale-version')
        seen=[]
        with self.send([choice('build_preview'),choice('finish',summary='保留人工修改，已导出。')],seen):
            bench.followup_task(parent['id'],self.request(parent,'保留人工修改再导出'),'current-version')
            result = self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(seen[0]['project']['brief']['purpose'],'人工补充的当前主题')
        self.assertEqual(sha256(self.root/'project.json'),current_token)

    def test_duplicate_conflicting_request_stale_parent_and_other_project_rejected(self):
        bench=self.bench();parent=self.parent(bench,mode='improve')
        request=self.request(parent,mode='create')
        with patch.object(bench,'_launch') as launch:
            child=bench.followup_task(parent['id'],request,'same-message')
            self.assertEqual(bench.followup_task(parent['id'],request,'same-message')['id'],child['id'])
        launch.call_args.args[1].close()
        self.assertEqual(launch.call_count,1)
        _,data=bench.store.request(self.root,child['id'])
        self.assertEqual(json.loads(data)['mode'],'create')
        with self.assertRaises(ProjectConflict):
            bench.followup_task(parent['id'],request.model_copy(update={'instruction':'不同内容'}),'same-message')
        with self.assertRaises(ProjectConflict):
            bench.followup_task(parent['id'],request.model_copy(update={'revision':parent['revision']+1}),'wrong-parent-revision')
        other=self.base/'other';start_project(other)
        other_bench=Workbench(other,self.config,None,self.model)
        with self.assertRaises(ValueError):other_bench.followup_task(parent['id'],request,'cross-project')

    def test_pending_cancelled_and_nonagent_parents_do_not_accept_followup(self):
        bench=self.bench()
        with self.send([choice('ask_user',question='需要补充什么？')]):
            self.submit(bench);waiting=self.wait(bench)
        with self.assertRaises(ProjectConflict):bench.followup_task(waiting['id'],self.request(waiting),'still-waiting')
        cancelled=bench.control_task(waiting['id'],TaskControl(action='cancel',revision=waiting['revision']))
        with self.assertRaises(ProjectConflict):bench.followup_task(cancelled['id'],self.request(cancelled),'cancelled')
        bench.submit('build',sha256(self.root/'project.json'),b'{}','','','');built=self.wait(bench)
        with self.assertRaises(ProjectConflict):bench.followup_task(built['id'],self.request(built),'not-agent')
        for text in ('   ','x'*2501):
            with self.assertRaises(ValueError):self.request(built,text)

    def test_child_input_and_context_survive_restart_before_launch(self):
        bench=self.bench();parent=self.parent(bench)
        with patch.object(bench,'_launch') as launch:
            child=bench.followup_task(parent['id'],self.request(parent),'saved-child')
        launch.call_args.args[1].close()
        restarted=self.bench()
        self.assertEqual(restarted.job['status'],'interrupted')
        seen=[]
        with self.send([choice('build_preview'),choice('finish',summary='已恢复下一轮。')],seen):
            with patch('pptflow.agent.conversation.followup_context',side_effect=AssertionError('context must already be frozen')):
                restarted.resume_task(child['id']);result=self.wait(restarted)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(seen[0]['conversation']['rounds'][0]['summary'],parent['result']['summary'])

    def test_other_active_task_creates_no_link_and_same_message_can_retry(self):
        bench=self.bench();parent=self.parent(bench)
        with patch.object(bench,'_launch') as launch:
            other=bench.submit('build',sha256(self.root/'project.json'),b'{}','','','')
        try:
            with self.assertRaises(ProjectConflict):bench.followup_task(parent['id'],self.request(parent),'busy-followup')
            self.assertEqual(task_trace(bench.store,self.root,parent['id'])['followups'],[])
        finally:
            launch.call_args.args[1].close();bench.store.update(self.root,other['id'],status='interrupted')
        with self.send([choice('build_preview'),choice('finish',summary='已开始下一轮。')]):
            bench.followup_task(parent['id'],self.request(parent),'busy-followup')
            self.assertEqual(self.wait(bench)['status'],'completed')
