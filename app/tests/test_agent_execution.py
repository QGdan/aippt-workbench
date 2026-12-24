"""Exercise publication, process interruption and durable workbench recovery."""
from copy import deepcopy
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import time
import unittest
from io import BytesIO
from urllib.error import HTTPError
from unittest.mock import patch

from pptflow.runtime import APP, init_project, read_json, write_json, write_bytes, sha256
from pptflow.agent.mutation import project_lock, commit_project, ProjectConflict
from pptflow.agent.store import TaskStore
from pptflow.workbench import Workbench, ModelSession
from pptflow.providers.text import generate, ProviderOutcomeUnknown, ProviderFailure
from pptflow.contracts import load_project
from pptflow.settings import ImageModelSession, Appearance


class DurableExecution(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name)
        self.root=self.base/'project'
        init_project(self.root,True)
        self.config={'agentStateDir':str(self.base/'state'),'node':'node','powershell':'pwsh','fontFamily':'Microsoft YaHei','python':sys.executable}
        self.spec=load_project(self.root).model_dump(mode='json')

    def bench(self,model=None):
        return Workbench(self.root,self.config,None,model)

    def wait(self,bench):
        deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            value=bench.job
            if value['status']!='running':
                # The worker's finally block releases the OS lease after this state change.
                time.sleep(.05)
                return value
            time.sleep(.02)
        self.fail('Task did not finish')

    def request_patch(self):
        page=self.spec['deck']['slides'][0]
        text=next(e for e in page['elements'] if e['type']=='text')
        return dict(baseRevision=self.spec['deck']['revision'],operations=[
            dict(slideId=page['slideId'],elementId=text['id'],op='setText',value='持久化修订验证')])

    def test_patch_build_failure_resumes_without_publishing_twice(self):
        bench=self.bench()
        data=json.dumps(self.request_patch()).encode()
        token=sha256(self.root/'project.json')
        with patch('pptflow.agent.workbench.build_project',side_effect=ValueError('fixture build failure')):
            job=bench.submit('patch',token,data,'','','','stable-request')
            failed=self.wait(bench)
        self.assertEqual(failed['status'],'failed')
        published=read_json(self.root/'project.json')['deck']['revision']
        self.assertEqual(published,self.spec['deck']['revision']+1)
        replay=bench.submit('patch',token,data,'','','','stable-request')
        self.assertEqual(replay['id'],job['id'])
        with self.assertRaises(ProjectConflict):
            bench.submit('patch',token,b'{}','','','','stable-request')
        restarted=self.bench()
        with patch('pptflow.agent.workbench.revise_project',side_effect=AssertionError('must not republish')):
            restarted.resume_task(job['id'])
            completed=self.wait(restarted)
        self.assertEqual(completed['status'],'completed',completed)
        self.assertEqual(read_json(self.root/'project.json')['deck']['revision'],published)
        build=self.root/'builds'/completed['result']['buildId']
        self.assertTrue((build/'deck.pptx').is_file())
        self.assertTrue((build/'preview/index.html').is_file())
        self.assertEqual(self.bench().job['id'],job['id'])
        events=bench.store.events(self.root,job['id'])
        self.assertEqual([e['seq'] for e in events],list(range(1,len(events)+1)))

    def test_real_process_exit_after_project_replace_is_reconciled(self):
        script='''
import os,sys
from pathlib import Path
from pptflow import runtime
from pptflow.agent.mutation import commit_project
r=Path(sys.argv[1]);old=runtime.sha256(r/'project.json');candidate=runtime.read_json(r/'project.json')
candidate['deck']['revision']+=1
original=runtime.write_bytes
def crash(path,data):
    original(path,data)
    if Path(path)==r/'project.json':os._exit(77)
runtime.write_bytes=crash
commit_project(r,old,candidate,{'claims.json':{'fixture':'published'}},update_manifest=True)
'''
        result=subprocess.run([sys.executable,'-B','-X','utf8','-c',script,str(self.root)],capture_output=True,timeout=15)
        self.assertEqual(result.returncode,77,result.stderr)
        self.assertFalse((self.root/'claims.json').exists())
        with project_lock(self.root):
            pass
        self.assertEqual(read_json(self.root/'manifest.json')['lastRevision'],self.spec['deck']['revision']+1)
        self.assertEqual(read_json(self.root/'claims.json'),{'fixture':'published'})
        intents=list((self.root/'.pptflow/commits').glob('*/intent.json'))
        self.assertEqual(len(intents),1)
        self.assertEqual(read_json(intents[0])['status'],'committed')

    def test_cross_process_writer_is_excluded(self):
        script='''
import sys
from pptflow.agent.mutation import project_lock,ProjectConflict
try:
    with project_lock(sys.argv[1]):pass
except ProjectConflict:sys.exit(19)
'''
        with project_lock(self.root):
            result=subprocess.run([sys.executable,'-B','-c',script,str(self.root)],capture_output=True,timeout=10)
        self.assertEqual(result.returncode,19,result.stderr)

    def test_stale_candidate_and_recovery_preserve_external_edit(self):
        token=sha256(self.root/'project.json')
        old=deepcopy(self.spec)
        newer=deepcopy(self.spec);newer['deck']['revision']+=1
        commit_project(self.root,token,newer)
        with self.assertRaises(ProjectConflict):
            commit_project(self.root,token,old)
        self.assertEqual(read_json(self.root/'project.json'),newer)

    def test_dead_worker_is_interrupted_but_live_worker_is_not(self):
        bench=self.bench()
        token=sha256(self.root/'project.json')
        with patch.object(bench,'_launch') as launch:
            job=bench.submit('build',token,b'{}','','','')
        lease=launch.call_args.args[1]
        try:
            self.assertEqual(self.bench().job['status'],'running')
        finally:
            lease.close()
        restarted=self.bench()
        self.assertEqual(restarted.job['status'],'interrupted')
        candidate=read_json(self.root/'project.json');candidate['brief']['purpose']='人工新内容'
        write_json(self.root/'project.json',candidate)
        with self.assertRaises(ProjectConflict):
            restarted.resume_task(job['id'])
        self.assertEqual(restarted.job['status'],'needs_reconcile')
        self.assertEqual(read_json(self.root/'project.json')['brief']['purpose'],'人工新内容')

    def test_proposal_survives_restart_and_applies_without_model_key(self):
        provider=self.base/'provider.json'
        cfg=dict(model='fixture',protocol='chat-completions',endpoint='https://example.test/v1/chat/completions',apiKeyEnv='')
        write_json(provider,cfg)
        session=ModelSession(provider)
        session.connection=(session.connection[0],'fixture-secret')
        bench=self.bench(session)
        page=self.spec['deck']['slides'][0]
        canvas=self.spec['deck']['canvas']
        request=dict(slideId=page['slideId'],region=dict(x=0,y=0,w=canvas['widthPt'],h=canvas['heightPt']),instruction='精简标题')
        body=json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content=json.dumps(self.request_patch())))]))
        with patch('pptflow.providers.text.send_model',return_value=(body,200,'fixture')) as send:
            bench.submit('ai-revise',sha256(self.root/'project.json'),json.dumps(request).encode(),'','','')
            self.assertEqual(self.wait(bench)['status'],'completed',bench.job)
            self.assertEqual(send.call_count,1)
        restarted=self.bench()
        proposal=restarted.proposal
        self.assertEqual(proposal['region'],request['region'])
        for path in (self.base/'state').glob('*'):
            if path.is_file():self.assertNotIn(b'fixture-secret',path.read_bytes())
        with patch('pptflow.providers.text.send_model',side_effect=AssertionError('no new model call')):
            restarted.submit('ai-apply',sha256(self.root/'project.json'),json.dumps({'id':proposal['id']}).encode(),'','','')
            self.assertEqual(self.wait(restarted)['status'],'completed',restarted.job)
        self.assertIsNone(restarted.proposal)

    def test_timeout_waits_for_explicit_resume_and_saved_response_is_reused(self):
        dest=self.base/'model'
        cfg=dict(model='fixture',protocol='chat-completions',endpoint='https://example.test/v1/chat/completions',apiKeyEnv='')
        with patch('pptflow.providers.text.send_model',side_effect=TimeoutError()) as send:
            with self.assertRaises(ProviderFailure):generate(cfg,'JSON',{}, {},dest,resume=True)
            self.assertEqual(send.call_count,1)
        body=json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content='{"ok":true}'))]))
        with patch('pptflow.providers.text.send_model',return_value=(body,200,'resumed')) as send:
            self.assertEqual(generate(cfg,'JSON',{}, {},dest,resume=True),{'ok':True})
            self.assertEqual(send.call_count,1)
        with patch('pptflow.providers.text.send_model',side_effect=AssertionError('must not resend')):
            self.assertEqual(generate(cfg,'JSON',{}, {},dest,resume=True),{'ok':True})

    def test_model_result_does_not_adopt_a_concurrent_manual_edit(self):
        provider=self.base/'provider.json'
        write_json(provider,dict(model='fixture',protocol='chat-completions',endpoint='https://example.test/v1/chat/completions',apiKeyEnv=''))
        bench=self.bench(ModelSession(provider))
        bench.model.connect(json.dumps(dict(key="fixture-only")))
        page=self.spec['deck']['slides'][0];canvas=self.spec['deck']['canvas']
        request=dict(slideId=page['slideId'],region=dict(x=0,y=0,w=canvas['widthPt'],h=canvas['heightPt']),instruction='精简标题')
        def concurrent(*args):
            candidate=deepcopy(self.spec);candidate['brief']['purpose']='保留人工修改'
            commit_project(self.root,sha256(self.root/'project.json'),candidate)
            return json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content=json.dumps(self.request_patch())))])),200,'fixture'
        with patch('pptflow.providers.text.send_model',side_effect=concurrent):
            bench.submit('ai-revise',sha256(self.root/'project.json'),json.dumps(request).encode(),'','','')
            self.assertEqual(self.wait(bench)['status'],'needs_reconcile')
        self.assertEqual(read_json(self.root/'project.json')['brief']['purpose'],'保留人工修改')
        self.assertIsNone(bench.proposal)

    def test_recorded_auth_failure_can_resume_with_a_new_key(self):
        dest=self.base/'auth-model'
        cfg=dict(model='fixture',protocol='chat-completions',endpoint='https://example.test/v1/chat/completions',apiKeyEnv='')
        error=HTTPError(cfg['endpoint'],401,'denied',{},BytesIO(b'{"error":"invalid key"}'))
        with patch('pptflow.providers.text.send_model',side_effect=error):
            with self.assertRaises(ProviderFailure):generate(cfg,'JSON',{}, {},dest,api_key='old-secret',resume=True)
        body=json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content='{"ok":true}'))]))
        with patch('pptflow.providers.text.send_model',return_value=(body,200,'retry')) as send:
            self.assertEqual(generate(cfg,'JSON',{}, {},dest,api_key='new-secret',resume=True),{'ok':True})
            self.assertEqual(send.call_args.args[2],'new-secret')
        self.assertEqual(read_json(dest/'attempt-01/attempt.json')['httpStatus'],401)
        self.assertEqual(read_json(dest/'attempt-02/attempt.json')['status'],'completed')

    def test_known_http_failure_respects_backoff_and_can_explicitly_resume(self):
        dest=self.base/'retry-model'
        cfg=dict(model='fixture',protocol='chat-completions',endpoint='https://example.test/v1/chat/completions',apiKeyEnv='',maxAttempts=2)
        failure=HTTPError(cfg['endpoint'],502,'bad gateway',{},BytesIO(b'{"retry_after":60}'))
        with patch('pptflow.providers.text.time.time',return_value=100):
            with patch('pptflow.providers.text.send_model',side_effect=failure) as send:
                with self.assertRaises(ProviderFailure) as initial:generate(cfg,'JSON',{}, {},dest,api_key='retry-secret',resume=True)
        self.assertEqual(send.call_count,1)
        self.assertEqual(initial.exception.details()['retryAt'],160)
        self.assertEqual(read_json(dest/'attempt-01/attempt.json')['retryAt'],160)
        with patch('pptflow.providers.text.time.time',return_value=120):
            with patch('pptflow.providers.text.send_model',side_effect=AssertionError('backoff must not send')):
                with self.assertRaises(ProviderFailure) as caught:generate(cfg,'JSON',{}, {},dest,api_key='retry-secret',resume=True)
        self.assertEqual(caught.exception.code,'retry_later')
        self.assertEqual(caught.exception.details()['retryAt'],160)
        body=json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content='{"ok":true}'))]))
        with patch('pptflow.providers.text.time.time',return_value=161):
            with patch('pptflow.providers.text.send_model',return_value=(body,200,'retry')):
                self.assertEqual(generate(cfg,'JSON',{}, {},dest,api_key='retry-secret',resume=True),{'ok':True})
        self.assertEqual(read_json(dest/'attempt-02/attempt.json')['status'],'completed')

    def test_separate_settings_persist_without_model_keys(self):
        store=TaskStore(self.base/'state')
        session=ModelSession(dict(model='old',endpoint='https://example.test/v1/responses',apiKeyEnv=''),on_change=lambda config:store.setting('mainModel',config))
        session.connect(json.dumps(dict(model='new',key='main-secret')))
        images=ImageModelSession(store)
        images.connect(json.dumps(dict(model='image-fixture',enabled=True,key='image-secret',endpoint='https://example.test/v1/images/generations')))
        store.setting('appearance',Appearance(theme='dark',accent='teal').model_dump(mode='json'))
        self.assertTrue(images.status()['ready'])
        restarted=TaskStore(self.base/'state')
        self.assertEqual(restarted.setting('mainModel')['model'],'new')
        self.assertEqual(restarted.setting('appearance')['theme'],'dark')
        self.assertFalse(ImageModelSession(restarted).status()['ready'])
        self.assertEqual(ImageModelSession(restarted).status()['model'],'image-fixture')
        for path in (self.base/'state').glob('*'):
            if path.is_file():
                self.assertNotIn(b'main-secret',path.read_bytes())
                self.assertNotIn(b'image-secret',path.read_bytes())

    @unittest.skipUnless(os.name == 'nt', 'Windows file sharing semantics')
    def test_atomic_publish_retries_a_real_windows_reader(self):
        target=self.base/'shared.json';target.write_bytes(b'old')
        held=target.open('rb')
        self.addCleanup(held.close)
        replace=Path.replace
        failures=[]
        def release_reader(source,destination):
            try:
                return replace(source,destination)
            except PermissionError as exc:
                failures.append(exc.winerror)
                held.close()
                raise
        with patch.object(Path,'replace',release_reader):
            write_bytes(target,b'new')
        self.assertEqual(len(failures),1)
        self.assertEqual(target.read_bytes(),b'new')
        self.assertEqual(list(self.base.glob('shared.json.*.tmp')),[])

    def test_atomic_publish_stops_retrying_and_preserves_previous_file(self):
        target=self.base/'denied.json';target.write_bytes(b'old')
        denied=PermissionError('fixture target remains occupied');denied.winerror=5
        with patch.object(Path,'replace',side_effect=denied) as replace:
            with patch('pptflow.runtime.time.sleep'):
                with self.assertRaises(PermissionError):write_bytes(target,b'new')
        self.assertEqual(replace.call_count,4)
        self.assertEqual(target.read_bytes(),b'old')
        self.assertEqual(list(self.base.glob('denied.json.*.tmp')),[])

    def test_request_tampering_and_cross_project_access_are_rejected(self):
        bench=self.bench()
        with patch.object(bench,'_launch') as launch:
            job=bench.submit('build',sha256(self.root/'project.json'),b'{}','','','')
        launch.call_args.args[1].close()
        other=self.base/'other';init_project(other,True)
        with self.assertRaises(ValueError):bench.store.get(other,job['id'])
        path=bench.store.folder(self.root,job['id'])/'request.json'
        value=read_json(path);value['config']['node']='changed';write_json(path,value)
        with self.assertRaises(ProjectConflict):bench.store.request(self.root,job['id'])


if __name__=='__main__':
    unittest.main()
