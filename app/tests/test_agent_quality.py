"""Draft inspection reuses real package checks without publishing a formal audit."""
import json
import zipfile
from unittest.mock import patch

from test_agent_goal import GoalFixture, choice
from test_agent_skills import invoke
from pptflow.agent.goal import Decision, InspectionDecision
from pptflow.agent.skills import SkillDecision, InspectionSkillDecision, SkillRuntime, load_bundle
from pptflow.agent.quality import inspect_build, QualityReport
from pptflow.agent.inspection import task_trace
from pptflow.audit import audit_project
from pptflow.compiler import build_project
from pptflow.runtime import APP, init_project, read_json, write_json, sha256


class DraftInspection(GoalFixture):
    def test_native_objects_and_embedded_data_checked_without_publication_or_office(self):
        root=self.base/'native';init_project(root,True)
        built=build_project(root,self.config);dest=root/'builds'/built['buildId']
        before={str(p.relative_to(root)):sha256(p) for p in root.rglob('*') if p.is_file()}
        report=inspect_build(root)
        QualityReport.model_validate(report)
        self.assertEqual(report['status'],'passed',report)
        self.assertTrue(report['package']['charts'])
        self.assertEqual(report['package']['counts']['connector'],2)
        self.assertTrue(all(c['status']=='not_run' for c in report['checks'] if c['name'] in ('office','visual','facts')))
        self.assertEqual(before,{str(p.relative_to(root)):sha256(p) for p in root.rglob('*') if p.is_file()})
        self.assertFalse((dest/'review.json').exists())
        self.assertNotEqual(audit_project(root,built['buildId'])['status'],'passed')

    def test_capacity_locates_page_and_element_and_does_not_change_content(self):
        spec=read_json(self.root/'project.json');slide=spec['deck']['slides'][0]
        slide.update(headline='长标题'*100,layoutId='text-cover')
        write_json(self.root/'project.json',spec);before=sha256(self.root/'project.json')
        catalog=read_json(self.root/'layouts.json')
        report=inspect_build(self.root,catalog)
        issue=next(i for i in report['issues'] if i['code']=='layout_capacity')
        self.assertEqual((issue['slideId'],issue['elementId'],issue['suggestedAction']),(slide['slideId'],'headline','revise_slide'))
        self.assertEqual(sha256(self.root/'project.json'),before)

    def test_missing_stale_and_tampered_builds_return_specific_rebuild_observations(self):
        self.assertEqual(inspect_build(self.root)['issues'][0]['code'],'build_missing')
        built=build_project(self.root,self.config);dest=self.root/'builds'/built['buildId']
        spec=read_json(self.root/'project.json');spec['brief']['purpose']='新的人工要求'
        write_json(self.root/'project.json',spec)
        self.assertEqual(inspect_build(self.root)['issues'][0]['code'],'build_stale')
        (dest/'deck.pptx').write_bytes(b'broken')
        report=inspect_build(self.root)
        self.assertEqual(report['issues'][0]['code'],'build_integrity')
        self.assertEqual(report['issues'][0]['suggestedAction'],'build_preview')

    def test_package_mismatch_is_located_even_when_container_hash_matches(self):
        built=build_project(self.root,self.config);dest=self.root/'builds'/built['buildId'];file=dest/'deck.pptx'
        with zipfile.ZipFile(file) as z:parts={name:z.read(name) for name in z.namelist()}
        from lxml import etree as E
        xml=E.fromstring(parts['ppt/slides/slide1.xml'])
        from pptflow.compiler import NS
        node=next(n for n in xml.findall('.//p:cNvPr',NS) if n.get('name')=='headline')
        text=node.getparent().getparent().find('.//a:t',NS);text.text='Unexpected native text'
        parts['ppt/slides/slide1.xml']=E.tostring(xml)
        with zipfile.ZipFile(file,'w') as z:
            for name,value in parts.items():z.writestr(name,value)
        manifest=read_json(dest/'build.json');manifest['outputSha256']=sha256(file);write_json(dest/'build.json',manifest)
        issue=inspect_build(self.root)['issues'][0]
        self.assertEqual((issue['slideId'],issue['elementId']),('cover','headline'))
        self.assertIn('native text mismatch',issue['message'])

    def test_skill_driver_inspects_then_builds_and_rechecks_with_saved_report(self):
        bench=self.bench();seen=[]
        with self.send([invoke('check','deck-inspect@1','inspect_build'),invoke('deliver','deck-deliver@1','build_preview'),
                        invoke('check','deck-inspect@1','inspect_build'),choice('finish',summary='文件结构已检查，视觉仍待查看。')],seen) as send:
            self.submit(bench,workflowRef='presentation@2');result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(send.call_count,4)
        self.assertEqual(seen[1]['history'][0]['observation']['quality']['issues'][0]['code'],'build_missing')
        self.assertTrue(result['result']['qualityCurrent'])
        trace=task_trace(bench.store,self.root,result['id'])
        self.assertEqual(trace['actions'][0]['status'],'attention')
        self.assertEqual(trace['actions'][2]['status'],'completed')
        report=self.root/'ai-runs'/result['id']/'turn-03/inspection/report.json'
        self.assertEqual(read_json(report),result['result']['quality'])

    def test_inspected_current_failure_blocks_false_finish_and_rebuild_can_recheck(self):
        bench=self.bench();original=bench.preview_task;count=0;seen=[]
        def corrupt_once(build_id,config):
            nonlocal count
            result=original(build_id,config);count+=1
            if count==1:
                file=self.root/'builds'/build_id/'deck.pptx';file.write_bytes(file.read_bytes()+b'changed')
            return result
        with patch.object(bench,'preview_task',side_effect=corrupt_once):
            with self.send([choice('build_preview'),choice('inspect_build'),choice('finish',summary='错误的完成声明'),
                            choice('build_preview'),choice('inspect_build'),choice('finish',summary='重建并复检完成。')],seen):
                self.submit(bench);result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(seen[3]['history'][2]['observation']['status'],'blocked')
        self.assertEqual(result['result']['quality']['status'],'passed')

    def test_restart_reuses_inspection_and_old_decision_schemas_remain_available(self):
        with self.assertRaises(ValueError):Decision.model_validate(choice('inspect_build'))
        with self.assertRaises(ValueError):SkillDecision.model_validate(invoke('check','deck-inspect@1','inspect_build'))
        InspectionDecision.model_validate(choice('inspect_build'))
        InspectionSkillDecision.model_validate(invoke('check','deck-inspect@1','inspect_build'))
        runtime=SkillRuntime(load_bundle('presentation@2'))
        self.assertEqual(runtime.resolve(invoke('check','deck-inspect@1','inspect_build')['action'],'improve').tool,'inspect_build')
        with self.assertRaises(ValueError):SkillRuntime(load_bundle('presentation@1')).resolve(invoke('check','deck-inspect@1','inspect_build')['action'],'improve')
        bench=self.bench()
        with self.send([choice('inspect_build'),choice('build_preview')]):
            with patch('pptflow.agent.workbench.build_project',side_effect=RuntimeError('stopped before build')):
                job=self.submit(bench);self.assertEqual(self.wait(bench)['status'],'failed')
        restarted=self.bench()
        with self.send([choice('finish',summary='恢复后构建已完成，旧检查需要更新。')]):
            with patch('pptflow.agent.quality.inspect_build',side_effect=AssertionError('saved check must not rerun')):
                restarted.resume_task(job['id']);result=self.wait(restarted)
        self.assertEqual(result['status'],'completed',result)
        self.assertFalse(result['result']['qualityCurrent'])
