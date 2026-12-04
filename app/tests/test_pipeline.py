"""Local HTTP fixtures exercise provider failures and actual build-stage recovery."""
from copy import deepcopy
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import json
import os
import tempfile
import threading
import unittest
from unittest.mock import patch
from pptflow.runtime import APP,init_project,read_json,write_json,runtime,sha256
from pptflow.providers import generate,ProviderConfig
from pptflow.providers.tasks import validate_output
from pptflow.pipeline import run_pipeline


class FixtureServer:
    def __init__(self,responses):
        self.responses=list(responses);self.requests=[];self.client_headers=[];owner=self
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                owner.client_headers.append(dict(userAgent=self.headers.get('User-Agent'),accept=self.headers.get('Accept')))
                owner.requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
                status,body=owner.responses.pop(0)
                self.send_response(status);self.send_header('Content-Type','application/json');self.end_headers();self.wfile.write(json.dumps(body,ensure_ascii=False).encode())
            def log_message(self,*args):pass
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
    def __enter__(self):return self
    def __exit__(self,*args):self.server.shutdown();self.server.server_close();self.thread.join()
    def config(self,protocol='responses'):
        return dict(protocol=protocol,endpoint=f'http://127.0.0.1:{self.server.server_port}/v1/model',model='fixture-only',apiKeyEnv='WF10_TEST_KEY',maxAttempts=2)


