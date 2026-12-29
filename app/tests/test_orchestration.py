"""Targeted work-order tests: no real model, project modification or Office launch."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock,patch

from pptflow.agent.chapter_session import ScopedTools, scoped_context
from pptflow.agent.codex_tools import PptTools
from pptflow.agent.goal import GoalRequest
from pptflow.agent.orchestration import Dispatch, sections, stage, public_orders
from pptflow.agent.routes import DEFAULT_WORKFLOW
from pptflow.agent.stage_methods import production_bundle
from pptflow.agent.tools import ToolContext
from pptflow.providers.text import ProviderOutcomeUnknown
from pptflow.runtime import write_json


class Orchestration(TestCase):
    def setUp(self):
        area=TemporaryDirectory();self.addCleanup(area.cleanup)
        self.folder=Path(area.name)
        self.ids=['intro','detail','decision']
        self.meta=dict(skillBundle=production_bundle(DEFAULT_WORKFLOW),executionRoute=dict(id='svg-native'),
            outlineSnapshot=dict(outline=dict(pages=[dict(slideId=i,title=i,sourceIds=['report']) for i in self.ids])),
            layoutSelections={sid:dict(sourceSlide=None) for sid in self.ids},contextContractVersion=4)
        self.ctx=ToolContext(SimpleNamespace(root=self.folder,store=Mock()),dict(id='local'),'codex',self.folder,
                             GoalRequest(goal='受众验证',mode='create',firstDraftOnly=True),{}, {},self.meta,None,lambda _:None)
        self.order=dict(id='30-chapter-001',role='chapter',pages=['intro'],style={},mission='立意',
                        sources=['report'],assets=[],skills=['ppt-art-director','ppt-upstream-author'])

    def test_manager_may_group_but_never_reorder_or_lose_pages(self):
        def split(*keys):
            return sections(Dispatch(objective='说明',sections=[dict(endSlide=k,mission='目标') for k in keys]),self.ids)
        self.assertEqual([ids for ids,_ in split('detail','decision')],[self.ids[:2],['decision']])
        for invalid in [('detail',),('decision','detail'),('intro','intro','decision'),('P04',)]:
            with self.assertRaises(ValueError):split(*invalid)

    def test_scoped_catalog_and_nested_invocation_have_same_boundaries(self):
        context=scoped_context(self.ctx,self.order)
        scoped=ScopedTools(PptTools(context),self.order)
        self.assertEqual([p['slideId'] for p in scoped.tools.pages],['intro'])
        self.assertFalse(scoped.tools.gallery)
        self.assertEqual(len(self.meta['outlineSnapshot']['outline']['pages']),3)
        wrapper=next(r for r in scoped.catalog() if r['name']=='ppt_invoke_skill')
        advertised={s['properties']['tool']['const'] for s in wrapper['inputSchema']['oneOf']}
        self.assertIn('ppt_write_page',advertised)
        self.assertFalse({'ppt_publish','ppt_record_review','ppt_prepare_resource','ppt_map_data','ppt_generate_image'}&advertised)
        for tool,args in [('ppt_publish',{}),('ppt_context',{'slideId':'detail'}),('ppt_context',{'sourceId':'private'}),
                          ('ppt_write_page',dict(slideId='decision')),('ppt_save_design',dict(pages=[dict(slideId='detail')]))]:
            with self.assertRaises(ValueError):scoped.check(tool,args)
            with self.assertRaises(ValueError):scoped.check('ppt_invoke_skill',dict(skillRef='ppt-upstream-author@22',tool=tool,arguments=args))
        scoped.check('ppt_context',{'slideId':'intro'})
        with self.assertRaises(ValueError):scoped.check('ppt_invoke_skill',dict(skillRef='ppt-supervisor@1',tool='ppt_context',arguments={}))

    def test_completed_orders_reuse_only_intact_artifacts(self):
        proof=self.folder/'proof.txt';proof.write_text('one')
        with patch('pptflow.agent.orchestration.current_run'):
            action=Mock(return_value=dict(summary='completed',requests=1))
            stage(self.ctx,self.order,action,lambda:[proof]);stage(self.ctx,self.order,action)
            action.assert_called_once();self.assertEqual(public_orders(self.folder)[0]['status'],'completed')
            with self.assertRaisesRegex(ValueError,'依赖'):stage(self.ctx,dict(self.order,mission='changed'),action)
            proof.write_text('different')
            with self.assertRaisesRegex(ValueError,'产物'):stage(self.ctx,self.order,action)
            action.assert_called_once()

    def test_fixed_panels_are_visible_to_director_and_rejected_before_writing(self):
        from pptflow.agent.layout_plan import check_panel_copy
        from pptflow.agent.native_template import TextFill
        from pptflow.agent.orchestration import layout_constraints
        profile=dict(fixedPanels=True,pairs=[[17,18],[21,22]],numbers=[27],bodyLines=3,
                     charsPerLine={'7':4,'17':4,'21':4},titleWidthPt=190,
                     titleTracking=dict(fontPt=28,reservePt=40,trackingPt=8),guide='底板不可删除')
        sel=dict(photoText=profile,sourceSlide=7,textRoles={'7':'short-title'})
        meta=dict(orchestration=dict(revision=2),layoutSelections=dict(intro=sel,detail=sel))
        info=layout_constraints(meta,['intro','detail'])
        self.assertEqual(info[0]['pages'],['intro','detail'])
        self.assertEqual(info[0]['ordinalOnly'],[27])
        fields={7:'在太空回望地球',17:'沿海岸向南',18:'看陆地边缘',21:'',22:'',27:'看云'}
        def verify():check_panel_copy('intro',sel,[TextFill(shapeId=k,text=v) for k,v in fields.items()],'semantic')
        with self.assertRaises(ValueError) as exc:verify()
        for message in ('#7','#17','21, 22','#27'):self.assertIn(message,str(exc.exception))
        fields.update({7:'回望地球',17:'沿岸向南',21:'云带',22:'观察旋涡',27:'01'})
        verify()
        self.assertEqual(layout_constraints(dict(meta,orchestration=dict(revision=1)),['intro']),[])

    def test_unknown_billed_output_is_not_dispatched_twice(self):
        def interrupted(folder):
            write_json(folder/'model/request.json',{})
            raise ProviderOutcomeUnknown()
        with patch('pptflow.agent.orchestration.current_run'):
            with self.assertRaises(ProviderOutcomeUnknown):stage(self.ctx,self.order,interrupted)
            retry=Mock()
            with self.assertRaises(ProviderOutcomeUnknown):stage(self.ctx,self.order,retry)
            retry.assert_not_called()

    def test_body_first_changes_execution_not_reading_order_and_freezes_reference(self):
        from pptflow.agent.orchestration import execute_chapters,ReferenceReading
        from pptflow.agent.representative_page import representative
        from pptflow.runtime import sha256
        pages=self.meta['outlineSnapshot']['outline']['pages']
        tools=SimpleNamespace(art=dict(pages={s:dict(kind=k) for s,k in zip(self.ids,('opening','analysis','close'))}))
        sid=representative(pages,tools.art,'intro')
        self.assertEqual(sid,'detail')
        def orders():
            return [dict(self.order,id=f'30-chapter-{n:03d}',pages=[s],referenceSlide=sid,visualRules='共用标尺')
                    for n,s in enumerate(self.ids,1)]
        def render(_,lead,d):
            self.assertEqual(lead['pages'],[sid])
            image=d/'preview.png';image.write_bytes(b'proof')
            return dict(slideId=sid,overflow=[],sha256=sha256(image))
        contract=dict(colors=dict(ink='#112233'))
        with patch('pptflow.agent.orchestration.current_run'), \
             patch('pptflow.agent.orchestration.session',return_value={}) as worker, \
             patch('pptflow.agent.orchestration.render_reference',side_effect=render) as renderer, \
             patch('pptflow.agent.orchestration.ask',return_value=ReferenceReading(
                 useImage=True,inherit='共用基线',avoid='复制数据',summary='基线可借鉴')):
            queue=orders();execute_chapters(self.ctx,tools,queue,contract)
            self.assertEqual([call.args[1]['pages'][0] for call in worker.call_args_list],['detail','intro','decision'])
            self.assertEqual([o['pages'][0] for o in queue],self.ids)
            self.assertTrue(all(o['designContract']==contract for o in queue))
            self.assertNotIn('visualReference',queue[1])
            self.assertEqual(queue[0]['visualReference'],queue[2]['visualReference'])
            self.assertEqual(queue[0]['visualReference']['inherit'],'共用基线')
            execute_chapters(self.ctx,tools,orders(),contract)
            renderer.assert_called_once();self.assertEqual(worker.call_count,3)
            (self.folder/'orders/25-reference/preview.png').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'产物'):execute_chapters(self.ctx,tools,orders(),contract)

    def test_overflow_is_not_propagated_or_sent_for_extra_model_review(self):
        from pptflow.agent.orchestration import visual_handoff
        lead=dict(self.order,referenceSlide='intro')
        write_json(self.folder/'orders'/lead['id']/'state.json',dict(files={}))
        with patch('pptflow.agent.orchestration.stage',return_value=dict(overflow=['题头'])), \
             patch('pptflow.agent.orchestration.ask') as ask:
            transfer=visual_handoff(self.ctx,None,lead)
            self.assertNotIn('visualReference',transfer)
            self.assertEqual(transfer['referenceCaution']['overflow'],['题头'])
            ask.assert_not_called()

    def test_no_reference_for_single_order_or_historical_execution(self):
        from pptflow.agent.orchestration import execute_chapters
        with patch('pptflow.agent.orchestration.stage') as step,patch('pptflow.agent.orchestration.visual_handoff') as review:
            execute_chapters(self.ctx,None,[dict(self.order)],dict(colors={}))
            original=[dict(self.order,pages=[sid]) for sid in self.ids]
            execute_chapters(self.ctx,None,original,None)
            self.assertEqual(step.call_count,4);review.assert_not_called()
            self.assertFalse(any('designContract' in o for o in original))
