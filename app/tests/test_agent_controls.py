"""Control requests stop future work while preserving admitted operations and receipts."""
from threading import Event
from unittest.mock import patch
import json

from test_agent_goal import GoalFixture, choice
from pptflow.agent.models import TaskControl
from pptflow.agent.store import TaskStopped
from pptflow.agent.mutation import ProjectConflict, commit_project
from pptflow.revision import revise_project
from pptflow.runtime import read_json, sha256
from pptflow.workbench import start_project


class TaskControls(GoalFixture):
    def control(self, bench, job, action):
        return bench.control_task(job['id'],TaskControl(action=action,revision=job['revision']))

    def test_pause_during_model_call_saves_response_and_resumes_without_resending(self):
        bench = self.bench()
        before = sha256(self.root/'project.json')
        entered, release = Event(), Event()
        outputs = [choice('revise_slide',slideId='cover',instruction='精简标题'),self.patch_value(),
                   choice('build_preview'),choice('finish',summary='暂停后已继续完成。')]
        with self.send(outputs) as send:
            original = send.side_effect
            def blocked(*args):
                if send.call_count == 1:
                    entered.set()
                    if not release.wait(10):raise RuntimeError('fixture release timeout')
                return original(*args)
            send.side_effect = blocked
            job = self.submit(bench)
            try:
                self.assertTrue(entered.wait(5))
                requested = self.control(bench,job,'pause')
                self.assertEqual(requested['status'],'running')
                self.assertEqual(requested['controlRequested'],'pause')
                self.assertEqual(self.control(bench,job,'pause')['revision'],requested['revision'])
                with self.assertRaises(TaskStopped):bench.store.start_step(self.root,job['id'],'forbidden','不得开始')
                self.assertIsNone(bench.store.step(self.root,job['id'],'forbidden'))
                self.assertEqual(send.call_count,1)
            finally:release.set()
            stopped = self.wait(bench)
            self.assertEqual(stopped['status'],'paused',stopped)
            self.assertEqual(sha256(self.root/'project.json'),before)
            self.assertIsNotNone(bench.store.step(self.root,job['id'],'turn-01:decision'))
            restarted = self.bench()
            restarted.resume_task(job['id'])
            result = self.wait(restarted)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(send.call_count,4)
        self.assertEqual(result['id'],job['id'])
        with self.assertRaises(ProjectConflict):self.control(restarted,result,'cancel')

    def test_pause_after_publication_does_not_repeat_the_revision(self):
        bench = self.bench()
        entered, release = Event(), Event()
        def published(*args,**kwargs):
            result = revise_project(*args,**kwargs)
            entered.set()
            if not release.wait(10):raise RuntimeError('fixture release timeout')
            return result
        with patch('pptflow.agent.workbench.revise_project',side_effect=published):
            job = bench.submit('patch',sha256(self.root/'project.json'),json.dumps(self.patch_value()).encode(),'','','')
            try:
                self.assertTrue(entered.wait(5))
                self.control(bench,job,'pause')
            finally:release.set()
            stopped = self.wait(bench)
        revision = read_json(self.root/'project.json')['deck']['revision']
        self.assertEqual(stopped['status'],'paused',stopped)
        with patch('pptflow.agent.workbench.revise_project',side_effect=AssertionError('must not publish twice')):
            bench.resume_task(job['id'])
            result = self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(read_json(self.root/'project.json')['deck']['revision'],revision)
        self.assertTrue((self.root/'builds'/result['result']['buildId']/'deck.pptx').is_file())

    def test_cancel_during_model_call_never_starts_the_planned_tool(self):
        bench = self.bench()
        entered, release = Event(), Event()
        before = sha256(self.root/'project.json')
        with self.send([choice('build_preview')]) as send:
            original = send.side_effect
            def blocked(*args):
                entered.set()
                if not release.wait(10):raise RuntimeError('fixture release timeout')
                return original(*args)
            send.side_effect = blocked
            with patch('pptflow.agent.workbench.build_project',side_effect=AssertionError('must not build after cancellation')):
                job = self.submit(bench)
                try:
                    self.assertTrue(entered.wait(5))
                    self.control(bench,job,'pause')
                    self.control(bench,job,'cancel')
                    with self.assertRaises(ProjectConflict):self.control(bench,job,'pause')
                finally:release.set()
                result = self.wait(bench)
        self.assertEqual(result['status'],'cancelled',result)
        self.assertEqual(send.call_count,1)
        self.assertEqual(sha256(self.root/'project.json'),before)
        self.assertEqual(self.control(bench,job,'cancel')['revision'],result['revision'])
        with self.assertRaises(ProjectConflict):bench.resume_task(job['id'])

    def test_paused_question_restores_waiting_without_starting_a_worker(self):
        bench = self.bench()
        with self.send([choice('ask_user',question='请说明需要完善哪一页。')]):
            self.submit(bench)
            waiting = self.wait(bench)
        paused = self.control(bench,waiting,'pause')
        self.assertEqual(paused['pausedFrom'],'waiting_input')
        restarted = self.bench()
        with patch.object(restarted,'_launch',side_effect=AssertionError('no worker needed while waiting')):
            restored = restarted.resume_task(waiting['id'])
        self.assertEqual(restored['status'],'waiting_input')
        self.assertEqual(restored['result']['question'],waiting['result']['question'])
        self.control(restarted,restored,'cancel')
        self.assertEqual(restarted.job['status'],'cancelled')

    def test_cancel_retains_provider_failure_without_resending(self):
        bench = self.bench()
        entered, release = Event(), Event()
        def timeout(*args):
            entered.set()
            if not release.wait(10):raise RuntimeError('fixture release timeout')
            raise TimeoutError()
        with patch('pptflow.providers.text.send_model',side_effect=timeout) as send:
            job = self.submit(bench)
            try:
                self.assertTrue(entered.wait(5))
                self.control(bench,job,'cancel')
            finally:release.set()
            result = self.wait(bench)
        self.assertEqual(result['status'],'cancelled',result)
        self.assertEqual(result['error']['code'],'timeout')
        self.assertEqual(send.call_count,1)
        with self.assertRaises(ProjectConflict):bench.resume_task(job['id'])

    def test_pending_control_survives_dead_worker_recovery(self):
        bench = self.bench()
        for action, expected in [('pause','paused'),('cancel','cancelled')]:
            with self.subTest(action=action):
                with patch.object(bench,'_launch') as launch:
                    job = self.submit(bench)
                self.control(bench,job,action)
                launch.call_args.args[1].close()
                with patch('pptflow.providers.text.send_model',side_effect=AssertionError('recovery must not call model')):
                    restarted = self.bench()
                self.assertEqual(restarted.store.get(self.root,job['id'])['status'],expected)

    def test_control_and_final_result_are_settled_in_one_transaction(self):
        bench = self.bench()
        with patch.object(bench,'_launch') as launch:
            job = self.submit(bench)
        launch.call_args.args[1].close()
        self.control(bench,job,'pause')
        paused = bench.store.settle(self.root,job['id'],'run.completed',status='completed',result={'status':'goal_completed'})
        self.assertEqual(paused['status'],'paused')
        self.assertEqual(paused['result']['status'],'goal_completed')
        cancelled = self.control(bench,paused,'cancel')
        late = bench.store.settle(self.root,job['id'],'run.failed',status='failed',message='late worker result')
        self.assertEqual(late['revision'],cancelled['revision'])
        self.assertEqual(late['status'],'cancelled')

    def test_paused_task_keeps_manual_edits_and_controls_are_project_scoped(self):
        bench = self.bench()
        with patch.object(bench,'_launch') as launch:
            job = self.submit(bench)
        launch.call_args.args[1].close()
        self.control(bench,job,'pause')
        bench.store.recover(self.root)
        candidate = read_json(self.root/'project.json');candidate['brief']['purpose']='保留人工修改'
        commit_project(self.root,sha256(self.root/'project.json'),candidate)
        token = sha256(self.root/'project.json')
        with self.assertRaises(ProjectConflict):bench.resume_task(job['id'])
        self.assertEqual(sha256(self.root/'project.json'),token)
        other=self.base/'other';start_project(other)
        with self.assertRaises(ValueError):bench.store.control(other,job['id'],TaskControl(action='cancel',revision=1))
        current = bench.store.get(self.root,job['id'])
        with self.assertRaises(ProjectConflict):self.control(bench,{**current,'revision':current['revision']+100},'cancel')
