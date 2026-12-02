"""Focused checks for the final workbench execution and delivery boundaries."""
import json
from unittest.mock import patch
from test_agent_goal import GoalFixture,choice
from pptflow.agent.models import TaskExtend,TaskControl
from pptflow.agent.usage import usage_summary
from pptflow.agent.collaboration import changed_fields,protected_changes,protect
from pptflow.agent.delivery import run_summary
from pptflow.agent.mutation import commit_project
from pptflow.runtime import read_json,sha256


class FinalExecution(GoalFixture):
    def test_visual_report_binds_render_and_reuses_saved_opinion(self):
        from PIL import Image
        from pptflow.agent.capabilities import record_capability
        from pptflow.agent.tools import ToolContext,ReviewSlide
        from pptflow.agent.goal import GoalRequest
        from pptflow.agent.vision import review_slide
        from pptflow.runtime import write_json
        bench=self.bench()
        with patch.object(bench,'_launch') as launch:job=self.submit(bench)
        lease=launch.call_args.args[1]
        try:
            metadata,_=bench.store.request(self.root,job['id'])
            record_capability(bench.store,metadata['model'],'visionInput',True,'local test')
            folder=self.root/'builds/unit-build';render=folder/'render/unit-render';render.mkdir(parents=True)
            image=render/'slide-001.png';Image.new('RGB',(100,60),'white').save(image)
            write_json(render/'office-result.json',dict(artifacts=[dict(file=image.name,sha256=sha256(image))]))
            exported=dict(status='exported',buildId='unit-build',projectToken=sha256(self.root/'project.json'),officeReport='render/unit-render/office-result.json',quality=dict(status='passed'))
            spec=read_json(self.root/'project.json')
            ctx=ToolContext(bench,job,'turn-01',self.root/'ai-runs'/job['id']/'turn-01',GoalRequest(goal='检查封面'),spec['brief'],spec,metadata,None,lambda p:None)
            def model(*args,**kwargs):
                self.assertTrue(kwargs['images'][0].startswith('data:image/png;base64,'))
                value=dict(summary='版面清晰',issues=[]);write_json(args[4]/'output.json',value);return value
            with patch('pptflow.agent.vision.render_office',return_value=exported),patch('pptflow.agent.vision.generate',side_effect=model) as send:
                first=review_slide(ctx,ReviewSlide(tool='review_slide',slideId='cover'))
                second=review_slide(ctx,ReviewSlide(tool='review_slide',slideId='cover'))
            self.assertEqual(first['status'],'visually_reviewed')
            self.assertEqual(first,second)
            self.assertEqual(first['vision']['imageSha256'],sha256(image))
            self.assertFalse(first['vision']['humanReviewed'])
            self.assertEqual(send.call_count,1)
        finally:
            lease.close();bench.store.update(self.root,job['id'],status='cancelled')

    def fifth_round(self,bench):
        parent=None
        for number in range(1,6):
            with self.send([choice('build_preview'),choice('finish',summary='当前稿已编译')]):
                if parent is None:self.submit(bench)
                else:bench.followup_task(parent['id'],dict(revision=parent['revision'],projectToken=sha256(self.root/'project.json'),instruction='保留蓝色主题并编译'),f'memory-round-{number}')
                parent=self.wait(bench)
                self.assertEqual(parent['status'],'completed',parent)
        return parent

    def test_source_linked_memory_is_saved_and_reused(self):
        bench=self.bench();parent=self.fifth_round(bench);seen=[]
        outputs=[dict(items=[dict(requirement='保留蓝色主题',sourceRounds=[2,5])]),choice('build_preview'),choice('finish',summary='记忆后的当前稿已编译')]
        with self.send(outputs,seen):
            job=bench.followup_task(parent['id'],dict(revision=parent['revision'],projectToken=sha256(self.root/'project.json'),instruction='沿用此前主题'), 'memory-sixth')
            done=self.wait(bench)
        self.assertEqual(done['status'],'completed',done)
        memory=bench.store.step(self.root,job['id'],'memory')
        self.assertEqual(memory['items'][0]['sourceRounds'],[2,5])
        self.assertEqual(seen[1]['projectMemory'],memory)
        with patch('pptflow.agent.memory.generate',side_effect=AssertionError('must reuse saved memory')):
            metadata,_=bench.store.request(self.root,job['id'])
            from pptflow.agent.memory import summarize
            self.assertEqual(summarize(bench,job,metadata,lambda p:None),memory)

    def test_memory_cannot_reference_nonexistent_round(self):
        bench=self.bench();parent=self.fifth_round(bench)
        with self.send([dict(items=[dict(requirement='无效来源',sourceRounds=[999])])]):
            bench.followup_task(parent['id'],dict(revision=parent['revision'],projectToken=sha256(self.root/'project.json'),instruction='沿用此前主题'),'bad-memory')
            failed=self.wait(bench)
        self.assertEqual(failed['status'],'failed')
        self.assertIn('来源轮次',failed['message'])

    def transport(self,outputs):
        values=iter(outputs)
        def send(*args):
            return json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content=json.dumps(next(values))))],
                usage=dict(prompt_tokens=10,completion_tokens=3,total_tokens=13))),200,'unit-attempt'
        return patch('pptflow.providers.text._send_model',side_effect=send)

    def test_nested_model_request_limit_stops_before_network_and_can_extend(self):
        bench=self.bench();initial=sha256(self.root/'project.json')
        with self.transport([choice('revise_slide',slideId='cover',instruction='精简标题')]) as send:
            self.submit(bench,maxTurns=3,maxModelRequests=1);stopped=self.wait(bench)
        self.assertEqual(stopped['result']['status'],'request_limit',stopped)
        self.assertEqual(send.call_count,1)
        self.assertEqual(sha256(self.root/'project.json'),initial)
        self.assertEqual(usage_summary(bench.store,stopped['id'])['requests'],1)
        with self.transport([self.patch_value(),choice('build_preview'),choice('finish',summary='交付完成')]) as send:
            bench.resume_task(stopped['id'],TaskExtend(action='extend',revision=stopped['revision']))
            done=self.wait(bench)
        self.assertEqual(done['status'],'completed',done)
        self.assertEqual(send.call_count,3)
        summary=run_summary(bench.store,self.root,done['id'])
        self.assertEqual(summary['usage']['requests'],4)
        self.assertEqual(summary['usage']['returnedUsage']['total_tokens'],52)
        self.assertTrue(all(f['available'] for f in summary['deliverables']))
        file=self.root/'builds'/done['result']['buildId']/'deck.pptx'
        file.write_bytes(b'changed')
        self.assertFalse(run_summary(bench.store,self.root,done['id'])['deliverables'][0]['available'])

    def test_manual_continuation_protects_user_fields_and_keeps_old_task(self):
        bench=self.bench()
        with self.send([choice('ask_user',question='还需什么？')]):
            self.submit(bench);waiting=self.wait(bench)
        paused=bench.control_task(waiting['id'],TaskControl(action='pause',revision=waiting['revision']))
        spec=read_json(self.root/'project.json')
        element=next(e for e in spec['deck']['slides'][0]['elements'] if e['id']=='hint')
        element['text']='保留人工标签'
        commit_project(self.root,sha256(self.root/'project.json'),spec)
        with self.send([choice('revise_slide',slideId='cover',instruction='精简标题'),self.patch_value(),choice('build_preview'),choice('finish',summary='保留人工修改继续完成')]):
            child=bench.rebase_task(paused['id'],dict(revision=paused['revision'],projectToken=sha256(self.root/'project.json')),'manual-continue')
            done=self.wait(bench)
        self.assertEqual(done['status'],'completed',done)
        self.assertNotEqual(child['id'],paused['id'])
        self.assertEqual(done['parentRunId'],paused['id'])
        self.assertEqual(bench.store.get(self.root,paused['id'])['status'],'paused')
        current=read_json(self.root/'project.json')
        self.assertEqual(next(e for e in current['deck']['slides'][0]['elements'] if e['id']=='hint')['text'],'保留人工标签')
        metadata,_=bench.store.request(self.root,done['id'])
        token=protected_changes.set(metadata['manualChanges'])
        try:
            next(e for e in current['deck']['slides'][0]['elements'] if e['id']=='hint')['text']='覆盖人工标签'
            with self.assertRaises(ValueError):protect(current)
        finally:protected_changes.reset(token)

    def test_manual_change_matching_survives_object_reordering(self):
        before={'deck':{'revision':1,'slides':[{'slideId':'a','elements':[{'elementId':'x','text':'old'},{'elementId':'y','text':'keep'}]}]}}
        after={'deck':{'revision':2,'slides':[{'slideId':'a','elements':[{'elementId':'y','text':'keep'},{'elementId':'x','text':'human'}]}]}}
        changes=changed_fields(before,after)
        self.assertEqual(len(changes),1)
        token=protected_changes.set(changes)
        try:
            protect(after)
            with self.assertRaises(ValueError):protect(before)
        finally:protected_changes.reset(token)
