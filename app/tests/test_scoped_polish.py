"""Scope and recovery checks use model fixtures, not visual acceptance claims."""
import json
from copy import deepcopy
from unittest.mock import patch
from PIL import Image
from test_agent_goal import GoalFixture,choice
from pptflow.agent.goal import GoalRequest
from pptflow.runtime import read_json,write_json,sha256
from pptflow.planning.footnotes import compact_footer


class Footnotes(GoalFixture):
    def test_dedup_keeps_source_and_actual_limitations(self):
        text=compact_footer('初稿 | 项目材料未独立核验；仅供演示，不代表临床效果',['草稿 · 资料待核对','推断：仅供演示，不代表临床效果'])
        self.assertEqual(text,'项目材料未独立核验 · 推断：仅供演示，不代表临床效果')
        self.assertIn('初稿',compact_footer('初稿 | 2026统计结果'))
        self.assertEqual(compact_footer('草稿 · 资料待核对',['草稿 · 资料待核对']),'资料待核对')

    def test_scope_rejects_creation_duplicates_and_unknown_pages(self):
        for values in [dict(mode='create',reviewSlides=['cover']),dict(reviewSlides=['cover','cover'])]:
            with self.assertRaises(ValueError):GoalRequest(goal='精修',**values)
        with self.assertRaisesRegex(ValueError,'页面不存在'):self.submit(self.bench(),workflowRef='presentation@11',reviewSlides=['unknown'])

    def test_only_selected_page_is_reviewed_and_changed(self):
        spec=read_json(self.root/'project.json');second=deepcopy(spec['deck']['slides'][0]);second.update(slideId='second',headline='第二页');spec['deck']['slides'].append(second);write_json(self.root/'project.json',spec)
        before=deepcopy(spec['deck']['slides'][0]);bench=self.bench();seen=[]
        def rendered(ctx,action):
            built=ctx.bench.build_task(ctx.job,ctx.name+':fixture-build',ctx.metadata['config']);ctx.bench.preview_task(built['buildId'],ctx.metadata['config']);folder=self.root/'builds'/built['buildId'];images=folder/'fixture-render';images.mkdir(exist_ok=True)
            for index in range(1,3):Image.new('RGB',(160,90),'white').save(images/f'slide-{index:03d}.png')
            write_json(images/'office-result.json',dict(status='completed'));return dict(buildId=built['buildId'],projectToken=sha256(self.root/'project.json'),officeReport='fixture-render/office-result.json',quality=dict(issues=[]))
        def invoke(stage,skill,tool,**values):return choice('invoke_skill',stageId=stage,skillRef=skill,action=dict(tool=tool,**values))
        outputs=iter([invoke('refine','ppt-local-refine@3','revise_slide',slideId='cover',instruction='不应修改此页'),invoke('polish','ppt-polish@2','build_preview'),dict(summary='强化本页标题层级',issues=[dict(elementId='headline',severity='suggestion',problem='标题不够突出',fix='使用强调色')],operations=[dict(slideId='second',elementId='headline',op='setStyle',value=dict(color='accent'))]),dict(summary='本页强调已完成',issues=[],operations=[]),choice('finish',summary='选定页已精修')])
        def send(config,payload,key,timeout):
            text=payload['messages'][1]['content'];context=json.loads(text if isinstance(text,str) else text[0]['text'])['context'];seen.append(context);value=next(outputs);return json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content=json.dumps(value)))])),200,'fixture'
        with patch('pptflow.agent.polish.render_office',side_effect=rendered),patch('pptflow.providers.text.send_model',side_effect=send):
            self.submit(bench,workflowRef='presentation@11',automatic=True,reviewSlides=['second']);result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result);self.assertEqual(result['result']['selectedSlideId'],'second')
        # Compact decision contexts no longer promise history at a fixed call index.
        self.assertEqual([c['page']['slideId'] for c in seen if 'renderer' in c],['second','second'])
        self.assertEqual(read_json(self.root/'project.json')['deck']['slides'][0],before)
        report=read_json(self.root/result['result']['polishReport']);self.assertEqual(report['reviewedPages'],1);self.assertEqual(report['deckPages'],2)
