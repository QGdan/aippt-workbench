import json,tempfile,threading,unittest
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pptflow.providers.text import generate,ProviderFailure,saved_retryable_failure
from pptflow.runtime import read_json


class StreamingTransport(unittest.TestCase):
    def test_native_tool_call_fragments_and_cache_usage_survive_streaming(self):
        from pptflow.providers.text import send_model,ProviderConfig
        first=dict(choices=[dict(index=0,delta=dict(tool_calls=[dict(index=0,id='call_one',type='function',function=dict(name='echo_code',arguments='{"code":'))]),finish_reason=None)])
        second=dict(choices=[dict(index=0,delta=dict(tool_calls=[dict(index=0,function=dict(arguments='"1234"}'))]),finish_reason='tool_calls')])
        usage=dict(prompt_tokens=4096,prompt_tokens_details=dict(cached_tokens=3072))
        config,_=self.serve([[first,second,dict(choices=[],usage=usage),'[DONE]']])
        body,_,_=send_model(ProviderConfig.model_validate(config),dict(stream=True),None,10)
        raw=json.loads(body);message=raw['choices'][0]['message']
        self.assertIsNone(message['content'])
        self.assertEqual(message['tool_calls'][0],dict(id='call_one',type='function',function=dict(name='echo_code',arguments='{"code":"1234"}')))
        self.assertEqual(raw['usage'],usage)

    def test_sse_queue_rejection_is_classified_as_known_quota(self):
        config,_=self.serve([[dict(error=dict(code='gateway_concurrency_limit',type='rate_limit_error',message='queue full'))]])
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ProviderFailure) as failed:generate(config,'JSON',{}, {},Path(temp),resume=True)
            self.assertEqual(failed.exception.http_status,429)
            self.assertEqual(read_json(Path(temp)/'attempt-01/attempt.json')['errorKind'],'transient_http')

    def serve(self,events):
        seen=[];values=iter(events)
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                seen.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))));frames=next(values)
                self.send_response(200);self.send_header('Content-Type','text/event-stream');self.end_headers()
                for frame in frames:
                    self.wfile.write(('data: '+(json.dumps(frame,ensure_ascii=False) if isinstance(frame,dict) else frame)+'\n\n').encode());self.wfile.flush()
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start();self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        return dict(protocol='chat-completions',endpoint=f'http://127.0.0.1:{server.server_port}/v1/chat/completions',model='fixture',apiKeyEnv='',maxAttempts=1),seen

    def test_stream_and_usage_are_durable_and_complete_result_is_reused(self):
        def chunk(text,finish=None):return dict(id='one',model='fixture',choices=[dict(index=0,delta=dict(content=text),finish_reason=finish)])
        config,seen=self.serve([[chunk('{"标题":'),chunk('"完成"}', 'stop'),dict(choices=[],usage=dict(completion_tokens=8)),'[DONE]']])
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp);result=generate(config,'Return JSON',{}, {},folder,resume=True)
            self.assertEqual(result,{'标题':'完成'});self.assertTrue(seen[0]['stream'])
            self.assertEqual(read_json(folder/'usage.json')['usage']['completion_tokens'],8)
            self.assertEqual((folder/'attempt-01/partial.txt').read_text(encoding='utf-8'),'{"标题":"完成"}')
            self.assertEqual(generate(config,'Return JSON',{}, {},folder,resume=True),result);self.assertEqual(len(seen),1)

    def test_broken_stream_keeps_partial_and_explicit_resume_sends_only_unfinished_request(self):
        broken=dict(choices=[dict(delta=dict(content='{"ok":'),finish_reason=None)])
        config,seen=self.serve([[broken],[dict(choices=[dict(delta=dict(content='{"ok":true}'),finish_reason='stop')]),'[DONE]']])
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            with self.assertRaisesRegex(ProviderFailure,'连接中断'):generate(config,'Return JSON',{}, {},folder,resume=True)
            self.assertFalse((folder/'output.json').exists());self.assertTrue(saved_retryable_failure(folder))
            self.assertEqual((folder/'attempt-01/partial.txt').read_text(encoding='utf-8'),'{"ok":')
            self.assertEqual(generate(config,'Return JSON',{}, {},folder,resume=True),dict(ok=True));self.assertEqual(len(seen),2)

    def test_responses_stream_uses_completed_event(self):
        output=dict(status='completed',id='response-one',output=[dict(type='message',content=[dict(type='output_text',text='{"ok":true}')])])
        config,_=self.serve([[dict(type='response.output_text.delta',delta='{"ok":true}'),dict(type='response.completed',response=output)]])
        config['protocol']='responses'
        with tempfile.TemporaryDirectory() as temp:self.assertEqual(generate(config,'Return JSON',{}, {},Path(temp),resume=True),dict(ok=True))
