"""Focused context and exact source lookup; separate from live model validation."""
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from pptflow.agent.studio_context import authoring_methods,selected_reference,source_lookup,page_direction,deck_outline,previous_pages
from pptflow.agent.upstream_studio import DirectionPage,PageBlueprint,invoke
from pptflow.runtime import write_json


class StudioContext(unittest.TestCase):
    def test_structured_blueprint_and_legacy_direction_remain_readable(self):
        legacy=DirectionPage(slideId='one',visualBlueprint='旧任务冻结构图',relationship='comparison')
        self.assertIsNone(legacy.blueprint)
        blueprint=PageBlueprint(readerQuestion='是否扩展？',takeaway='先试点',dominantVisual='证据与行动关系图',
            mustKeepFacts=['尚未实施'],evidencePlacement='资料名称与段落',assetNeeds=[],adjacentContrast='与趋势页不同')
        current=DirectionPage(**{**legacy.model_dump(),'blueprint':blueprint.model_dump()})
        self.assertEqual(current.blueprint.mustKeepFacts,['尚未实施'])
        with self.assertRaises(ValueError):PageBlueprint(**{**blueprint.model_dump(),'readerQuestion':''})

    def test_reference_selection_keeps_contract_and_records_provenance(self):
        methods=authoring_methods('editorial',workspace=True,data=False,images=False)
        self.assertNotIn('data',methods);self.assertNotIn('image',methods)
        self.assertIn('2. Explicit PPTX Master / Layout / Placeholder Metadata',methods['structure']['text'])
        for method in methods.values():
            self.assertEqual(len(method['sourceSha256']),64)
            self.assertEqual(len(method['textSha256']),64)
        original=sum(len(selected_reference(name)['text']) for name in
            ('executor-base.md','native-shape-authoring.md','pptx-structure-interface.md','visual-styles/editorial.md'))
        self.assertLess(sum(len(v['text']) for v in methods.values()),original)
        with self.assertRaises(ValueError):selected_reference('executor-base.md',['unknown section'])

    def test_source_lookup_uses_exact_long_block_text_and_rejects_unknown_ids(self):
        text='一般背景说明。'*600+'最终预算135万元，旧草案73万元作废；2027年3月启动，尚未实施。'
        spec=dict(sources=[dict(sourceId='brief',path='资料.txt',sha256='a'*64)],documents=[dict(sourceId='brief',
            blocks=[dict(blockId='b1',text=text,locator=dict(paragraph='p1',pageIndex=None))])])
        query=dict(sourceId='brief',blockId='b1',query='最终预算135万元 2027年3月 尚未实施')
        found=source_lookup(spec,[query],{'brief'})[0]
        self.assertEqual(found['status'],'found')
        passage=found['passages'][0];offset=passage['characterOffset']
        self.assertEqual(passage['text'],text[offset:offset+len(passage['text'])])
        self.assertIn('135万元',passage['text']);self.assertEqual(passage['sourceSha256'],'a'*64)
        self.assertEqual(passage['locator'],{'paragraph':'p1'})
        for changed in [dict(sourceId='foreign'),dict(blockId='missing'),dict(query='zzzz')]:
            result=source_lookup(spec,[{**query,**changed}],{'brief'})[0]
            self.assertEqual(result['status'],'not_found');self.assertEqual(result['passages'],[])

    def test_page_context_keeps_current_plan_and_geometry_without_old_svg(self):
        direction=dict(palette={'ink':'#000000'},pages=[dict(slideId='one',blueprint={'takeaway':'结论'}),dict(slideId='two',blueprint={'takeaway':'其他'})])
        self.assertEqual([p['slideId'] for p in page_direction(direction,'one')['pages']],['one'])
        outline=dict(title='方案',narrative='先证据后行动',pages=[dict(slideId='one',title='结论',objective='决策',notes='长讲稿',bullets=['要点'])])
        self.assertNotIn('notes',deck_outline(outline)['pages'][0])
        previous=previous_pages([dict(slideId='one',svg='<svg xmlns="http://www.w3.org/2000/svg"><g id="main" data-pptx-bounds="0 0 1280 720"><text>上一页</text></g></svg>')])
        self.assertEqual(previous[0]['modules'][0]['bounds'],'0 0 1280 720')
        self.assertNotIn('svg',previous[0]);self.assertIn('上一页',previous[0]['visibleText'])

    def test_frozen_request_controls_resume_context_and_output_schema(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder=Path(temporary)
            payload=dict(messages=[dict(role='system',content='frozen system'),dict(role='user',content=json.dumps(dict(context={'old':True},outputSchema={'oldSchema':True})))])
            write_json(folder/'request.json',dict(payload=payload))
            ctx=SimpleNamespace(metadata=dict(studioContextVersion=2,model=dict(protocol='chat-completions',endpoint='https://example.com/v1/chat/completions',model='fixture',apiKeyEnv='')),key_for=lambda _:None)
            with patch('pptflow.agent.upstream_studio.generate',return_value={}) as generate:
                invoke(ctx,'new system',{'new':True},{'newSchema':True},folder)
            call=generate.call_args
            self.assertEqual(call.args[1:4],('frozen system',{'old':True},{'oldSchema':True}))

    def test_fact_lookup_and_scoped_rereview_preserve_unchanged_page(self):
        from PIL import Image
        from pptflow.workbench import start_project
        from pptflow.runtime import read_json,sha256
        from pptflow.agent.goal import GoalRequest
        from pptflow.agent.tools import ToolContext
        from pptflow.agent.upstream_studio import studio
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);start_project(root)
            author=root/'author/svg_output';author.mkdir(parents=True)
            svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720"><g id="main" data-pptx-bounds="0 0 1280 720"><text>135万元，尚未实施</text></g></svg>'
            images=root/'images';images.mkdir()
            for number in (1,2):
                (author/f'{number:03d}.svg').write_text(svg,encoding='utf-8')
                Image.new('RGB',(1280,720),'white').save(images/f'slide-{number:03d}.png')
            outline=dict(title='试点',narrative='证据后行动',pages=[dict(slideId=ident,title=ident,objective='决策',bullets=['135万元，尚未实施'],notes='',sourceIds=['brief']) for ident in ('one','two')])
            evidence=dict(sources=[dict(sourceId='brief',path='资料.txt',sha256='a'*64)],documents=[dict(sourceId='brief',blocks=[dict(blockId='b1',text='预算135万元，尚未实施。',locator={'paragraph':'p1'})])],pages={ident:[dict(sourceId='brief',sourceName='资料.txt',blocks=[dict(blockId='b1',kind='text',text='预算135万元，尚未实施。',characterOffset=0,locator={'paragraph':'p1'})])] for ident in ('one','two')})
            write_json(root/'frozen.json',evidence)
            source=dict(project='author',outline=outline,assets=[],templateWorkspace=False,evidenceFile='frozen.json',evidenceSha256=sha256(root/'frozen.json'),direction=dict(visualStyle='editorial',pages=[dict(slideId=ident,template='',imagePrompt='') for ident in ('one','two')]))
            receipts={}
            def step(job,name,title,fn,files,mutates):
                if name not in receipts:receipts[name]=fn()
                return receipts[name]
            bench=SimpleNamespace(root=root,_step=step,store=SimpleNamespace(update=lambda *a,**k:None))
            ctx=ToolContext(bench,{'id':'run'},'create',root/'local',GoalRequest(goal='核对原文并改善第二页'),{},read_json(root/'project.json'),dict(studioContextVersion=2,studioDeliveryVersion=1,config={'python':'python'}),None,lambda _:None)
            def page(ident,**values):return dict(slideId=ident,summary='已检查',redesign=False,instruction='',issues=[],sourceQueries=[],**values)
            first=dict(overall='回查预算并改第二页',pages=[page('one')|dict(sourceQueries=[dict(sourceId='brief',blockId='b1',query='135万元 尚未实施')]),page('two')|dict(redesign=True,instruction='清楚表达证据与行动',issues=[dict(severity='warning',problem='关系不清',fix='重排关系图')])])
            factual=dict(overall='预算与限定正确',pages=[page('one')])
            seen=[]
            outputs=iter([first,factual,dict(designExplanation='重排关系图',svg=svg),dict(overall='已改善',pages=[page('two')])])
            def invoke(*args):seen.append((args[2],len(args[5] or []) if len(args)>5 else 0));return next(outputs)
            exported=dict(buildId='fixture',renderer='Microsoft PowerPoint',images=str(images),officeReport='office/render/report.json',quality={'issues':[]})
            with patch('pptflow.agent.upstream_studio.invoke',side_effect=invoke),patch('pptflow.agent.upstream_studio.export_native',return_value=root/'deck.pptx'),patch('pptflow.office_bridge.import_pptx',return_value={}),patch('pptflow.agent.upstream_studio.rendered_pages',return_value=exported),patch('pptflow.agent.upstream_studio.run'):
                result=studio(ctx,source)
            report=read_json(root/result['polishReport'])
            self.assertEqual(set(report['reviews']),{'one','two'})
            self.assertEqual(report['remainingIssues'],[])
            self.assertEqual(seen[0][0]['deliveryEvidence']['export']['status'],'unverified')
            passage=seen[1][0]['sourceLookups']['one'][0]['passages'][0]
            self.assertEqual(passage['text'],'预算135万元，尚未实施。')
            self.assertEqual(seen[-1][0]['scope'],['two'])
            self.assertEqual(seen[-1][1],2)
            self.assertEqual(report['sourceLookups']['one'][0]['status'],'found')
            saved_source=read_json(root/'upstream-authoring/current.json')
            self.assertEqual(saved_source['sourceLookups']['one'][0]['status'],'found')


if __name__=='__main__':unittest.main()
