"""Deterministic regression for unbounded task progress and frozen requests."""
from test_agent_goal import GoalFixture, choice
from pptflow.agent.models import TaskReply
from pptflow.agent.goal import GoalRequest
from pptflow.agent.usage import RunUsage, current_run, provider_attempt, usage_summary
from pptflow.agent.store import TaskStopped

class TaskProgress(GoalFixture):
    def test_more_than_eight_turns_then_question_and_reply(self):
        bench=self.bench()
        with self.send([choice('read_slide',slideId='cover')]*9+[choice('ask_user',question='补充材料？')]):
            self.submit(bench); waiting=self.wait(bench)
        self.assertEqual(waiting['status'],'waiting_input',waiting)
        self.assertEqual(waiting['result']['questionStep'],'turn-10')
        with self.send([choice('build_preview'),choice('finish',summary='已完成')]):
            bench.reply_task(waiting['id'],TaskReply(action='reply',revision=waiting['revision'],questionStep='turn-10',answer='补充'),'answer')
            self.assertEqual(self.wait(bench)['status'],'completed')

    def test_more_than_sixteen_attempts_are_recorded_and_control_checked(self):
        bench=self.bench()
        from unittest.mock import patch
        with patch.object(bench,'_launch') as launch:
            job=self.submit(bench)
        lease=launch.call_args.args[1]
        try:
            scope=RunUsage(bench.store,self.root,job,None);token=current_run.set(scope)
            try:
                for _ in range(20):
                    with provider_attempt('fixture','test'): pass
                self.assertEqual(usage_summary(bench.store,job['id'])['requests'],20)
                bench.store.update(self.root,job['id'],controlRequested='cancel')
                with self.assertRaises(TaskStopped):
                    with provider_attempt('fixture','test'): pass
                self.assertEqual(usage_summary(bench.store,job['id'])['requests'],20)
            finally: current_run.reset(token)
        finally: lease.close()

    def test_legacy_request_limits_read_without_new_schema_fields(self):
        goal=GoalRequest.model_validate_json('{"goal":"目标","maxTurns":8,"maxModelRequests":16,"maxActiveSeconds":300}')
        self.assertNotIn('maxTurns',goal.model_dump())
        self.assertNotIn('maxModelRequests',GoalRequest.model_json_schema()['properties'])
