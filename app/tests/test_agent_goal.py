"""Goal decisions use real revisions/compilation and durable model receipts."""
import json
from pathlib import Path
import tempfile
import sys
import time
import unittest
from threading import Thread
from io import BytesIO
from urllib.error import HTTPError
from unittest.mock import patch

from pptflow.agent.goal import Decision, GoalRequest
from pptflow.runtime import read_json, write_json, sha256
from pptflow.workbench import Workbench, ModelSession, start_project


def choice(tool, **values):
    return dict(reason='依据当前结果执行下一步', action=dict(tool=tool, **values))


class GoalFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.workers=[]
        def worker(*args,**kwargs):
            thread=Thread(*args,**kwargs);self.workers.append(thread);return thread
        factory=patch('pptflow.agent.workbench.Thread',side_effect=worker)
        factory.start();self.addCleanup(factory.stop)
        self.addCleanup(self.join_workers)
        self.base = Path(self.temp.name)
        self.root = self.base / 'project'
        start_project(self.root)
        self.config = dict(agentStateDir=str(self.base / 'state'), node='node', powershell='pwsh', fontFamily='Microsoft YaHei', python=sys.executable)
        self.model = ModelSession(dict(model='fixture', protocol='chat-completions',
            endpoint='https://fixture.test/v1/chat/completions', apiKeyEnv='', maxAttempts=1))

    def bench(self):
        return Workbench(self.root, self.config, None, self.model)

    def join_workers(self):
        for thread in self.workers:
            thread.join(timeout=30)
            self.assertFalse(thread.is_alive(),'Goal worker did not finish cleanup')

    def wait(self, bench):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if bench.job['status'] != 'running':
                self.join_workers()
                return bench.job
            time.sleep(.03)
        self.fail('Goal did not stop')

    def send(self, outputs, seen=None):
        values = iter(outputs)
        def reply(config, payload, key, timeout):
            from pptflow.providers.prompts import request_parts
            _,context,_=request_parts(payload,config.protocol)
            if seen is not None:
                seen.append(context)
            value = next(values)
            body = dict(choices=[dict(finish_reason='stop', message=dict(content=json.dumps(value)))])
            return json.dumps(body), 200, 'fixture'
        return patch('pptflow.providers.text.send_model', side_effect=reply)

    def submit(self, bench, **values):
        if values.get('driver') != 'codex':
            raise unittest.SkipTest('原生 Agent 测试已冻结；本地 Codex 测试须显式指定 driver')
        return bench.submit('agent', sha256(self.root / 'project.json'),
            json.dumps(dict(goal='精简标题并更新可编辑文稿', **values)).encode(), '', '', '')

    def patch_value(self):
        spec = read_json(self.root / 'project.json')
        return dict(baseRevision=spec['deck']['revision'], operations=[
            dict(slideId='cover', elementId='headline', op='setText', value='更清楚的标题')])


