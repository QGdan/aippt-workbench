"""Chapter-local preview/selection: no live model, one logical page at a time."""
from pathlib import Path
import json
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from PIL import Image

from pptflow.agent.chapter_layout import eligible
from pptflow.agent.chapter_session import scoped_context, ScopedTools
from pptflow.agent.codex_tools import PptTools
from pptflow.agent.deck_contract import build_contract
from pptflow.agent.editorial_direction import freeze_direction
from pptflow.agent.goal import GoalRequest
from pptflow.agent.orchestration import Direction,Section,chapter_order,shared_style
from pptflow.agent.reader_tasks import freeze
from pptflow.agent.stage_methods import production_bundle
from pptflow.agent.tools import ToolContext
from pptflow.runtime import read_json,write_json,sha256,runtime
from pptflow.workbench import start_project


def example(root,photo=False):
    start_project(root)
    first=dict(slideId='intro',title='城市阅读计划',bullets=[],sourceIds=[],notes='开篇')
    page=dict(slideId='pilot',title='夜间开放先从两处分馆试起',objective='待决事项：开放范围',
              bullets=['先在两处分馆试行夜间开放','周五和周六延长至晚上九点','四周后依据到馆记录决定是否延续'],
              notes='试点尚未批准。',sourceIds=[])
    if photo:
        from pptflow.ingest.service import ingest_project
        from pptflow.runtime import APP
        fixture=APP.parent/'workflow/fixtures/earth-photo';case=read_json(fixture/'case.json')
        for src in case['sources']:ingest_project(root,fixture/src['file'],src['sourceId'],src['origin'])
        page=dict(case['outline']['pages'][0],slideId='pilot',notes='原图观察。')
    spec=read_json(root/'project.json');outline=dict(pages=[first,page]);book=freeze({},references=True,separate_duties=True,plain_data=True)
    meta=dict(skillBundle=production_bundle('presentation@81'),orchestration=dict(revision=4),config=runtime(),
              outlineSnapshot=dict(outline=outline,sourceFingerprint='example'),designKnowledge=book,
              layoutSelections={s:dict(sourceSlide=None,layoutPlanVersion=1,hierarchyVersion=1) for s in ('intro','pilot')},
              executionRoute=dict(id='svg-native'),contextContractVersion=4)
    meta['artDirection']=freeze_direction(outline,book,meta,spec['assetManifest']['assets'],'auto')
    bench=SimpleNamespace(root=root,store=Mock(),_step=lambda job,name,title,fn,files,mutates:fn())
    request=GoalRequest(goal='以画面支持正文',workflowRef='presentation@81',mode='create',firstDraftOnly=True)
    ctx=ToolContext(bench,dict(id='offline'),'codex',root/'run',request,{},spec,meta,None,lambda _:None)
    direction=Direction(rationale='阅读优先',motif='视线沿标题轴进入',visualStyle='编辑',visualRules='以图证文',referenceSlide='pilot')
    parent=PptTools(ctx);style=shared_style(parent,direction)
    order=chapter_order(ctx,1,['intro','pilot'],Section(endSlide='pilot',mission='陈述依据'),style,direction)
    order['designContract']=build_contract(parent,style,dict(imageTreatment='原图',chartTreatment='无',rhythm='疏密',exceptions='原件'))
    tools=PptTools(scoped_context(ctx,order));tools.folder=ctx.folder/order['id'];tools.folder.mkdir()
    scoped=ScopedTools(tools,order)
    entries=[]
    for row in outline['pages']:
        main=photo and row is page
        bp=dict(readerQuestion='应关注什么？',takeaway=row['title'],dominantVisual='主张与证据',evidencePlacement='备注',
                adjacentContrast='疏密变化',pageMode='svg-native',headline=row['title'],evidenceGrouping='限定紧邻',visualChoice='共用轴线',
                assetPlan=dict(mainSource='registered' if main else 'editable',purpose='展示真实证据'),
                assetNeeds=[order['assets'][0]] if main else [],
                layoutPlan=dict(compositionReason='题文共轴',flow=[dict(newIds=['body'],box=[48,48,1184,624],role='正文',priority='primary')]))
        entries.append(dict(slideId=row['slideId'],relationship='主次',visualBlueprint='主张和限定',blueprint=bp))
    tools.design(tools.calls['ppt_save_design'][0].model_validate(dict(style,pages=entries)))
    return scoped,order


