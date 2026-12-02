"""Targeted fault injection, not a claim about model visual quality."""
import json
from io import BytesIO
from urllib.error import HTTPError
from unittest.mock import patch
from PIL import Image
from test_agent_goal import GoalFixture,choice
from pptflow.runtime import read_json,write_json,sha256
from pptflow.design_library import resources
from pptflow.layouts import LayoutCatalog
from pptflow.contracts import ThemeSpec
from pptflow.planning.pages import native_page
from pptflow.agent.production import studio_enabled


class VisualStudio(GoalFixture):
    def test_production_is_a_workflow_choice(self):
        self.assertFalse(studio_enabled(dict(skillBundle=dict(workflow=dict(workflowId='custom',revision=20)))))
        self.assertTrue(studio_enabled(dict(skillBundle=dict(workflow=dict(workflowId='custom',revision=1,productionProfile='visual-studio')))))

    def test_freeform_becomes_a_saved_editable_layout_without_chrome_collision(self):
        theme,catalog=resources();value=dict(slides=[dict(slideId='branch',layoutId='freeform',slots=dict(body=dict(type='native',background='dark',elements=[dict(id='first',type='shape',shape='chevron',fill='accent',boxPt=dict(x=50,y=220,w=120,h=80)),dict(id='caption',type='text',text='条件分支',style='whiteBody',boxPt=dict(x=220,y=220,w=400,h=60))])))])
        result=native_page(value,catalog,theme)
        self.assertEqual(value['slides'][0]['layoutId'],'authored_branch');self.assertFalse(value['slides'][0]['slots'])
        self.assertEqual(result['layout']['elements'][0]['type'],'shape')
        self.assertEqual(result['layout']['slots']['headline']['defaults']['style'],'whiteTitle')
        LayoutCatalog.model_validate(catalog)

    def test_library_has_valid_native_recipes_and_distinct_roles(self):
        for style in ('cobalt','clay','forest'):
            theme,catalog=resources(style);ThemeSpec.model_validate(theme);value=LayoutCatalog.model_validate(catalog)
            self.assertEqual(len(value.layouts),14)
            self.assertNotEqual(theme['colors']['accent'],theme['colors']['gold'])
            self.assertEqual(value.layouts['cover-signal'].background,'dark')
            self.assertEqual(value.layouts['comparison'].role,'comparison')

    def test_visual_edit_survives_restart_and_only_failed_review_is_repeated(self):
        bench=self.bench();before=read_json(self.root/'project.json');seen=[]
        def rendered(ctx,action):
            built=ctx.bench.build_task(ctx.job,ctx.name+':fixture-build',ctx.metadata['config']);ctx.bench.preview_task(built['buildId'],ctx.metadata['config'])
            folder=self.root/'builds'/built['buildId'];images=folder/'fixture-render';images.mkdir(exist_ok=True)
            Image.new('RGB',(160,90),'white').save(images/'slide-001.png');write_json(images/'office-result.json',dict(status='completed'))
            return dict(buildId=built['buildId'],projectToken=sha256(self.root/'project.json'),officeReport='fixture-render/office-result.json',quality=dict(issues=[]))
        invoke=choice('invoke_skill',stageId='deliver',skillRef='ppt-publish-export@3',action=dict(tool='build_preview'))
        edit=dict(summary='将提示与标题左边缘对齐',issues=[dict(elementId='hint',severity='warning',problem='提示位置偏移',fix='向右移动')],operations=[dict(slideId='cover',elementId='hint',op='setBox',value=dict(x=70))])
        failure=HTTPError(self.model.connection[0].endpoint,524,'timeout',{},BytesIO(b'{}'))
        def sender(outputs):
            values=iter(outputs)
            def send(config,payload,key,timeout):
                content=payload['messages'][1]['content'];context=json.loads(content if isinstance(content,str) else content[0]['text'])['context'];seen.append(context)
                value=next(values)
                if isinstance(value,Exception):raise value
                return json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content=json.dumps(value)))])),200,'fixture'
            return patch('pptflow.providers.text.send_model',side_effect=send)
        from copy import deepcopy
        invalid=deepcopy(edit);invalid['operations'][0]['value']['x']=9999
        with patch('pptflow.agent.polish.render_office',side_effect=rendered):
            with sender([invoke,invalid,edit,failure]):
                job=self.submit(bench,workflowRef='presentation@10',automatic=True);self.assertEqual(self.wait(bench)['status'],'failed')
            edited=read_json(self.root/'project.json');self.assertEqual(edited['deck']['revision'],before['deck']['revision']+1)
            restarted=self.bench()
            with sender([dict(summary='位置已修复，无新遮挡',issues=[],operations=[]),choice('finish',summary='已精修并复查')]) as send:
                with patch('pptflow.agent.polish.POLISH_SYSTEM','Updated instructions for future unsent requests. JSON only.'):
                    restarted.resume_task(job['id']);result=self.wait(restarted)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(send.call_count,2)
        self.assertEqual(read_json(self.root/'project.json')['deck']['revision'],edited['deck']['revision'])
        self.assertEqual(result['result']['polishStatus'],'polished');self.assertEqual(result['result']['repairedPages'],1)
        report=read_json(self.root/result['result']['polishReport']);self.assertEqual(report['reviewedPages'],1);self.assertEqual(report['reviews']['cover']['round'],2)
        from pptflow.agent.inspection import task_trace
        self.assertEqual(task_trace(restarted.store,self.root,job['id'])['polishTotals']['repairedPages'],1)
