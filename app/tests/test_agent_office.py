"""Office export orchestration with real PPTX and explicit local renderer fixtures."""
from hashlib import sha256 as hash_bytes
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import json
import subprocess

from PIL import Image
from test_agent_goal import GoalFixture, choice
from test_agent_skills import invoke
from pptflow import compiler
from pptflow.agent.goal import Decision,InspectionDecision,ExportDecision
from pptflow.agent.skills import InspectionSkillDecision,ExportSkillDecision,SkillRuntime,load_bundle
from pptflow.agent.models import TaskFollowup
from pptflow.agent.quality import inspect_export,minor_unwrapped_overrun
from pptflow.agent.inspection import task_trace
from pptflow.audit import inspect_office
from pptflow.runtime import read_json,write_json,sha256


class OfficeExport(GoalFixture):
    def renderer(self,*,overflow=False,busy=False,tight=False):
        original=compiler.run
        def run(args,**kw):
            if not any(str(a).endswith('render-office.ps1') for a in args):return original(args,**kw)
            dest=Path(args[args.index('-OutputDir')+1]);dest.mkdir(parents=True)
            if busy:
                write_json(dest/'office-result.json',dict(status='failed',error='Existing PowerPoint session; no session was changed.'))
                raise subprocess.CalledProcessError(2,args,stderr='fixture user session busy')
            source=Path(args[args.index('-InputPptx')+1]);spec=read_json(source.parent/'project.json')
            (dest/'deck.pdf').write_bytes(b'%PDF-1.7\nfixture; real COM is verified separately\n%%EOF')
            for i in range(1,len(spec['deck']['slides'])+1):Image.new('RGB',(1600,900),'white').save(dest/f'slide-{i:03}.png')
            report=dict(status='completed',renderer='explicit local test fixture',version='fixture',build='fixture',
                sourceSha256=sha256(source),sourceUnchanged=True,slideCount=len(spec['deck']['slides']),edits=[],svgObjects=[],textBounds=[])
            if overflow:report['textBounds']=[dict(slide=1,name='headline',frame=[0,0,100,50],bound=[0,0,150,50])]
            if tight:report['textBounds']=[dict(slide=1,name='headline',coordinateSpace='slide',wordWrap=0,fontSize=20,frame=[10,10,100,50],bound=[10,10,104,45])]
            report['artifacts']=[dict(file=p.name,sha256=sha256(p)) for p in dest.iterdir()]
            write_json(dest/'office-result.json',report)
            return SimpleNamespace(stdout='local renderer fixture',stderr='')
        return patch('pptflow.compiler.run',side_effect=run)

    def test_pdf_requirement_blocks_false_finish_and_reuses_current_build(self):
        bench=self.bench();seen=[]
        with self.renderer() as rendered:
            with self.send([choice('build_preview'),choice('finish',summary='尚未导出 PDF 的完成声明'),
                            choice('render_office'),choice('finish',summary='同版 PPTX 与 PDF 已生成。')],seen):
                self.submit(bench,output='pptx_pdf');result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(seen[2]['history'][1]['observation']['status'],'blocked')
        self.assertEqual(seen[0]['requestedOutput'],'pptx_pdf')
        self.assertEqual(len(read_json(self.root/'manifest.json')['builds']),1)
        self.assertTrue(result['result']['officeReport'])
        self.assertTrue(result['result']['qualityCurrent'])
        trace=task_trace(bench.store,self.root,result['id'])
        self.assertEqual(trace['actions'][2]['status'],'completed')
        render_id=Path(result['result']['officeReport']).parent.name
        file,expected=bench.artifact(result['result']['buildId'],'deck.pdf',render_id)
        self.assertEqual(sha256(file),expected)
        with self.assertRaises(ValueError):bench.artifact(result['result']['buildId'],'deck.pdf','../bad')

    def test_skill_export_prepares_files_and_reuses_valid_office_evidence(self):
        bench=self.bench();seen=[]
        with self.renderer() as calls:
            for _ in range(2):
                with self.send([invoke('export','deck-export@1','render_office'),choice('finish',summary='已导出同版文件。')],seen):
                    self.submit(bench,workflowRef='presentation@3',output='pptx_pdf');result=self.wait(bench)
                    self.assertEqual(result['status'],'completed',result)
        office_calls=[c for c in calls.call_args_list if any(str(a).endswith('render-office.ps1') for a in c.args[0])]
        self.assertEqual(len(office_calls),1)
        self.assertEqual(len(read_json(self.root/'manifest.json')['builds']),1)
        self.assertFalse(read_json(self.root/'manifest.json').get('currentBuild'))
        dest=self.root/'builds'/result['result']['buildId']
        self.assertFalse((dest/'visual-review.json').exists());self.assertFalse((dest/'review.json').exists())

    def test_completed_office_result_recovers_before_manifest_or_step_receipt(self):
        bench=self.bench();original=compiler.write_json
        def interrupted(path,value):
            if Path(path).name=='build.json' and value.get('status')=='rendered':raise OSError('stopped after Office saved results')
            return original(path,value)
        with self.renderer():
            with patch('pptflow.compiler.write_json',side_effect=interrupted):
                with self.send([choice('render_office')]):
                    job=self.submit(bench,output='pptx_pdf');self.assertEqual(self.wait(bench)['status'],'failed')
        restarted=self.bench()
        with patch('pptflow.compiler.run',side_effect=AssertionError('saved Office results must not be regenerated')):
            with self.send([choice('finish',summary='已恢复导出记录，没有重复启动 Office。')]):
                restarted.resume_task(job['id']);result=self.wait(restarted)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(len(read_json(self.root/'manifest.json')['builds']),1)

    def test_busy_user_session_waits_and_resumes_without_rebuilding(self):
        bench=self.bench()
        with self.renderer(busy=True):
            with self.send([choice('render_office')]):
                job=self.submit(bench,output='pptx_pdf');waiting=self.wait(bench)
        self.assertEqual(waiting['status'],'waiting_environment',waiting)
        with self.renderer():
            with self.send([choice('finish',summary='环境空闲后已继续导出。')]):
                bench.resume_task(job['id']);result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(len(read_json(self.root/'manifest.json')['builds']),1)

    def test_modifying_and_rebuilding_after_export_requires_final_pdf(self):
        bench=self.bench();seen=[]
        with self.renderer():
            with self.send([choice('render_office'),choice('revise_slide',slideId='cover',instruction='精简标题'),self.patch_value(),
                            choice('build_preview'),choice('finish',summary='旧 PDF 不应代表新稿'),choice('render_office'),
                            choice('finish',summary='已更新最终 PDF。')],seen):
                self.submit(bench,output='pptx_pdf');result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(seen[5]['history'][3]['observation']['status'],'blocked')
        first=seen[1]['history'][0]['observation']
        self.assertNotEqual(first['buildId'],result['result']['buildId'])
        file,_=bench.artifact(first['buildId'],'deck.pdf',Path(first['officeReport']).parent.name)
        self.assertTrue(file.is_file())

    def test_office_overflow_is_located_and_tampered_evidence_is_rejected(self):
        bench=self.bench()
        with self.renderer(overflow=True):
            with self.send([choice('render_office'),choice('finish',summary='不应忽略溢出'),choice('ask_user',question='这页需要保留哪些内容？')]):
                self.submit(bench,output='pptx_pdf');result=self.wait(bench)
        self.assertEqual(result['status'],'waiting_input',result)
        trace=task_trace(bench.store,self.root,result['id']);issue=trace['actions'][0]['quality']['issues'][0]
        self.assertEqual((issue['code'],issue['slideId'],issue['elementId']),('office_text_overflow','cover','headline'))
        self.assertEqual(trace['actions'][1]['status'],'blocked')
        build_id=trace['actions'][0]['buildId'];dest=self.root/'builds'/build_id
        report,_,_=inspect_office(dest);(report.parent/'deck.pdf').write_bytes(b'%PDF-tampered')
        with self.assertRaisesRegex(ValueError,'artifact hash'):inspect_office(dest)
        self.assertEqual(inspect_export(self.root,build_id)['issues'][0]['code'],'office_integrity')

    def test_minor_nonwrapping_width_is_retained_without_blocking_delivery(self):
        bench=self.bench()
        with self.renderer(tight=True):
            with self.send([choice('render_office'),choice('finish',summary='已导出，轻微文本框测量提示已保留。')]):
                self.submit(bench,output='pptx_pdf');result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        quality=result['result']['quality']
        self.assertEqual(quality['status'],'passed')
        self.assertEqual(quality['issues'][0]['severity'],'warning')
        text=dict(coordinateSpace='slide',wordWrap=0,fontSize=20,frame=[10,10,100,50],bound=[10,10,104,45])
        canvas=dict(widthPt=960,heightPt=540)
        self.assertTrue(minor_unwrapped_overrun({**text,'wordWrap':-1,'lineCount':1},canvas))
        self.assertFalse(minor_unwrapped_overrun({**text,'wordWrap':-1,'lineCount':2},canvas))
        for change in (dict(wordWrap=-1),dict(wordWrap=None),dict(coordinateSpace='cell-local-size-only'),
                       dict(bound=[10,10,120,45]),dict(bound=[10,10,104,54]),dict(frame=[858,10,100,50],bound=[858,10,104,45])):
            self.assertFalse(minor_unwrapped_overrun({**text,**change},canvas),change)

    def test_old_toolsets_and_frozen_skills_do_not_gain_export_permission(self):
        for cls in (Decision,InspectionDecision):
            with self.assertRaises(ValueError):cls.model_validate(choice('render_office'))
        with self.assertRaises(ValueError):InspectionSkillDecision.model_validate(invoke('export','deck-export@1','render_office'))
        ExportDecision.model_validate(choice('render_office'))
        ExportSkillDecision.model_validate(invoke('export','deck-export@1','render_office'))
        with self.assertRaises(ValueError):SkillRuntime(load_bundle('presentation@2')).resolve(invoke('export','deck-export@1','render_office')['action'],'improve')

    def test_external_edit_during_office_is_preserved_without_adopting_its_token(self):
        bench=self.bench();token=sha256(self.root/'project.json');original=compiler.write_json
        def edit_during_publish(path,value):
            if Path(path).name=='build.json' and value.get('status')=='rendered':
                spec=read_json(self.root/'project.json');spec['brief']['purpose']='Office 期间的人工修改'
                original(self.root/'project.json',spec)
            return original(path,value)
        with self.renderer():
            with patch('pptflow.compiler.write_json',side_effect=edit_during_publish):
                with self.send([choice('render_office')]):
                    self.submit(bench,output='pptx_pdf');result=self.wait(bench)
        self.assertEqual(result['status'],'needs_reconcile',result)
        self.assertEqual(result['expectedToken'],token)
        self.assertEqual(read_json(self.root/'project.json')['brief']['purpose'],'Office 期间的人工修改')

    def test_default_followup_fingerprint_matches_previous_protocol(self):
        bench=self.bench()
        with self.send([choice('build_preview'),choice('finish',summary='第一轮已完成。')]):
            self.submit(bench);parent=self.wait(bench)
        request=TaskFollowup(revision=parent['revision'],projectToken=sha256(self.root/'project.json'),instruction='继续完善标题')
        old=request.model_dump(mode='json')
        for name in ('output','visualReview'):old.pop(name)
        expected=hash_bytes(json.dumps(['followup-v1',parent['id'],old],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
        with patch.object(bench,'_launch') as launch:bench.followup_task(parent['id'],request,'old-client-retry')
        launch.call_args.args[1].close()
        self.assertEqual(bench.store.find_request(self.root,'old-client-retry')[1],expected)
