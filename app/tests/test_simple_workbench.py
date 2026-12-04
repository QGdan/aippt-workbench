"""The public flow generates autonomously and applies one selected-region edit."""
import json
from test_agent_goal import GoalFixture,choice
from pptflow.runtime import read_json,sha256


class SimpleWorkbench(GoalFixture):
    def test_automatic_generation_does_not_wait_for_preferences(self):
        bench=self.bench()
        with self.send([choice('ask_user',question='需要什么配色？'),choice('build_preview'),choice('finish',summary='已按默认主题生成')]) as send:
            self.submit(bench,automatic=True);result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(send.call_count,3)
        self.assertIsNone(bench.store.step(self.root,result['id'],'turn-01:answer'))
        metadata,_=bench.store.request(self.root,result['id'])
        self.assertEqual(metadata['decisionContextVersion'],4)

    def test_selected_region_revision_is_applied_and_built_directly(self):
        bench=self.bench();before=read_json(self.root/'project.json')
        headline=next(e for e in before['deck']['slides'][0]['elements'] if e['id']=='headline')
        body=dict(slideId='cover',region=headline['boxPt'],instruction='将标题简化',applyDirectly=True)
        with self.send([self.patch_value()]) as send:
            bench.submit('ai-revise',sha256(self.root/'project.json'),json.dumps(body).encode(),'','','')
            result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(result['result']['status'],'revised')
        self.assertEqual(send.call_count,1)
        self.assertIsNone(bench.proposal)
        after=read_json(self.root/'project.json')
        self.assertEqual(after['deck']['slides'][0]['headline'],'更清楚的标题')
        self.assertEqual(after['deck']['slides'][0]['elements'][1:],before['deck']['slides'][0]['elements'][1:])
        self.assertTrue((self.root/'builds'/result['result']['buildId']/'deck.pptx').is_file())