def invoke(scoped,n,**args):
    return scoped.call('ppt_invoke_skill',dict(skillRef='ppt-chapter-layout@1',tool='ppt_study_page',arguments=dict(slideId='pilot',**args)),n)['content']


def fake_render(tools,src,sid,index,image):
    Image.new('RGB',(16,9),'#'+sha256(src/'svg_output/001.svg')[:6]).save(image)
    return dict(slideId=sid,sha256=sha256(image),overflow=[],minPt=18)


class ChapterLayout(TestCase):
    def setUp(self):
        area=TemporaryDirectory();self.addCleanup(area.cleanup)
        self.root=Path(area.name)/'project'

    def test_scoped_skill_and_explicit_selection_preserve_siblings(self):
        scoped,order=example(self.root);t=scoped.tools;f=t.folder
        self.assertEqual(order['studyPages'],['pilot']);self.assertIn('ppt-chapter-layout',order['skills'])
        self.assertNotIn('ppt_publish',t.calls);self.assertFalse(t.gallery)
        self.assertIn('ppt_study_page',str(scoped.catalog()))
        with self.assertRaises(ValueError):scoped.check('ppt_invoke_skill',dict(skillRef='ppt-chapter-layout@1',tool='ppt_study_page',arguments=dict(slideId='intro',focus='b1')))
        original=sha256(f/'design.json');sibling=t.blueprint('intro');(f/'notes').mkdir();(f/'notes/001.md').write_text('untouched')
        with patch('pptflow.agent.chapter_layout.render_isolated',side_effect=fake_render):
            response=invoke(scoped,1,focus='b1')
        self.assertEqual(json.loads(response[0]['text'])['status'],'study_only')
        self.assertEqual(original,sha256(f/'design.json'));self.assertFalse((f/'pages/pilot/authored.json').exists())
        labels=[json.loads(p['text']) for p in response[1:] if p['type']=='text']
        self.assertEqual(len(labels),2);self.assertEqual(sum(p['type']=='image' for p in response),2)
        result=json.loads(invoke(scoped,2,proofId=labels[-1]['proofId'],reason='主张先于限定')[0]['text'])
        self.assertEqual(result['status'],'page_ready');self.assertEqual(result['pageIndex'],2)
        self.assertEqual(result['blueprintRevision'],t.blueprint('pilot')[1]);self.assertEqual(t.blueprint('intro'),sibling)
        self.assertEqual((f/'notes/001.md').read_text(),'untouched');self.assertIn('尚未批准',(f/'notes/002.md').read_text(encoding='utf8'))
        self.assertTrue((f/'svg_output/002.svg').is_file());self.assertFalse((t.ctx.folder/'published.json').exists())
        self.assertEqual(t.saved_page_states(t.ctx.spec)[1]['status'],'ready')
        from pptflow.agent.representative_page import render_reference
        with patch('pptflow.agent.representative_page.render_isolated') as render:
            preview=render_reference(t,order,self.root)
            render.assert_not_called();self.assertEqual(preview['sha256'],result['renderSha256'])

    def test_stale_proof_cannot_overwrite_new_plan(self):
        scoped,_=example(self.root);f=scoped.tools.folder
        with patch('pptflow.agent.chapter_layout.render_isolated',side_effect=fake_render):
            proof=json.loads(invoke(scoped,1,focus='b1')[1]['text'])
        design=read_json(f/'design.json');design['pages'][1]['blueprint']['takeaway']='有新限定';write_json(f/'design.json',design)
        with self.assertRaisesRegex(ValueError,'当前蓝图'):invoke(scoped,2,proofId=proof['proofId'],reason='历史图')
        self.assertFalse((f/'svg_output/002.svg').exists())
        meta=scoped.tools.ctx.metadata
        self.assertFalse(eligible(dict(meta,orchestration=dict(revision=3)),scoped.tools.pages))
        self.assertFalse(eligible(dict(meta,templatePackages=[dict(id='locked')]),scoped.tools.pages))
