import json
import unittest
from unittest.mock import Mock, MagicMock
from pptflow.agent.goal import GoalRequest
from pptflow.agent.workbench import PersistentTasks, require_active_driver

class FrozenNativeTests(unittest.TestCase):
    def test_new_contract_and_historical_identity(self):
        self.assertEqual(GoalRequest(goal='test').driver, 'codex')
        self.assertEqual(GoalRequest.model_json_schema()['properties']['driver']['const'], 'codex')
        for data in (b'{"goal":"old"}', b'{"goal":"old","driver":"studio"}'):
            with self.assertRaisesRegex(ValueError, '原生Agent驱动已冻结'):
                require_active_driver(data)
        require_active_driver(b'{"goal":"new","driver":"codex"}')

    def test_legacy_fixture_skips_before_submission(self):
        from test_agent_goal import GoalFixture
        bench = Mock()
        with self.assertRaisesRegex(unittest.SkipTest, '原生 Agent 测试已冻结'):
            GoalFixture().submit(bench)
        bench.submit.assert_not_called()

    def test_codex_dispatch_uses_current_driver(self):
        from unittest.mock import patch
        from pptflow.agent.goal import run_goal
        request = GoalRequest(goal='test')
        with patch('pptflow.agent.codex_driver.run_codex', return_value='ok') as run:
            self.assertEqual(run_goal('bench', 'job', request, {}, None, None), 'ok')
        run.assert_called_once_with('bench', 'job', request, {}, None)

    def test_historical_progress_is_read_only(self):
        from pptflow.agent.progress import execution_state
        store = Mock()
        store.get.return_value = dict(action='agent', status='interrupted', stage='old')
        store.connection.return_value = MagicMock()
        db = store.connection.return_value.__enter__.return_value
        db.execute.return_value.fetchall.return_value = []
        store.request.return_value = ({}, b'{"goal":"old"}')
        old = execution_state(store, '.', 'missing-test-run')
        self.assertFalse(old['canResume'])
        self.assertTrue(old['readOnly'])
        self.assertIn('已冻结', old['readOnlyReason'])
        store.request.return_value = ({}, b'{"goal":"new","driver":"codex"}')
        new = execution_state(store, '.', 'missing-test-run')
        self.assertTrue(new['canResume'])
        self.assertFalse(new['readOnly'])

    def test_submit_rejects_before_model_or_store(self):
        bench = PersistentTasks()
        bench.store = Mock()
        with self.assertRaisesRegex(ValueError, '原生Agent驱动已冻结'):
            bench.submit('agent', '', b'{"goal":"test","driver":"studio"}', '', '', '')
        bench.store.assert_not_called()

    def test_resume_and_reply_do_not_mutate_historical_task(self):
        from threading import Lock
        bench = PersistentTasks()
        bench.root = 'project'
        bench.lock = Lock()
        bench.store = Mock()
        bench.store.get.return_value = {'action': 'agent'}
        bench.store.request.return_value = ({}, b'{"goal":"old"}')
        for run in (lambda: bench.resume_task('old'), lambda: bench.reply_task('old', {}, 'id')):
            with self.assertRaisesRegex(ValueError, '原生Agent驱动已冻结'):
                run()
        bench.store.resume.assert_not_called()
        bench.store.reply.assert_not_called()

if __name__ == '__main__':
    unittest.main()
