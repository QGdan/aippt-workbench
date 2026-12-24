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
    def renderer(self,*,overflow=False,busy=False,tight=False,color='white'):
        original=compiler.run
        def run(args,**kw):
            if not any(str(a).endswith('render-office.ps1') for a in args):return original(args,**kw)
            dest=Path(args[args.index('-OutputDir')+1]);dest.mkdir(parents=True)
            if busy:
                write_json(dest/'office-result.json',dict(status='failed',error='Existing PowerPoint session; no session was changed.'))
                raise subprocess.CalledProcessError(2,args,stderr='fixture user session busy')
            source=Path(args[args.index('-InputPptx')+1]);spec=read_json(source.parent/'project.json')
            (dest/'deck.pdf').write_bytes(b'%PDF-1.7\nfixture; real COM is verified separately\n%%EOF')
            for i in range(1,len(spec['deck']['slides'])+1):Image.new('RGB',(1600,900),color).save(dest/f'slide-{i:03}.png')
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

    def test_published_layout_capacity_is_preserved_by_codex_checks(self):
        from contextlib import ExitStack
        from unittest.mock import Mock
        from pptflow.agent.codex_driver import run_codex
        from pptflow.agent.codex_tools import CheckInput, PptTools
        from pptflow.agent.goal import GoalRequest
        from pptflow.agent.tools import ToolContext
        from pptflow.contracts import load_project

        # The real package and deterministic checks run; only the external Office
        # renderer and the Codex process/server are replaced by local fixtures.
        spec = read_json(self.root/'project.json')
        spec['deck']['slides'][0].update(layoutId='text-cover', headline='AB')
        write_json(self.root/'project.json', spec)
        bench = self.bench()
        request = GoalRequest(mode='improve', goal='Check the existing cover')
        for limit, expected, detector in [(1, 'codex_needs_repair', 'failed'), (2, 'goal_completed', 'passed')]:
            with self.subTest(limit=limit), ExitStack() as stack:
                job = {'id': 'layout-' + str(limit)}
                folder = self.root/'ai-runs'/job['id']/'codex'
                layouts = read_json(self.root/'layouts.json')
                layouts['layouts']['text-cover']['slots']['headline']['capacity']['maxChars'] = limit
                metadata = dict(layouts=layouts, config=self.config,
                    model=dict(model='fixture', protocol='chat-completions'),
                    skillBundle=dict(workflow=dict(revision=25), skills=[]))
                spec = load_project(self.root).model_dump(mode='json')
                ctx = ToolContext(bench, job, 'codex', folder, request, spec['brief'], spec, metadata, None, lambda _:None)
                tools = PptTools(ctx)
                stack.enter_context(patch.object(bench, '_step', side_effect=lambda job,name,title,fn,files,mutates:fn()))
                with self.renderer():
                    published = tools.publish(None)
                report = published['quality']
                self.assertEqual({c['name']:c['status'] for c in report['checks']
                    if c['name'] in ('layout_capacity', 'office', 'build_structure')},
                    dict(layout_capacity=detector, office='passed', build_structure='passed'))
                self.assertEqual([i['code'] for i in report['issues']], ['layout_capacity'] if limit == 1 else [])
                stack.enter_context(patch.object(bench.store, 'update'))
                stack.enter_context(patch('pptflow.agent.codex_driver.ThreadingHTTPServer', return_value=Mock(server_port=12345)))
                stack.enter_context(patch('pptflow.agent.codex_driver.Thread'))
                stack.enter_context(patch('pptflow.agent.codex_driver.launch_arguments', return_value=['fixture']))
                launch = stack.enter_context(patch('pptflow.agent.codex_driver.subprocess.Popen',
                    return_value=SimpleNamespace(returncode=0, poll=lambda:0)))
                result = run_codex(bench, job, request, metadata, None)
                self.assertEqual(result['status'], expected)
                self.assertEqual(result['quality'], report)
                self.assertEqual(result['buildId'], published['buildId'])
                self.assertEqual(read_json(folder/'driver-result.json')['quality'], report)
                checked = tools.check(CheckInput())
                self.assertTrue(checked.pop('publicationCurrent')['current'])
                self.assertEqual(checked, report)
                launch.assert_called_once()

    def test_saved_draft_preflight_binds_the_original_office_batch(self):
        from pptflow.agent.codex_driver import inherited_draft_preflight
        from pptflow.agent.codex_tools import PptTools, effective_page_hash, page_inputs, stable_hash
        from pptflow.agent.goal import GoalRequest
        from pptflow.agent.tools import ToolContext

        # The preflight gets R1 from publish, but the same build already points
        # to R2 by the time the preflight record is written. No model or live Office.
        bench = self.bench()
        job = {'id': 'preflight-batch'}
        folder = self.root/'ai-runs'/job['id']/'codex'
        author = folder/'authoring'
        author.mkdir(parents=True)
        design = {'pages': []}
        write_json(author/'design.json', design)
        pages = [{'slideId': 'cover', 'title': 'Saved cover'}]
        spec = read_json(self.root/'project.json')
        inputs = page_inputs(author, pages, spec, include_notes=True)
        saved = dict(repairSlides=['cover'], baseline=dict(design=stable_hash({}), rows={},
            targets={'cover': effective_page_hash(inputs['pages'][0], include_background=True)},
            templateSource=inputs['templateSource']))
        metadata = dict(skillBundle=dict(workflow=dict(revision=25)), savedDraft=saved,
                        outlineSnapshot={'outline': {'pages': pages}})
        ctx = ToolContext(bench, job, 'codex', folder, GoalRequest(mode='create', goal='Repair cover'),
                          spec['brief'], spec, metadata, None, lambda _: None)
        bid = compiler.build_project(self.root, self.config)['buildId']
        build = self.root/'builds'/bid
        with self.renderer():
            r1 = compiler.render_project(self.root, self.config, bid)['officeReport']
        with self.renderer(color='blue'):
            r2 = compiler.render_project(self.root, self.config, bid)['officeReport']
        h1 = sha256(build/r1)
        self.assertNotEqual(h1, sha256(build/r2))
        first = folder.parent/'first-draft.json'
        receipt = folder/'inherited-preflight.json'
        result = dict(status='exported', buildId=bid, projectToken=sha256(build/'project.json'),
                      officeReport=r1, deliveryProof={'officeReportSha256': h1}, pageInputs=inputs)

        def publish(_):
            write_json(folder/'published.json', result)
            write_json(first, dict(kind='inherited-draft-preflight', runId=job['id'], buildId=bid,
                                   officeReport=str((build/r1).relative_to(self.root))))
            return result

        with patch('pptflow.agent.usage.usage_summary', return_value={'unknownRequests': 0}), \
             patch.object(PptTools, 'publish', side_effect=publish) as calls:
            value = inherited_draft_preflight(ctx, metadata)
            self.assertEqual((value.get('officeReport'), value['officeReportSha256']), (r1, h1))
            self.assertEqual(inherited_draft_preflight(ctx, metadata), value)
            legacy = {k:v for k,v in value.items() if k != 'officeReport'}
            write_json(receipt, legacy)
            self.assertEqual(inherited_draft_preflight(ctx, metadata), legacy)
            self.assertEqual(read_json(receipt), legacy)
            # Without an immutable locator, a digest-only receipt can recover
            # exactly one matching render, never choose between identical copies.
            first.unlink()
            self.assertEqual(inherited_draft_preflight(ctx, metadata), legacy)
            duplicate = build/'render'/'duplicate'/'office-result.json'
            duplicate.parent.mkdir()
            duplicate.write_bytes((build/r1).read_bytes())
            with self.assertRaises(ValueError):
                inherited_draft_preflight(ctx, metadata)
            for wrong in (None, str(Path('render')/'missing'/'office-result.json'), r2):
                write_json(receipt, {**value, 'officeReport': wrong})
                with self.assertRaises(ValueError):
                    inherited_draft_preflight(ctx, metadata)
            write_json(receipt, value)
            (build/r1).write_bytes((build/r2).read_bytes())
            with self.assertRaises(ValueError):
                inherited_draft_preflight(ctx, metadata)
            calls.assert_called_once()

    def test_published_batch_stays_bound_for_view_check_diff_and_finish(self):
        from contextlib import ExitStack
        from unittest.mock import Mock
        from pptflow.agent.codex_driver import run_codex
        from pptflow.agent.codex_tools import CheckInput, PptTools, ViewInput
        from pptflow.agent.goal import GoalRequest
        from pptflow.agent.tools import ToolContext

        # Build a real one-page PPTX. R1 blocks delivery; R2 for the SAME file
        # passes. A newer, never-published build must not become the diff target.
        bench = self.bench()
        job = {'id': 'batch'}
        folder = self.root/'ai-runs'/job['id']/'codex'
        request = GoalRequest(mode='improve', goal='Inspect the published page')
        spec = read_json(self.root/'project.json')
        metadata = dict(layouts=read_json(self.root/'layouts.json'), config=self.config,
            model=dict(model='fixture', protocol='chat-completions'),
            skillBundle=dict(workflow=dict(revision=25), skills=[]))
        ctx = ToolContext(bench, job, 'codex', folder, request, spec['brief'], spec, metadata, None, lambda _:None)
        tools = PptTools(ctx)
        self.assertFalse(tools.check(CheckInput())['publicationCurrent']['current'])
        with patch.object(bench, '_step', side_effect=lambda job,name,title,fn,files,mutates:fn()), self.renderer(overflow=True):
            published = tools.publish(None)
        bid = published['buildId']
        dest = self.root/'builds'/bid
        r1 = dest/published['officeReport']
        self.assertEqual(published['quality']['issues'][0]['code'], 'office_text_overflow')
        with self.renderer(color='blue'):
            r2 = compiler.render_project(self.root, self.config, bid)
            later = compiler.build_project(self.root, self.config)['buildId']
            compiler.render_project(self.root, self.config, later)
        self.assertNotEqual(r1, dest/r2['officeReport'])
        self.assertNotEqual(later, bid)
        download, digest = bench.artifact(bid, 'slide-001.png', r1.parent.name)
        self.assertEqual((download, digest), (r1.parent/'slide-001.png', sha256(r1.parent/'slide-001.png')))
        view = tools.view(ViewInput(slideId='cover'))
        with self.subTest('published view'):
            self.assertEqual((self.root/view['imageFile'], view['sha256']), (download, digest))
        checked = tools.check(CheckInput(beforeBuildId=later))
        self.assertTrue(checked.pop('publicationCurrent')['current'])
        comparison = checked.pop('comparison')
        with self.subTest('published quality'):
            self.assertEqual(checked, published['quality'])
        with self.subTest('published comparison'):
            self.assertEqual(comparison['afterBuildId'], bid)
            self.assertEqual(comparison['pageImages']['changedPages'], [1])
        with ExitStack() as stack:
            stack.enter_context(patch.object(bench.store, 'update'))
            stack.enter_context(patch('pptflow.agent.codex_driver.ThreadingHTTPServer', return_value=Mock(server_port=12345)))
            stack.enter_context(patch('pptflow.agent.codex_driver.Thread'))
            stack.enter_context(patch('pptflow.agent.codex_driver.launch_arguments', return_value=['fixture']))
            stack.enter_context(patch('pptflow.agent.codex_driver.subprocess.Popen',
                return_value=SimpleNamespace(returncode=0, poll=lambda:0)))
            result = run_codex(bench, job, request, metadata, None)
        with self.subTest('published final'):
            self.assertEqual(result['status'], 'codex_needs_repair')
            self.assertEqual(result['quality'], published['quality'])
            self.assertEqual(result['officeReport'], published['officeReport'])
        # A later edit makes the publication historical, without changing its page identity/QA.
        editable = read_json(self.root/'project.json')
        editable['deck']['slides'][0]['slideId'] = 'new-cover-id'
        write_json(self.root/'project.json', editable)
        historical = tools.view(ViewInput(slideId='cover'))
        self.assertFalse(historical['publicationCurrent']['current'])
        self.assertEqual(self.root/historical['imageFile'], download)
        frozen_check = tools.check(CheckInput())
        self.assertFalse(frozen_check.pop('publicationCurrent')['current'])
        self.assertEqual(frozen_check, published['quality'])
        write_json(self.root/'project.json', spec)
        # An intact R2 may not rescue a receipt with missing or swapped evidence.
        for bad in (None, r2['officeReport']):
            invalid = dict(published, officeReport=bad)
            write_json(folder/'published.json', invalid)
            for read, args in [(tools.check, CheckInput()), (tools.view, ViewInput(slideId='cover'))]:
                with self.subTest(bad=bad, reader=read.__name__), self.assertRaises(ValueError):
                    read(args)
        # No task publication is different: explicit draft/current behavior stays available.
        (folder/'published.json').unlink()
        draft = tools.view(ViewInput(slideId='cover'))
        self.assertEqual((draft['buildId'], draft['publicationCurrent']['status']), (later, 'unpublished'))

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