class GoalExecution(GoalFixture):
    def test_retry_time_survives_restart_and_early_resume_does_not_send(self):
        from pptflow.agent.inspection import task_trace
        bench=self.bench()
        failure=HTTPError(self.model.connection[0].endpoint,429,'rate limited',{'Retry-After':'30'},BytesIO(b'{}'))
        with patch('pptflow.providers.text.time.time',return_value=100):
            with patch('pptflow.providers.text.send_model',side_effect=failure):
                job=self.submit(bench);result=self.wait(bench)
        self.assertEqual(result['error']['retryAt'],130)
        restarted=self.bench()
        self.assertEqual(task_trace(restarted.store,self.root,job['id'])['error']['retryAt'],130)
        with patch('pptflow.providers.text.time.time',return_value=110):
            with patch('pptflow.providers.text.send_model',side_effect=AssertionError('must not send')) as send:
                restarted.resume_task(job['id']);result=self.wait(restarted)
        self.assertEqual(send.call_count,0)
        self.assertEqual(result['error']['code'],'retry_later')
        self.assertEqual(result['error']['retryAt'],130)
        with patch('pptflow.providers.text.time.time',return_value=131):
            with self.send([choice('build_preview'),choice('finish',summary='等待结束后继续成功。')]):
                restarted.resume_task(job['id']);result=self.wait(restarted)
        self.assertEqual(result['status'],'completed',result)

    def test_known_http_resume_uses_frozen_model_and_memory_credentials(self):
        config,_=self.model.connection
        self.model.connection=(config.model_copy(update={'apiKeyEnv':'PPTFLOW_TEST_RESUME_KEY'}),'fixture-main-key')
        bench=self.bench()
        failure=HTTPError(config.endpoint,502,'upstream',{},BytesIO(b'{"error":"upstream"}'))
        with patch.dict('os.environ',{'PPTFLOW_TEST_RESUME_KEY':''}):
            with patch('pptflow.providers.text.send_model',side_effect=failure):
                job=self.submit(bench);self.assertEqual(self.wait(bench)['status'],'failed')
            with self.send([choice('build_preview'),choice('finish',summary='重试后已生成文稿。')]) as send:
                bench.resume_task(job['id']);result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        self.assertTrue(all(call.args[2]=='fixture-main-key' for call in send.call_args_list))

    def test_goal_revises_then_builds_with_actual_results(self):
        bench, seen = self.bench(), []
        outputs = [choice('read_slide', slideId='cover'), choice('revise_slide', slideId='cover', instruction='精简标题'),
            self.patch_value(), choice('build_preview'), choice('finish', summary='已精简标题，PPTX 与预览已更新。')]
        with self.send(outputs, seen) as send:
            self.submit(bench)
            completed = self.wait(bench)
        self.assertEqual(completed['status'], 'completed', completed)
        self.assertEqual(send.call_count, 5)
        self.assertEqual(seen[1]['history'][0]['observation']['status'], 'read')
        self.assertEqual(read_json(self.root / 'project.json')['deck']['slides'][0]['headline'], '更清楚的标题')
        build = self.root / 'builds' / completed['result']['buildId']
        self.assertTrue((build / 'deck.pptx').is_file())
        self.assertTrue((build / 'preview/index.html').is_file())
        self.assertTrue(any(e['type'] == 'agent.action' for e in bench.store.events(self.root, completed['id'])))

    def test_false_finish_and_replace_are_observations_not_success(self):
        bench, seen = self.bench(), []
        before = sha256(self.root / 'project.json')
        with self.send([choice('create_deck', instruction='替换整稿'), choice('finish', summary='已完成'),
                        choice('ask_user', question='请补充希望修改的内容。')], seen):
            self.submit(bench)
            result = self.wait(bench)
        self.assertEqual(result['status'], 'waiting_input', result)
        self.assertEqual(result['result']['status'], 'needs_input')
        self.assertEqual(sha256(self.root / 'project.json'), before)
        self.assertEqual(seen[1]['history'][0]['observation']['status'], 'tool_error')
        self.assertEqual(seen[2]['history'][1]['observation']['status'], 'blocked')

    def test_restart_after_publish_reuses_decisions_and_edit(self):
        bench = self.bench()
        with self.send([choice('revise_slide', slideId='cover', instruction='精简标题'), self.patch_value(), choice('build_preview')]) as first:
            with patch('pptflow.agent.workbench.build_project', side_effect=RuntimeError('worker stopped before compile')):
                job = self.submit(bench)
                self.assertEqual(self.wait(bench)['status'], 'failed')
        revision = read_json(self.root / 'project.json')['deck']['revision']
        restarted = self.bench()
        with self.send([choice('finish', summary='已继续完成制作。')]) as second:
            with patch('pptflow.agent.tools.suggest_patch', side_effect=AssertionError('must not edit twice')):
                restarted.resume_task(job['id'])
                result = self.wait(restarted)
        self.assertEqual(result['status'], 'completed', result)
        self.assertEqual(read_json(self.root / 'project.json')['deck']['revision'], revision)
        self.assertEqual((first.call_count, second.call_count), (3, 1))

    def test_tool_failure_is_observed_before_question(self):
        bench, seen = self.bench(), []
        with self.send([choice('read_slide', slideId='missing'), choice('ask_user', question='补充什么？')], seen):
            self.submit(bench)
            result = self.wait(bench)
        self.assertEqual(result['status'], 'waiting_input', result)
        self.assertEqual(result['result']['status'], 'needs_input')
        self.assertEqual(seen[1]['history'][0]['observation']['status'], 'tool_error')

    def test_unregistered_tools_and_path_arguments_are_rejected(self):
        for action in (dict(tool='shell', command='anything'), dict(tool='build_preview', path='elsewhere')):
            with self.assertRaises(ValueError):
                Decision.model_validate(dict(reason='执行', action=action))


if __name__ == '__main__':
    unittest.main()
