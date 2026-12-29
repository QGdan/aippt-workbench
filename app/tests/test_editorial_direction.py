"""Design-first route selection, editable composition and review semantics. No external calls."""
import unittest
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory

from pptflow.agent.codex_driver import frozen_methods
from pptflow.agent.codex_reviews import DesignReview, assess_craft, assess_readings
from pptflow.agent.codex_tools import PptTools,ContextInput
from pptflow.agent.editorial_direction import art_policy,freeze_direction,critique_plan,office_signals
from pptflow.agent.goal import GoalRequest
from pptflow.agent.production_agent import freeze_route
from pptflow.agent.reader_tasks import freeze
from pptflow.agent.reference_composition import image_studies,ModularRecipe,compile_page
from pptflow.agent.routes import DEFAULT_WORKFLOW,resolve_route
from pptflow.agent.stage_methods import production_bundle
from pptflow.resource_library import _rank_page_labels
from pptflow.runtime import APP,read_json
from pptflow.template_match import match_outline,freeze_layouts
from pptflow.workbench import start_project
from pptflow.ingest.service import ingest_project


class EditorialDirection(unittest.TestCase):
    def test_auto_does_not_turn_a_photo_into_four_cards_or_discard_the_source(self):
        fixture=APP.parent/'workflow/fixtures/earth-photo'
        case=read_json(fixture/'case.json'); outline=case['outline'];page=outline['pages'][0]
        with TemporaryDirectory() as d:
            root=Path(d)/'project';start_project(root)
            for src in case['sources']:ingest_project(root,fixture/src['file'],src['sourceId'],src['origin'])
            req=GoalRequest(mode='create',workflowRef=DEFAULT_WORKFLOW,goal='依据图片解释观察线索',firstDraftOnly=True)
            self.assertEqual(match_outline(root,outline,design_preference='auto')['selectionBasis'],'art-direction')
            packs,selection=freeze_layouts(root,outline,req)
            self.assertEqual(packs,[])
            self.assertIsNone(selection['P01']['sourceSlide'])
            book=freeze(outline['brief'],references=True,separate_duties=True)
            from pptflow.agent.layout_system import enrich
            enrich(dict(designKnowledge=book),art=True,guided=True)
            assets=read_json(root/'project.json')['assetManifest']['assets']
            meta=dict(skillBundle=production_bundle(DEFAULT_WORKFLOW),outlineSnapshot=dict(outline=outline),designKnowledge=book,
                      layoutSelections=selection,executionRoute=resolve_route(req,packs),contextContractVersion=4)
            meta['artDirection']=freeze_direction(outline,book,meta,assets,'auto');freeze_route(meta)
            tools=PptTools(SimpleNamespace(root=root,folder=root/'test',metadata=meta,request=req))
            self.assertEqual(tools.context(ContextInput(slideId='P01'))['artDirection']['kind'],'scene')
            self.assertIn('创意指导',frozen_methods(meta)[0]);self.assertIs(tools.calls['ppt_record_review'][0],DesignReview)
            photo=assets[0];ref=photo['assetId']
            data={ref:dict(width=1920,height=1920,path=root/photo['path'],registered=True)}
            bp=dict(headline='同一画面里的三条线索',assetPlan={'mainSource':'registered'},assetNeeds=[ref])
            design=dict(palette=dict(background='#FFFFFF',body='#161B24',accent='#965632'),pages=[dict(blueprint=bp)])
            studies=image_studies(bp,data,book,ModularRecipe)
            self.assertFalse(image_studies(dict(bp,assetNeeds=[]),data,book,ModularRecipe))
            drafts=[compile_page(tools,recipe,design,data) for recipe in studies]
            self.assertEqual(len({tuple(d.layoutPlan.flow[0].box) for d in drafts}),2)
            for draft in drafts:
                self.assertIn('asset:'+ref,draft.svg)
                self.assertTrue(next(r for r in draft.layoutPlan.flow if r.priority=='primary').role.startswith('图像'))
            self.assertIsNone(art_policy(outline,[('photo',3,[])],'auto',{'P01':{}},locked=False))
            self.assertIsNone(art_policy(outline,[('photo',3,[])],'auto',{},locked=True))
            self.assertIsNone(art_policy(outline,[('table',4,[])],'auto',{}))

    def test_explicit_intent_beats_keywords_but_old_outlines_remain_compatible(self):
        from pptflow.planning.draft_models import DraftPage
        page=dict(slideId='example',title='项目对比',objective='比较阶段结果',bullets=['约束','例外'])
        legacy=DraftPage(**page).model_dump(mode='json')
        self.assertNotIn('artIntent',legacy)
        art=dict(role='exercise',evidence='请观众找出未满足的前提',transition='从观察改为独立判断')
        active=DraftPage(**page,artIntent=art).model_dump(mode='json')
        plan=freeze_direction(dict(pages=[active]),freeze({}),{},[],'auto')['pages']['example']
        self.assertEqual((plan['kind'],plan['primaryEvidence'],plan['transition']),('exercise',art['evidence'],art['transition']))
        self.assertEqual(freeze_direction(dict(pages=[legacy]),freeze({}),{},[],'auto')['pages']['example']['kind'],'compare')

    def test_reader_roles_change_the_candidate_order_not_historical_searches(self):
        rows=[dict(id=1,page=1,role='content',summary='四组卡片等分',element_note=''),
              dict(id=2,page=2,role='content',summary='大图跨栏，留白',element_note='')]
        context=dict(title='观察作品',bullets=['甲','乙','丙','丁'])
        self.assertEqual(_rank_page_labels(rows,context,'pages')[0][0],1)
        active=dict(context,artDirection={'kind':'scene','role':'观察'})
        self.assertEqual(_rank_page_labels(rows,active,'pages')[0][0],2)
        self.assertEqual(_rank_page_labels(rows,dict(context,artDirection={'kind':'reference','role':'查阅'}),'pages')[0][0],1)

    def test_decisions_and_native_pages_have_rhythm_and_separate_quality_evidence(self):
        outline=read_json(APP.parent/'workflow/fixtures/appointments-demo/case.json')['outline']
        plan=freeze_direction(outline,freeze(outline['brief'],separate_duties=True),{},[],'auto')
        self.assertEqual([plan['pages'][k]['kind'] for k in ['P01','P03','P05','P08']],['opening','analysis','mechanism','decision'])
        pages=[dict(slideId=p['slideId'],blueprint=dict(layoutPlan=dict(flow=[]))) for p in outline['pages']]
        choices={p['slideId']:dict(sourceSlide=2) for p in pages}
        risks=critique_plan(pages,outline['pages'],choices,plan)
        self.assertIn('P07',str(risks['P08']))
        rows=[dict(slide=1,groupPath=[i],frame=[0,0,100,20],fontSize=size,text='示例') for i in range(4) for size in [14,24]]
        self.assertEqual(office_signals(rows,1)['repeatedGroups'],4)
        record=dict(status='passed',reviewedSlides=['P01'],pageImagesRead={'P01':dict(officeText=dict(overflow=[]))},
            visualReadings=[dict(slideId='P01',verdict='clear',craft='ordinary',craftEvidence='四个同权标题抢过主图')])
        assess_readings(record);assess_craft(record,dict(pages={'P01':{}}))
        self.assertEqual((record['visualStatus'],record['craftStatus'],record['status']),('reviewed','ordinary','needs_attention'))
        record['visualReadings'][0].update(craft='distinctive',craftEvidence='')
        assess_craft(record,plan);self.assertEqual(record['craftStatus'],'uncertain')
