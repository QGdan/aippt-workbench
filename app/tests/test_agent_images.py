"""Separate image credentials, scoped placement and no-duplicate image recovery."""
import base64
from io import BytesIO
import json
import os
from pathlib import Path
from urllib.error import HTTPError
from unittest.mock import patch
import zipfile
from copy import deepcopy

from PIL import Image
from test_agent_goal import GoalFixture,choice
from test_agent_skills import invoke
from pptflow.agent.goal import ExportDecision,ImageDecision
from pptflow.agent.skills import ExportSkillDecision,ImageSkillDecision,SkillRuntime,load_bundle
from pptflow.agent.inspection import task_trace
from pptflow.providers.images import decode_image
from pptflow.revision import revise_project
from pptflow.runtime import read_json,write_json,sha256
from pptflow.settings import ImageModelSession


def png_response(color='teal',format='PNG'):
    file=BytesIO();Image.new('RGB',(80,60),color).save(file,format=format)
    return json.dumps(dict(data=[dict(b64_json=base64.b64encode(file.getvalue()).decode())],usage={'output_tokens':10})),200,'image-fixture'


class PageImages(GoalFixture):
    def setUp(self):
        super().setUp()
        env=patch.dict(os.environ,{'PPTFLOW_TEST_IMAGE_KEY':''});env.start();self.addCleanup(env.stop)

    def bench(self,key='image-secret'):
        bench=super().bench();bench.image_model=ImageModelSession(bench.store)
        if not bench.image_model.config.model:
            bench.image_model.connect(json.dumps(dict(enabled=True,model='image-fixture',endpoint='https://fixture.test/v1/images/generations',apiKeyEnv='PPTFLOW_TEST_IMAGE_KEY')))
        if key:bench.image_model.connect(json.dumps(dict(key=key)))
        return bench

    def image_action(self,*,workflow=False,**values):
        args=dict(slideId='cover',elementId='illustration',prompt='用一张抽象插图说明协作，不含文字或数据。',boxPt=dict(x=620,y=20,w=280,h=110))
        args.update(values)
        return invoke('visual','deck-image@1','generate_image',**args) if workflow else choice('generate_image',**args)

    def complete_image(self,bench,**values):
        build=invoke('deliver','deck-deliver@1','build_preview') if values.get('workflow') else choice('build_preview')
        with self.send([self.image_action(**values),build,choice('finish',summary='插图已放置，PPTX 与预览已更新。')]):
            self.submit(bench,**({'workflowRef':'presentation@4'} if values.get('workflow') else {}));result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        return result

    def test_add_registers_native_image_and_preserves_text_data_and_other_pages(self):
        bench=self.bench();before=read_json(self.root/'project.json')
        other=deepcopy(before['deck']['slides'][0]);other.update(slideId='untouched',headline='不应修改的其他页面')
        before['deck']['slides'].append(other);write_json(self.root/'project.json',before)
        with patch('pptflow.providers.images.send_image',return_value=png_response()) as send:
            result=self.complete_image(bench,workflow=True)
        self.assertEqual(send.call_count,1)
        self.assertEqual(send.call_args.args[1]['n'],1)
        spec=read_json(self.root/'project.json')
        self.assertEqual(spec['deck']['slides'][0]['elements'][:-1],before['deck']['slides'][0]['elements'])
        self.assertEqual(spec['datasets'],before['datasets']);self.assertEqual(spec['ledger'],before['ledger'])
        self.assertEqual(spec['deck']['slides'][1],before['deck']['slides'][1])
        self.assertEqual(spec['deck']['revision'],before['deck']['revision']+1)
        asset=spec['assetManifest']['assets'][-1];self.assertIn('AI generated',asset['provenance'])
        trace=task_trace(bench.store,self.root,result['id']);self.assertEqual(trace['actions'][0]['image']['elementId'],'illustration')
        file,digest=bench.generated_image(result['id'],'turn-01');self.assertEqual(sha256(file),digest)
        with zipfile.ZipFile(self.root/'builds'/result['result']['buildId']/'deck.pptx') as z:
            self.assertTrue(any(name.startswith('ppt/media/') for name in z.namelist()))
        for path in (self.root/'agent-runs'/result['id']).rglob('*'):
            if path.is_file():self.assertNotIn(b'image-secret',path.read_bytes())

    def test_replace_preserves_geometry_and_previous_image_artifact(self):
        bench=self.bench()
        with patch('pptflow.providers.images.send_image',return_value=png_response()):first=self.complete_image(bench)
        before=read_json(self.root/'project.json');old=before['deck']['slides'][0]['elements'][-1]
        first_file,_=bench.generated_image(first['id'],'turn-01');first_hash=sha256(first_file)
        with patch('pptflow.providers.images.send_image',return_value=png_response('gold')):
            self.complete_image(bench,boxPt=None)
        after=read_json(self.root/'project.json')['deck']['slides'][0]['elements'][-1]
        self.assertEqual(after['boxPt'],old['boxPt']);self.assertEqual(after['fit'],old['fit'])
        self.assertNotEqual(after['assetRef'],old['assetRef']);self.assertEqual(sha256(first_file),first_hash)

    def test_invalid_target_or_outside_canvas_is_rejected_before_image_request(self):
        bench=self.bench();before=sha256(self.root/'project.json')
        for arguments in [dict(elementId='headline',boxPt=None),dict(boxPt=dict(x=950,y=0,w=100,h=100))]:
            with patch('pptflow.providers.images.send_image',side_effect=AssertionError('must validate before billing')):
                with self.send([self.image_action(**arguments),choice('ask_user',question='请调整插图位置。')]):
                    self.submit(bench);result=self.wait(bench)
            self.assertEqual(result['status'],'waiting_input',result)
            self.assertEqual(sha256(self.root/'project.json'),before)

    def test_authentication_uses_image_settings_and_does_not_fail_main_model(self):
        bench=self.bench()
        failure=HTTPError('https://fixture.test/v1/images/generations',401,'unauthorized',{},BytesIO(b'image-secret'))
        with patch('pptflow.providers.images.send_image',side_effect=failure):
            with self.send([self.image_action()]):
                job=self.submit(bench);waiting=self.wait(bench)
        self.assertEqual(waiting['status'],'waiting_credentials',waiting)
        self.assertEqual(waiting['error']['providerRole'],'image')
        self.assertNotEqual(self.model.status()['check']['status'],'failed')
        bench.image_model.connect(json.dumps(dict(key='new-image-secret')))
        with patch('pptflow.providers.images.send_image',return_value=png_response()):
            with self.send([choice('build_preview'),choice('finish',summary='恢复原图模型后完成。')]):
                bench.resume_task(job['id']);result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        for file in (self.root/'ai-runs'/job['id']).rglob('*'):
            if file.is_file():
                self.assertNotIn(b'image-secret',file.read_bytes());self.assertNotIn(b'new-image-secret',file.read_bytes())

    def test_unknown_timeout_does_not_resend_on_resume(self):
        bench=self.bench();before=sha256(self.root/'project.json')
        with patch('pptflow.providers.images.send_image',side_effect=TimeoutError('fixture timeout')) as sender:
            with self.send([self.image_action()]):
                job=self.submit(bench);self.assertEqual(self.wait(bench)['status'],'failed')
            bench.resume_task(job['id']);result=self.wait(bench)
        self.assertEqual(sender.call_count,1)
        self.assertEqual(result['error']['code'],'outcome_unknown',result)
        self.assertEqual(sha256(self.root/'project.json'),before)

    def test_saved_image_response_survives_restart_without_image_credentials(self):
        bench=self.bench()
        with patch('pptflow.providers.images.send_image',return_value=png_response()):
            with patch('pptflow.providers.images.decode_image',side_effect=RuntimeError('stopped after response saved')):
                with self.send([self.image_action()]):
                    job=self.submit(bench);self.assertEqual(self.wait(bench)['status'],'failed')
        restarted=self.bench(key=None)
        with patch('pptflow.providers.images.send_image',side_effect=AssertionError('must reuse saved image response')):
            with self.send([choice('build_preview'),choice('finish',summary='复用了已生成图片。')]):
                restarted.resume_task(job['id']);result=self.wait(restarted)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(len(read_json(self.root/'project.json')['assetManifest']['assets']),1)

    def test_published_image_recovery_does_not_publish_or_generate_twice(self):
        bench=self.bench()
        def stop(*args,**kwargs):
            revise_project(*args,**kwargs);raise RuntimeError('stopped after image publication')
        with patch('pptflow.providers.images.send_image',return_value=png_response()):
            with patch('pptflow.agent.images.revise_project',side_effect=stop):
                with self.send([self.image_action()]):
                    job=self.submit(bench);self.assertEqual(self.wait(bench)['status'],'failed')
        revision=read_json(self.root/'project.json')['deck']['revision'];restarted=self.bench(key=None)
        with patch('pptflow.providers.images.send_image',side_effect=AssertionError('must not generate twice')):
            with patch('pptflow.agent.images.revise_project',side_effect=AssertionError('must not publish twice')):
                with self.send([choice('build_preview'),choice('finish',summary='已恢复并编译。')]):
                    restarted.resume_task(job['id']);result=self.wait(restarted)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(read_json(self.root/'project.json')['deck']['revision'],revision)

    def test_manual_edit_during_generation_is_kept_and_candidate_not_published(self):
        bench=self.bench()
        def edited(*args):
            spec=read_json(self.root/'project.json');spec['brief']['purpose']='生成期间的人工编辑';write_json(self.root/'project.json',spec)
            return png_response()
        with patch('pptflow.providers.images.send_image',side_effect=edited):
            with self.send([self.image_action()]):self.submit(bench);result=self.wait(bench)
        self.assertEqual(result['status'],'needs_reconcile',result)
        spec=read_json(self.root/'project.json');self.assertEqual(spec['brief']['purpose'],'生成期间的人工编辑')
        self.assertEqual(spec['assetManifest']['assets'],[])

    def test_legacy_tools_reject_generation_and_webp_is_normalized(self):
        action=self.image_action()
        with self.assertRaises(ValueError):ExportDecision.model_validate(action)
        with self.assertRaises(ValueError):ExportSkillDecision.model_validate(self.image_action(workflow=True))
        ImageDecision.model_validate(action);ImageSkillDecision.model_validate(self.image_action(workflow=True))
        with self.assertRaises(ValueError):SkillRuntime(load_bundle('presentation@3')).resolve(self.image_action(workflow=True)['action'],'improve')
        output=decode_image(png_response(format='WEBP')[0],self.base)
        self.assertEqual(Path(output['file']).suffix,'.png')
        with self.assertRaises(ValueError):decode_image(json.dumps(dict(data=[dict(url='https://example.test/image.png')])),self.base)
        truncated=BytesIO();Image.new('RGB',(80,60),'teal').save(truncated,format='JPEG')
        binary=truncated.getvalue();binary=binary[:binary.index(b'\xff\xda')+16]
        with self.assertRaises(OSError):decode_image(json.dumps(dict(data=[dict(b64_json=base64.b64encode(binary).decode())])),self.base)
