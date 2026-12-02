"""Bounded previews preserve frozen full history and retrieve only ancestor rounds."""
import json
from unittest.mock import patch

from test_agent_goal import GoalFixture,choice
from test_agent_skills import invoke
from pptflow.agent.conversation import ConversationContext,conversation_preview,conversation_round
from pptflow.agent.goal import ImageDecision,ConversationDecision
from pptflow.agent.skills import ConversationSkillInvocation,SkillRuntime,load_bundle
from pptflow.agent.inspection import task_trace
from pptflow.agent.models import TaskFollowup
from pptflow.runtime import read_json,sha256


class ConversationExecution(GoalFixture):
    def follow(self,bench,parent,goal,key):
        return bench.followup_task(parent['id'],TaskFollowup(revision=parent['revision'],
            projectToken=sha256(self.root/'project.json'),instruction=goal),key)

    def parent(self,bench):
        with self.send([invoke('deliver','deck-deliver@1','build_preview'),choice('finish',summary='保留首页结构。')]):
            self.submit(bench,workflowRef='presentation@5');return self.wait(bench)

    def test_preview_is_bounded_and_complete_answers_can_be_paged(self):
        rounds=[dict(runId=f'{n:032x}',goal='要求'+str(n)+'。'*2400,summary='摘要'*500,
            answers=[dict(question='问题'*500,answer=str(a)+'回答'*1900) for a in range(5)]) for n in range(20)]
        value=ConversationContext(rootRunId=rounds[0]['runId'],rounds=rounds).model_dump(mode='json')
        saved=json.dumps(value);preview=conversation_preview(value)
        self.assertEqual([r['roundNumber'] for r in preview['rounds']],[1,18,19,20])
        self.assertEqual(preview['omittedRounds'],16)
        self.assertTrue(all(r['truncated'] for r in preview['rounds']))
        self.assertLess(len(json.dumps(preview,ensure_ascii=False)),11000)
        self.assertEqual(json.dumps(value),saved)
        for offset,next_offset in [(0,2),(2,4),(4,None)]:
            read=conversation_round(value,7,offset)
            self.assertEqual(read['goal'],rounds[6]['goal'])
            self.assertEqual(read['answers'],rounds[6]['answers'][offset:offset+2])
            self.assertEqual(read['nextAnswerOffset'],next_offset)
        for number,offset in [(0,0),(21,0),(1,6)]:
            with self.assertRaises(ValueError):conversation_round(value,number,offset)

    def test_history_tool_keeps_old_schema_and_skill_scopes(self):
        action=choice('read_conversation',roundNumber=2)
        ConversationDecision.model_validate(action)
        with self.assertRaises(ValueError):ImageDecision.model_validate(action)
        call=ConversationSkillInvocation.model_validate(invoke('recall','deck-context@1','read_conversation',roundNumber=2)['action'])
        self.assertEqual(SkillRuntime(load_bundle('presentation@5')).resolve(call,'improve').roundNumber,2)
        with self.assertRaises(ValueError):SkillRuntime(load_bundle('presentation@4')).resolve(call,'improve')
        bad=call.model_copy(update={'stageId':'deliver'})
        with self.assertRaises(ValueError):SkillRuntime(load_bundle('presentation@5')).resolve(bad,'improve')
        with self.assertRaises(ValueError):ConversationDecision.model_validate(choice('read_conversation',roundNumber=2,runId='external'))

    @patch('pptflow.agent.memory.summarize',return_value=None)
    def test_omitted_round_is_recalled_before_real_edit_and_build(self,_memory):
        bench=self.bench();parent=self.parent(bench)
        original_file=self.root/'builds'/parent['result']['buildId']/'deck.pptx';original_hash=sha256(original_file)
        long_goal='保留第二轮的特定配色要求。'+'这是已有要求。'*100
        for number in range(2,7):
            with self.send([invoke('deliver','deck-deliver@1','build_preview'),choice('finish',summary=f'第{number}轮已完成。')]):
                self.follow(bench,parent,long_goal if number==2 else f'第{number}轮保持页面，仅导出。',f'round-{number}')
                parent=self.wait(bench)
            self.assertEqual(parent['status'],'completed')
        seen=[]
        outputs=[invoke('recall','deck-context@1','read_conversation',roundNumber=2),
            invoke('refine','deck-revise@1','revise_slide',slideId='cover',instruction='参考第2轮要求精简标题'),
            self.patch_value(),invoke('deliver','deck-deliver@1','build_preview'),choice('finish',summary='已找回此前要求并更新稿件。')]
        with self.send(outputs,seen):
            child=self.follow(bench,parent,'按第2轮要求继续精简首页。','recall-earlier');result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        preview=seen[0]['conversation'];self.assertEqual(preview['roundCount'],6)
        self.assertNotIn(2,[r['roundNumber'] for r in preview['rounds']])
        self.assertEqual(seen[1]['history'][0]['observation']['round']['goal'],long_goal)
        metadata,_=bench.store.request(self.root,child['id'])
        self.assertEqual(metadata['followupContext']['rounds'][1]['goal'],long_goal)
        self.assertEqual(sha256(original_file),original_hash)
        trace=task_trace(bench.store,self.root,child['id'])
        self.assertEqual(trace['actions'][0]['tool'],'read_conversation')
        self.assertEqual(trace['actions'][0]['status'],'completed')

    def test_saved_history_observation_is_reused_after_build_failure(self):
        bench=self.bench();parent=self.parent(bench)
        with self.send([invoke('recall','deck-context@1','read_conversation',roundNumber=1),invoke('deliver','deck-deliver@1','build_preview')]):
            with patch('pptflow.agent.workbench.build_project',side_effect=RuntimeError('interrupted build')):
                child=self.follow(bench,parent,'保留首次要求并输出。','resume-history');self.assertEqual(self.wait(bench)['status'],'failed')
        restarted=self.bench();seen=[]
        with self.send([choice('finish',summary='恢复后完成。')],seen) as send:
            with patch('pptflow.agent.conversation.conversation_round',side_effect=AssertionError('reuse recorded read')):
                restarted.resume_task(child['id']);result=self.wait(restarted)
        self.assertEqual(result['status'],'completed',result);self.assertEqual(send.call_count,1)
        self.assertEqual(seen[0]['history'][0]['observation']['round']['summary'],'保留首页结构。')
