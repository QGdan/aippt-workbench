"""Fault injection: page two times out; restarting must reuse page one."""
import json
from io import BytesIO
from urllib.error import HTTPError
from unittest.mock import patch
from test_agent_goal import GoalFixture,choice
from pptflow.runtime import read_json,sha256
from pptflow.agent.progress import execution_state
from pptflow.planning.pages import page_materials


class PageResume(GoalFixture):
    def test_page_material_budget_includes_locator_and_block_metadata(self):
        blocks=[dict(blockId='b'+str(i),kind='text',text='通用资料片段' if i<200 else '当前关键需求',locator=dict(sourceId='source',paragraph=i,pageIndex=None,region=None)) for i in range(242)]
        documents=page_materials(dict(documents=[dict(sourceId='source',blocks=blocks)]),dict(title='当前关键需求',objective='当前关键需求',bullets=[],sourceIds=['source']))
        self.assertLessEqual(sum(len(d['blocks']) for d in documents),40)
        self.assertLess(len(json.dumps(documents,ensure_ascii=False)),14200)
        self.assertGreaterEqual(int(documents[0]['blocks'][0]['blockId'][1:]),200)

    def test_failed_second_page_resumes_without_regenerating_first(self):
        bench=self.bench();brief=read_json(self.root/'project.json')['brief']
        outline=dict(title='恢复测试',brief=brief,narrative='问题到方案',pages=[dict(slideId='one',title='问题',objective='说明问题',bullets=['当前情况']),dict(slideId='two',title='方案',objective='说明方案',bullets=['下一步'])])
        with self.send([dict(message='已生成',outline=outline)]):
            bench.submit('outline-create',sha256(self.root/'project.json'),json.dumps(dict(brief=brief,pageCount=2)).encode(),'','','');self.assertEqual(self.wait(bench)['status'],'completed')
        def page(title):return dict(schemaVersion=1,catalogRef=read_json(self.root/'layouts.json')['catalogId']+'@1',narrative='问题到方案',ledger=dict(claims=[]),slides=[dict(slideId='temporary',layoutId='text-content',headline=title,label='演示',footer='测试',objective='说明内容',speakerNotes='讲解要点',durationSeconds=30,slots=dict(lead=dict(type='text',text='当前要点'),body=dict(type='text',text='详细说明')))],assetTasks=[])
        def invoke(stage,skill,tool,**values):return choice('invoke_skill',stageId=stage,skillRef=skill,action=dict(tool=tool,**values))
        values=iter([invoke('draft','ppt-native-author@2','create_deck',instruction='制作两页'),page('问题'),HTTPError(self.model.connection[0].endpoint,524,'timeout',{},BytesIO(b'{}'))]);seen=[]
        def reply(config,payload,key,timeout):
            context=json.loads(payload['messages'][1]['content'])['context'];seen.append(context);value=next(values)
            if isinstance(value,Exception):raise value
            return json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content=json.dumps(value)))])),200,'fixture'
        with patch('pptflow.providers.text.send_model',side_effect=reply):
            job=self.submit(bench,mode='create',automatic=True,workflowRef='presentation@9',outlineRevision=1);failed=self.wait(bench)
        self.assertEqual(failed['status'],'failed',failed)
        execution=execution_state(bench.store,self.root,job['id']);self.assertEqual(execution['cachedPages'],1);self.assertTrue(execution['canResume'])
        saved=(self.root/'ai-runs'/job['id']/'page-compose/page-001/planning-page.json').read_bytes()
        restarted=self.bench();following=[]
        with self.send([page('方案'),invoke('deliver','ppt-publish-export@2','build_preview'),choice('finish',summary='两页已完成')],following):
            restarted.resume_task(job['id']);result=self.wait(restarted)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual([v['currentPage']['slideId'] for v in following if 'currentPage' in v],['two'])
        self.assertEqual(saved,(self.root/'ai-runs'/job['id']/'page-compose/page-001/planning-page.json').read_bytes())
        self.assertEqual([p['headline'] for p in read_json(self.root/'project.json')['deck']['slides']],['问题','方案'])
        self.assertEqual(execution_state(restarted.store,self.root,job['id'])['cachedPages'],2)