def response(value):
    return dict(id='fixture-response',model='fixture-only',status='completed',usage=dict(input_tokens=11,output_tokens=22),
        output=[dict(type='message',content=[dict(type='output_text',text=json.dumps(value,ensure_ascii=False))])])


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.base=Path(self.temp.name)
        self.root=self.base/'project';init_project(self.root,True)
        self.seed=dict(schemaVersion=1,catalogRef='research-editorial@1',narrative='本地HTTP测试夹具，不是真实模型生成',ledger=dict(claims=[]),slides=[
            dict(slideId='fixture-section',layoutId='section',headline='验证阶段恢复',label='WF10 LOCAL FIXTURE',footer='本地测试数据',objective='验证接口接线',speakerNotes='这是测试夹具。',durationSeconds=20,claimIds=[],
                 slots=dict(chapter=dict(type='text',text='01'),scope=dict(type='text',text='保留模型输出，复用已完成阶段。')))],assetTasks=[])
        write_json(self.base/'seed.json',self.seed)
        self.env=patch.dict(os.environ,{'WF10_TEST_KEY':'fixture-secret'});self.env.start();self.addCleanup(self.env.stop)

    def test_provider_retry_usage_and_secret_redaction(self):
        with FixtureServer([(429,dict(error='retry fixture-secret')),(200,response(dict(ok=True)))]) as server:
            out=self.base/'call';self.assertEqual(generate(server.config(),'Return JSON',{},dict(type='object'),out),dict(ok=True))
            self.assertEqual(len(server.requests),2);self.assertFalse(server.requests[0]['store'])
            self.assertEqual(server.client_headers[0],dict(userAgent='pptflow/1.2',accept='text/event-stream'))
            self.assertEqual(read_json(out/'usage.json')['usage']['output_tokens'],22)
            self.assertEqual(read_json(out/'attempt-01/attempt.json')['errorKind'],'transient_http')
            self.assertNotIn('fixture-secret',''.join(p.read_text(encoding='utf-8') for p in out.rglob('*') if p.is_file()))

    def test_incomplete_output_not_retried_and_chat_supported(self):
        raw=response({});raw['status']='incomplete'
        with FixtureServer([(200,raw)]) as server:
            with self.assertRaisesRegex(ValueError,'incomplete'):generate(server.config(),'JSON',{},dict(type='object'),self.base/'bad')
            self.assertEqual(len(server.requests),1);self.assertTrue((self.base/'bad/attempt-01/response.txt').exists())
        chat=dict(id='fixture-chat',choices=[dict(finish_reason='stop',message=dict(content='{"ok":true}'))],usage=dict(prompt_tokens=5,completion_tokens=3))
        with FixtureServer([(200,chat)]) as server:
            self.assertEqual(generate(server.config('chat-completions'),'JSON',{},dict(type='object'),self.base/'chat'),dict(ok=True))
        with FixtureServer([(200,dict(status='completed',output=[None]))]) as server:
            with self.assertRaisesRegex(ValueError,'Invalid provider response structure'):generate(server.config(),'JSON',{},dict(type='object'),self.base/'malformed')
            self.assertEqual(read_json(self.base/'malformed/attempt-01/attempt.json')['status'],'failed')

    def test_model_cannot_self_verify_or_target_missing_objects(self):
        spec=read_json(self.root/'project.json');plan=deepcopy(self.seed)
        plan['ledger']['claims']=[dict(claimId='invented',text='编造的数值',kind='fact',status='verified',reviewNote='模型说已核实')]
        with self.assertRaisesRegex(ValueError,'self-certify'):validate_output('plan',plan,spec,self.seed)
        with self.assertRaisesRegex(ValueError,'unknown block'):validate_output('materials',dict(topics=[dict(title='x',summary='y',blockIds=['unknown'])]),spec)
        with self.assertRaisesRegex(ValueError,'unknown object'):validate_output('revise',dict(baseRevision=spec['deck']['revision'],operations=[dict(slideId='missing',elementId='missing',op='setText',value='x')]),spec)

    def test_actual_build_resume_reuses_model_plan_and_checks_frozen_input(self):
        with FixtureServer([(200,response(self.seed))]) as server:
            write_json(self.base/'provider.json',server.config());write_json(self.base/'pipeline.json',dict(provider='provider.json',seedPlan='seed.json',instruction='按既有模板制作一页本地验证稿',stopAfter='audit'))
            with patch('pptflow.pipeline.service.render_project',side_effect=ValueError('fixture Office unavailable')):
                first=run_pipeline(self.root,runtime(),self.base/'pipeline.json')
            self.assertEqual(first['status'],'failed');state=read_json(first['run']);buildid=state['stages']['build']['result']['buildId']
            self.assertEqual(state['stages']['render']['status'],'failed');self.assertEqual(len(server.requests),1)
            self.assertIsNone(read_json(self.root/'manifest.json')['currentBuild'])
            with patch('pptflow.pipeline.service.render_project',side_effect=ValueError('fixture Office still unavailable')):
                second=run_pipeline(self.root,runtime(),resume=first['runId'])
            self.assertEqual(second['status'],'failed');self.assertEqual(len(server.requests),1)
            again=read_json(second['run']);self.assertEqual(again['stages']['build']['result']['buildId'],buildid)
            self.assertEqual(again['stages']['plan']['reuseCount'],1);self.assertEqual(again['stages']['render']['attempts'],2)
            first_attempt=Path(first['run']).parent/'stages/render/attempt-01/stage.json'
            self.assertEqual(read_json(first_attempt)['status'],'failed');self.assertIn('fixture Office unavailable',read_json(first_attempt)['error'])
            frozen=Path(first['run']).parent/'seed-plan.json';frozen.write_text('{}',encoding='utf-8')
            blocked=run_pipeline(self.root,runtime(),resume=first['runId']);self.assertIn('Frozen run input changed',blocked['error']);self.assertEqual(len(server.requests),1)

    def test_invalid_plan_preserves_project_and_provider_config(self):
        for endpoint in ('http://example.com/v1','https://x/?key=secret','https://name:secret@example.com'):
            with self.assertRaises(ValueError):ProviderConfig(model='x',endpoint=endpoint)
        broken=deepcopy(self.seed);broken['slides'][0]['slots']['scope']['text']='长'*1000
        with FixtureServer([(200,response(broken))]) as server:
            write_json(self.base/'provider.json',server.config());write_json(self.base/'pipeline.json',dict(provider='provider.json',seedPlan='seed.json',instruction='非法超容量',stopAfter='plan'))
            before=sha256(self.root/'project.json');result=run_pipeline(self.root,runtime(),self.base/'pipeline.json')
            self.assertEqual(result['status'],'failed');self.assertEqual(before,sha256(self.root/'project.json'));self.assertEqual(read_json(self.root/'manifest.json')['builds'],[])
            self.assertTrue(list((Path(result['run']).parent/'stages/model').rglob('response.txt')))


if __name__=='__main__':unittest.main()
