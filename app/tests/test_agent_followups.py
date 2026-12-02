"""Completed runs become immutable parents of fresh, version-checked editing rounds."""
import json
from unittest.mock import patch

from test_agent_goal import GoalFixture, choice
from test_agent_skills import invoke
from pptflow.agent.models import TaskFollowup, TaskReply, TaskControl
from pptflow.agent.mutation import ProjectConflict, commit_project
from pptflow.agent.inspection import task_trace
from pptflow.runtime import read_json, sha256
from pptflow.workbench import Workbench, start_project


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
