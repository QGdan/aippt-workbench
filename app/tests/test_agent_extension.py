"""Action-budget continuation replays saved work and admits only new decisions."""
from unittest.mock import patch

from test_agent_goal import GoalFixture, choice
from pptflow.agent.models import TaskExtend, TaskReply
from pptflow.agent.inspection import task_trace
from pptflow.agent.mutation import ProjectConflict, commit_project
from pptflow.runtime import read_json, sha256


class TaskExtension(GoalFixture):
    def extend(self, bench, run, additional=8):
        return bench.resume_task(run['id'],TaskExtend(action='extend',revision=run['revision'],additionalTurns=additional))

    def test_extension_after_restart_keeps_request_and_paid_results(self):
        bench=self.bench();seen=[]
        with self.send([choice('revise_slide',slideId='cover',instruction='精简标题'),self.patch_value(),
                        choice('read_slide',slideId='cover')]):
            job=self.submit(bench,maxTurns=2);stopped=self.wait(bench)
        self.assertEqual(stopped['result']['status'],'budget_reached')
        folder=bench.store.folder(self.root,job['id'])
        frozen={name:sha256(folder/name) for name in ('input.bin','request.json')}
        revision=read_json(self.root/'project.json')['deck']['revision']
        restarted=self.bench()
        with self.send([choice('build_preview'),choice('finish',summary='续接完成。')],seen) as send:
            self.extend(restarted,stopped)
            result=self.wait(restarted)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(result['id'],job['id'])
        self.assertEqual(result['turnLimit'],10)
        self.assertEqual(send.call_count,2)
        self.assertEqual(seen[0]['remainingTurns'],8)
        self.assertEqual(len(seen[0]['history']),2)
        self.assertEqual(read_json(self.root/'project.json')['deck']['revision'],revision)
        self.assertEqual({name:sha256(folder/name) for name in frozen},frozen)
        self.assertTrue((self.root/'builds'/result['result']['buildId']/'deck.pptx').is_file())
        self.assertEqual(task_trace(restarted.store,self.root,job['id'])['turnLimit'],10)
        with self.assertRaises(ProjectConflict):self.extend(restarted,result)

    def test_last_turn_question_can_be_answered_after_extension(self):
        bench=self.bench()
        with self.send([choice('read_slide',slideId='cover'),choice('ask_user',question='希望突出什么？')]):
            self.submit(bench,maxTurns=2);stopped=self.wait(bench)
        with self.send([]) as send:
            self.extend(bench,stopped,2);waiting=self.wait(bench)
        self.assertEqual(waiting['status'],'waiting_input',waiting)
        self.assertEqual(send.call_count,0)
        with self.send([choice('build_preview'),choice('finish',summary='根据补充完成。')]):
            bench.reply_task(waiting['id'],TaskReply(action='reply',revision=waiting['revision'],
                questionStep='turn-02',answer='突出执行过程'),'extension-answer')
            self.assertEqual(self.wait(bench)['status'],'completed')

    def test_duplicate_and_busy_extension_do_not_consume_allowance(self):
        bench=self.bench()
        with self.send([choice('read_slide',slideId='cover')]*2):
            self.submit(bench,maxTurns=2);stopped=self.wait(bench)
        with patch.object(bench,'_launch') as launch:
            other=self.submit(bench)
            try:
                with self.assertRaises(ProjectConflict):self.extend(bench,stopped)
                self.assertNotIn('turnLimit',bench.store.get(self.root,stopped['id']))
            finally:
                launch.call_args.args[1].close()
                bench.store.update(self.root,other['id'],status='cancelled')
            extended=self.extend(bench,stopped)
            try:
                with self.assertRaises(ProjectConflict):self.extend(bench,stopped)
                self.assertEqual(bench.store.get(self.root,stopped['id'])['turnLimit'],10)
            finally:
                launch.call_args.args[1].close()
                bench.store.update(self.root,extended['id'],status='cancelled')

    def test_manual_edit_is_kept_when_extension_conflicts(self):
        bench=self.bench()
        with self.send([choice('read_slide',slideId='cover')]*2):
            self.submit(bench,maxTurns=2);stopped=self.wait(bench)
        candidate=read_json(self.root/'project.json');candidate['brief']['purpose']='人工保留'
        commit_project(self.root,sha256(self.root/'project.json'),candidate)
        token=sha256(self.root/'project.json')
        with self.assertRaises(ProjectConflict):self.extend(bench,stopped)
        self.assertEqual(sha256(self.root/'project.json'),token)
        self.assertNotIn('turnLimit',bench.store.get(self.root,stopped['id']))
