"""Answers continue the original task with immutable inputs and existing publication receipts."""
from unittest.mock import patch

from test_agent_goal import GoalFixture, choice
from test_agent_skills import invoke
from pptflow.agent.models import TaskReply
from pptflow.agent.inspection import task_trace
from pptflow.agent.mutation import ProjectConflict, commit_project
from pptflow.runtime import read_json, sha256
from pptflow.workbench import start_project


class TaskDialog(GoalFixture):
    def ask(self, bench, **values):
        with self.send([choice('ask_user', question='请说明需要完善哪一页。')]):
            job = self.submit(bench, **values)
            waiting = self.wait(bench)
        self.assertEqual(waiting['status'], 'waiting_input', waiting)
        return waiting

    def reply(self, waiting, answer='精简首页并更新 PPTX 与预览。'):
        return TaskReply(action='reply',revision=waiting['revision'], questionStep=waiting['result']['questionStep'], answer=answer)

    def test_reply_resumes_frozen_skill_task_without_republishing(self):
        bench = self.bench()
        with self.send([invoke('refine','deck-revise@1','revise_slide',slideId='cover',instruction='精简标题'),
                        self.patch_value(), choice('ask_user',question='是否保留当前修改并生成文件？')]):
            job = self.submit(bench, workflowRef='presentation@1')
            waiting = self.wait(bench)
        self.assertEqual(waiting['status'],'waiting_input',waiting)
        revision = read_json(self.root/'project.json')['deck']['revision']
        reply = self.reply(waiting,'保留修改，生成可编辑 PPTX 和预览。')
        restarted, seen = self.bench(), []
        with self.send([invoke('deliver','deck-deliver@1','build_preview'),choice('finish',summary='补充后已继续完成。')],seen) as send:
            with patch('pptflow.agent.tools.suggest_patch',side_effect=AssertionError('must not edit twice')):
                with patch('pptflow.agent.skills.load_bundle',side_effect=AssertionError('must use frozen skill')):
                    restarted.reply_task(job['id'],reply,'stable-answer')
                    result = self.wait(restarted)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(result['id'],job['id'])
        self.assertEqual(send.call_count,2)
        self.assertEqual(read_json(self.root/'project.json')['deck']['revision'],revision)
        self.assertEqual(seen[0]['history'][-1]['observation']['answer'],reply.answer)
        with patch.object(restarted,'_launch',side_effect=AssertionError('duplicate answer must not relaunch')):
            self.assertEqual(restarted.reply_task(job['id'],reply,'stable-answer')['id'],job['id'])
        with self.assertRaises(ProjectConflict):
            restarted.reply_task(job['id'],reply.model_copy(update={'answer':'改成其他目标'}),'stable-answer')
        trace = task_trace(restarted.store,self.root,job['id'])
        self.assertIsNone(trace['pendingQuestion'])
        self.assertEqual(trace['actions'][1]['answer'],reply.answer)
        self.assertEqual(trace['actions'][1]['status'],'completed')

    def test_saved_answer_survives_process_stopping_before_launch(self):
        bench = self.bench()
        waiting = self.ask(bench)
        with patch.object(bench,'_launch') as launch:
            bench.reply_task(waiting['id'],self.reply(waiting),'before-launch')
        launch.call_args.args[1].close()
        restarted = self.bench()
        self.assertEqual(restarted.job['status'],'interrupted')
        with self.send([choice('build_preview'),choice('finish',summary='已恢复回答并完成。')]) as send:
            restarted.resume_task(waiting['id'])
            result = self.wait(restarted)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(send.call_count,2)
        self.assertEqual(len(restarted.store.list(self.root)),1)

    def test_manual_edit_while_waiting_is_preserved(self):
        bench = self.bench()
        waiting = self.ask(bench)
        candidate = read_json(self.root/'project.json')
        candidate['brief']['purpose']='保留人工补充的主题'
        commit_project(self.root,sha256(self.root/'project.json'),candidate)
        token = sha256(self.root/'project.json')
        with self.assertRaises(ProjectConflict):bench.reply_task(waiting['id'],self.reply(waiting),'after-edit')
        self.assertEqual(bench.job['status'],'needs_reconcile')
        self.assertEqual(sha256(self.root/'project.json'),token)
        self.assertIsNone(bench.store.step(self.root,waiting['id'],'turn-01:answer'))

    def test_old_question_revision_and_other_project_rejected(self):
        bench = self.bench()
        waiting = self.ask(bench)
        reply = self.reply(waiting)
        for changed in ({'revision':reply.revision-1},{'questionStep':'turn-09'}):
            with self.assertRaises(ProjectConflict):bench.reply_task(waiting['id'],reply.model_copy(update=changed),'stale')
        for answer in ('   ','x'*4001):
            with self.assertRaises(ValueError):TaskReply(action='reply',revision=reply.revision,questionStep=reply.questionStep,answer=answer)
        other = self.base/'other';start_project(other)
        with self.assertRaises(ValueError):bench.store.reply(other,waiting['id'],reply,'other-project')
        self.assertEqual(bench.job['revision'],waiting['revision'])

    def test_older_task_becomes_current_when_replying_after_another_build(self):
        bench = self.bench()
        waiting = self.ask(bench)
        other = bench.submit('build',sha256(self.root/'project.json'),b'{}','','','')
        self.assertEqual(self.wait(bench)['id'],other['id'])
        with self.send([choice('build_preview'),choice('finish',summary='原任务已完成。')]):
            bench.reply_task(waiting['id'],self.reply(waiting),'older-task')
            result = self.wait(bench)
        self.assertEqual(result['id'],waiting['id'])
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(bench.store.list(self.root)[0]['id'],waiting['id'])

    def test_active_other_task_rolls_back_answer_and_allows_retry(self):
        bench = self.bench()
        waiting = self.ask(bench)
        reply = self.reply(waiting)
        with patch.object(bench,'_launch') as launch:
            other = bench.submit('build',sha256(self.root/'project.json'),b'{}','','','')
        lease = launch.call_args.args[1]
        try:
            with self.assertRaises(ProjectConflict):bench.reply_task(waiting['id'],reply,'busy-project')
            self.assertIsNone(bench.store.step(self.root,waiting['id'],'turn-01:answer'))
            self.assertEqual(bench.store.get(self.root,waiting['id'])['status'],'waiting_input')
        finally:
            lease.close()
            bench.store.update(self.root,other['id'],status='interrupted')
        with self.send([choice('build_preview'),choice('finish',summary='已重试完成。')]):
            bench.reply_task(waiting['id'],reply,'busy-project')
            self.assertEqual(self.wait(bench)['status'],'completed')

    def test_last_turn_question_does_not_create_an_unusable_wait(self):
        bench = self.bench()
        with self.send([choice('read_slide',slideId='cover'),choice('ask_user',question='补充材料？')]):
            self.submit(bench)
            result = self.wait(bench)
        self.assertEqual(result['result']['status'],'needs_input')
        trace = task_trace(bench.store,self.root,result['id'])
        self.assertEqual(trace['pendingQuestion']['step'],'turn-02')
        self.assertEqual(trace['actions'][-1]['status'],'waiting_input')
