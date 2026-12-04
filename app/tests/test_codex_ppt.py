"""Targeted transport/scope tests; real model validation is a separate workbench run."""
import io,json,os,unittest
from types import SimpleNamespace
from unittest.mock import patch
from pptflow.mcp import serve_stdio
from pptflow.agent.codex_driver import returned_usage,chat_tool_images,Broker
from pptflow.agent.codex_tools import PptTools,PatchInput,validate_asset_links,inline_schema,PageInput,ContextInput
from pptflow.agent.goal import GoalRequest


class CodexPpt(unittest.TestCase):
    def test_new_catalog_describes_line_and_period_after_schema_expansion(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            ctx=SimpleNamespace(folder=Path(directory),request=GoalRequest(goal='one',mode='create'),metadata={'contextContractVersion':2,'outlineSnapshot':{'outline':{'pages':[{'slideId':'P03'}]}}})
            tools=PptTools(ctx);catalog={v['name']:v for v in tools.catalog()}
            self.assertIn('data-workbench-object',catalog['ppt_write_page']['description'])
            self.assertIn('chartType',catalog['ppt_write_page']['description'])
            period=catalog['ppt_map_data']['inputSchema']['properties']['datasets']['items']['properties']['period']
            self.assertIn('shared by every',period['description'])

    def test_compact_contract_example_materializes_native_line_chart(self):
        import tempfile
        from pathlib import Path
        from pptflow.agent.codex_tools import WORKBENCH_AUTHORING
        from pptflow.agent.native_workspace import materialize_objects,xml
        from pptflow.runtime import runtime
        contract=WORKBENCH_AUTHORING['chart'];item=dict(contract['nativeObject'],dataRef='sample')
        source='<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720" lang="zh-CN"><rect width="1280" height="720" fill="#fff"/>'+contract['marker']+'</svg>'
        page=PageInput(slideId='P03',designExplanation='折线图',svg=source,nativeObjects=[item])
        dataset=dict(datasetId='sample',categories=['4月','5月'],categoryLabel='月份',series=[dict(name='完成',values=[288,320])],unit='件',period=None,synthetic=True)
        with tempfile.TemporaryDirectory() as directory:
            result=materialize_objects(page.svg,page.nativeObjects,[dataset],Path(directory),runtime())
            self.assertFalse(xml(result).xpath('//*[@data-workbench-object]'))
            self.assertIn('data-pptx',result)

    def test_compact_contract_is_bounded_and_legacy_remains_paginated(self):
        from pptflow.agent.codex_context import context_part,CONTEXT_BYTES
        from pptflow.agent.codex_tools import WORKBENCH_AUTHORING
        from pptflow.agent.studio_context import authoring_methods
        compact=json.dumps(WORKBENCH_AUTHORING,ensure_ascii=False,separators=(',',':')).encode()
        self.assertLess(len(compact),CONTEXT_BYTES)
        old=authoring_methods('editorial',data=True)['data'];first=context_part('method',old)
        self.assertIsNotNone(first['nextOffset']);chunks=[first['text']];offset=first['nextOffset']
        while offset is not None:
            part=context_part('method',old,offset);chunks.append(part['text']);offset=part['nextOffset']
        self.assertEqual(json.loads(''.join(chunks)),old)
        self.assertIn('data-workbench-object',WORKBENCH_AUTHORING['chart']['marker'])

    def test_review_accepts_existing_host_warning_vocabulary(self):
        from pptflow.agent.codex_reviews import ReviewFinding
        value=ReviewFinding(slideId='P01',category='existing_out_of_scope',severity='warning',problem='existing frame warning',fix='preserve scope')
        self.assertEqual((value.category,value.severity),('delivery','advisory'))
        with self.assertRaises(ValueError):ReviewFinding(category='unknown',severity='warning',problem='x',fix='x')
    def test_module_bounds_overlap_is_advisory_but_real_errors_remain(self):
        from pptflow.agent.upstream_studio import classify_svg_gate
        overlap='g1 overlaps g2; keep ordinary direct-root module zones disjoint beyond tolerance'
        invalid='Invalid chart data reference'
        report=dict(summary=dict(errors=1),categories=dict(blocking=dict(count=2,issues=[dict(file='a.svg',message=overlap),dict(file='a.svg',message=invalid)])),files=[dict(errors=[overlap,invalid],warnings=[])])
        result=classify_svg_gate(report)
        self.assertEqual(result['categories']['blocking']['issues'],[dict(file='a.svg',message=invalid)])
        self.assertEqual(result['summary']['errors'],1)
        self.assertEqual(report['categories']['blocking']['count'],2)

    def test_mcp_patch_decodes_object_strings_but_keeps_literal_text(self):
        from pptflow.agent.codex_tools import patch_operations
        request=PatchInput(operations=[dict(slideId='P03',elementId='headline',op='setBox',value='{"w":850}'),dict(slideId='P03',elementId='headline',op='setText',value='{"w":850}')])
        result=patch_operations(request);self.assertEqual(result[0]['value'],dict(w=850));self.assertEqual(result[1]['value'],'{"w":850}')
        tools=object.__new__(PptTools);tools.calls={'ppt_patch':(PatchInput,'patch',None)}
        schema=tools.catalog()[0]['inputSchema']['properties']['operations']['items']['properties']['value']
        self.assertEqual(schema['type'],'string');self.assertNotIn('anyOf',schema)
        with self.assertRaisesRegex(ValueError,'JSON object'):patch_operations(PatchInput(operations=[dict(slideId='P03',elementId='headline',op='setBox',value='850')]))

    def test_context_object_selectors_notes_and_pagination(self):
        import tempfile
        from copy import deepcopy
        from pathlib import Path
        spec=dict(deck=dict(slides=[dict(slideId='P01',headline='标题',notes='页面备注',elements=[
            dict(id='headline',type='text',text='完整标题',style='heading',boxPt=dict(x=1,y=2,w=3,h=4)),
            dict(id='trend',type='chart',text='预约趋势',boxPt=dict(x=5,y=6,w=7,h=8)),
            dict(id='long',type='text',text='分页内容🙂'*1500)])]),theme=dict(textStyles={'heading':dict(fontSize=24)}))
        template=dict(sourceSlide=9,textRoles={'84':'metric-value','85':'body'},texts=[
            dict(shapeId=84,text='87.0%',groupPath=[89,82],boxPt=dict(x=91,y=140,w=92,h=48)),
            dict(shapeId=85,text='说明',groupPath=[89,82],boxPt=dict(x=91,y=218,w=232,h=65))])
        tools=object.__new__(PptTools);tools.pages=[dict(slideId='P01',title='冻结标题',notes='冻结备注')]
        tools.native_template=True;tools.pack={'id':'synthetic'}
        with tempfile.TemporaryDirectory() as directory:
            tools.folder=Path(directory)/'authoring';tools.ctx=SimpleNamespace(root='unused',request=GoalRequest(goal='edit',mode='improve'),metadata={})
            with patch('pptflow.agent.codex_tools.load_project',return_value=SimpleNamespace(model_dump=lambda **_:deepcopy(spec))),patch('pptflow.agent.template_adaptation.catalog',return_value=[template]):
                query=lambda **kwargs:tools.context(ContextInput(**kwargs))
                self.assertEqual(query(slideId='P01',role='chart')['objects'][0]['elementId'],'trend')
                title=query(slideId='P01',role='title')['objects'][0]
                self.assertEqual(title['patchAddress'],dict(slideId='P01',elementId='headline'))
                self.assertEqual(title['style'],dict(fontSize=24))
                self.assertEqual(query(slideId='P01',elementId='trend',text='趋势')['objects'][0]['elementId'],'trend')
                self.assertEqual(query(slideId='P01',elementId='missing')['objects'],[])
                original=query(sourceSlide=9,shapeId=84,text='87',role='metric-value')
                self.assertEqual(original['texts'][0]['groupPath'],[89,82])
                self.assertEqual(query(sourceSlide=9,shapeId=84,role='body')['texts'],[])
                parts=[];offset=0
                while True:
                    part=query(slideId='P01',elementId='long',offset=offset)
                    parts.append(part['text'])
                    if part['nextOffset'] is None:break
                    offset=part['nextOffset']
                self.assertEqual(json.loads(''.join(parts))['objects'][0]['text'],spec['deck']['slides'][0]['elements'][2]['text'])
                spec['deck']['slides'][0]['elements'][2]['text']='短正文'
                page=query(slideId='P01')
                self.assertNotIn('notes',page['outline']);self.assertTrue(page['outline']['notesPresent'])
                self.assertNotIn('notes',page['slide']);self.assertTrue(page['slide']['notesPresent'])
                full=query(slideId='P01',includeNotes=True)
                self.assertEqual(full['outline']['notes'],'冻结备注')
                self.assertEqual(full['slide']['notes'],'页面备注')

    def test_context_fragments_preserve_every_utf8_character(self):
        from pptflow.agent.codex_context import context_part,CONTEXT_BYTES
        source={'原文':'逐字核对🙂\n'*3000};offset=0;parts=[]
        while True:
            result=context_part('source',source,offset);parts.append(result['text'])
            self.assertLessEqual(len(result['text'].encode('utf-8')),CONTEXT_BYTES)
            if result['nextOffset'] is None:break
            self.assertGreater(result['nextOffset'],offset);offset=result['nextOffset']
        self.assertEqual(json.loads(''.join(parts)),source)
        with self.assertRaisesRegex(ValueError,'nextOffset'):context_part('source',source,3)

    def test_create_overview_omits_large_manuals_and_returns_frozen_unbuilt_page(self):
        import tempfile
        from pathlib import Path
        tools=object.__new__(PptTools);tools.pages=[dict(slideId='P01',title='冻结标题',notes='原文备注')];tools.theme={}
        spec=dict(deck=dict(slides=[]),sources=[],documents=[dict(text='large'*20000)],datasets=[],assetManifest=dict(assets=[]))
        with tempfile.TemporaryDirectory() as directory:
            tools.folder=Path(directory)/'authoring';tools.ctx=SimpleNamespace(folder=Path(directory),request=GoalRequest(goal='create',mode='create'),root='unused',metadata={})
            with patch('pptflow.agent.codex_tools.load_project',return_value=SimpleNamespace(model_dump=lambda **_:spec)):
                overview=tools.context(ContextInput());page=tools.context(ContextInput(slideId='P01'))
            self.assertNotIn('project',overview);self.assertNotIn('documents',overview)
            tools.ctx.metadata['contextContractVersion']=2
            with patch('pptflow.agent.codex_tools.load_project',return_value=SimpleNamespace(model_dump=lambda **_:spec)):
                compact=tools.context(ContextInput())
            self.assertIsInstance(compact,dict);self.assertIn('authoringContract',compact);self.assertNotEqual(compact.get('format'),'json-fragment')
            self.assertEqual(page['outline']['title'],'冻结标题');self.assertIsNone(page['slide'])

    def test_stage_review_keeps_rounds_and_binds_only_current_image_evidence(self):
        import tempfile
        from pathlib import Path
        from pptflow.agent.codex_reviews import record_review,StageReview
        from pptflow.runtime import write_json,sha256,read_json
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);folder=root/'codex';(root/'project.json').write_text('{}');(root/'page.png').write_bytes(b'page')
            ctx=SimpleNamespace(root=root,folder=folder,metadata={'model':{'model':'test'},'outlineSnapshot':{}})
            write_json(folder/'published.json',dict(buildId='new',projectToken=sha256(root/'project.json')))
            write_json(folder/'tools/1/output.json',dict(buildId='new',slideId='P03',imageFile='page.png',sha256=sha256(root/'page.png')))
            write_json(folder/'tools/2/output.json',dict(buildId='old',slideId='P04',imageFile='page.png',sha256=sha256(root/'page.png')))
            spec=SimpleNamespace(model_dump=lambda **_:dict(deck=dict(slides=[dict(slideId='P03'),dict(slideId='P04')])))
            with patch('pptflow.agent.codex_reviews.load_project',return_value=spec):
                review=StageReview(stageId='refinement',round=1,summary='已查看目标页',reviewedSlides=['P03'])
                record_review(ctx,review);saved=read_json(folder/'reviews/refinement-001.json')
                self.assertEqual(list(saved['pageImagesRead']),['P03']);self.assertEqual(saved['status'],'passed')
                self.assertTrue(record_review(ctx,review)['reused']);self.assertEqual(len(list((folder/'reviews').glob('*.json'))),1)
                (root/'project.json').write_text('{"changed":true}')
                record_review(ctx,review.model_copy(update={'round':2}))
                self.assertFalse(read_json(folder/'reviews/refinement-002.json')['buildCurrent'])
                self.assertEqual(read_json(folder/'reviews/refinement-002.json')['pageImagesRead'],{})
                next_round=record_review(ctx,review.model_copy(update={'summary':'新一轮复查','round':1}))
                self.assertEqual(next_round['round'],3);self.assertTrue((folder/'reviews/refinement-001.json').is_file())

    def test_scoped_edit_context_omits_unrelated_objects_and_authoring_manuals(self):
        spec=dict(deck=dict(slides=[dict(slideId='P03',headline='趋势',elements=[dict(type='chart',dataRef='trend',boxPt=dict(x=10,y=20,w=300,h=200))]),
            dict(slideId='P04',headline='其他页',elements=[dict(type='chart',dataRef='other')])]),
            datasets=[dict(datasetId='trend'),dict(datasetId='other')],assetManifest=dict(assets=[]))
        tools=object.__new__(PptTools)
        tools.ctx=SimpleNamespace(root='unused',request=GoalRequest(goal='只改标题',driver='codex',reviewSlides=['P03']))
        with patch('pptflow.agent.codex_tools.load_project',return_value=SimpleNamespace(model_dump=lambda **_:spec)):
            value=tools.context(ContextInput())
        self.assertEqual([p['slideId'] for p in value['project']['deck']['slides']],['P03'])
        self.assertEqual(value['project']['datasets'],[dict(datasetId='trend')])
        self.assertEqual(value['project']['deck']['slides'][0]['elements'][0]['boxPt'],dict(x=10,y=20,w=300,h=200))
        self.assertNotIn('methods',value)
        self.assertEqual(len(spec['deck']['slides']),2)

    def test_mcp_images_use_user_multimodal_parts_after_all_tool_replies(self):
        source=[dict(role='assistant',tool_calls=[dict(id='a'),dict(id='b')]),
            dict(role='tool',tool_call_id='a',content=[dict(type='text',text='page'),dict(type='image_url',image_url=dict(url='data:image/png;base64,abc'))]),
            dict(role='tool',tool_call_id='b',content='other result')]
        result=chat_tool_images(source)
        self.assertEqual([m['role'] for m in result],['assistant','tool','tool','user'])
        self.assertEqual(result[1]['content'],'page')
        self.assertEqual(result[-1]['content'][-1]['type'],'image_url')
        self.assertIsInstance(source[1]['content'],list)

    def test_mcp_schema_exposes_nested_native_chart_contract_without_refs(self):
        from pptflow.agent.codex_tools import DataMapInput
        with self.assertRaises(ValueError):DataMapInput(datasets=[])
        self.assertIn('datasets',inline_schema(DataMapInput.model_json_schema())['required'])
        schema=inline_schema(PageInput.model_json_schema())
        item=schema['properties']['nativeObjects']['items']
        self.assertIn('kind',item['required'])
        self.assertEqual(item['properties']['box']['required'],['x','y','w','h'])
        self.assertNotIn('$ref',json.dumps(schema))

    def test_svg_assets_cannot_read_arbitrary_paths_or_fetch_remote_files(self):
        validate_asset_links('<svg xmlns="http://www.w3.org/2000/svg"><image href="asset:scene"/></svg>')
        for href in ('https://example.com/photo.png','file:///C:/private.txt','C:/private.png'):
            with self.assertRaises(ValueError):validate_asset_links('<svg xmlns="http://www.w3.org/2000/svg"><image href="'+href+'"/></svg>')

    def test_stdio_handshake_and_unknown_method_are_valid_jsonrpc(self):
        incoming='\n'.join(json.dumps(v) for v in [
            dict(jsonrpc='2.0',id=1,method='initialize',params=dict(protocolVersion='2024-11-05')),
            dict(jsonrpc='2.0',method='notifications/initialized'),
            dict(jsonrpc='2.0',id=2,method='unknown')])
        output=io.StringIO()
        with patch.dict(os.environ,{'PPTFLOW_CODEX_TOKEN':'local-test-only'}),patch('sys.stdin',io.StringIO(incoming)),patch('sys.stdout',output):
            serve_stdio('http://127.0.0.1:12345')
        messages=[json.loads(v) for v in output.getvalue().splitlines()]
        self.assertEqual(len(messages),2)
        self.assertEqual(messages[0]['result']['capabilities'],{'tools':{}})
        self.assertEqual(messages[1]['error']['code'],-32601)
        with self.assertRaises(ValueError):serve_stdio('https://example.com')

    def test_usage_retains_supplier_fields_without_inventing_missing_cache(self):
        raw=b'data: {"choices":[]}\n\ndata: {"usage":{"prompt_tokens":10,"completion_tokens":2,"total_tokens":12}}\n\ndata: [DONE]\n'
        self.assertEqual(returned_usage(raw),dict(prompt_tokens=10,completion_tokens=2,total_tokens=12))
        self.assertIsNone(returned_usage(b'data: [DONE]\n'))

    def test_old_requests_keep_old_driver_and_scoped_patch_cannot_touch_another_page(self):
        self.assertEqual(GoalRequest(goal='new').model_dump(mode='json')['driver'],'codex')
        self.assertEqual(GoalRequest(goal='new',driver='codex').driver,'codex')
        tools=object.__new__(PptTools)
        tools.ctx=SimpleNamespace(root='unused',request=GoalRequest(goal='edit P03',mode='improve',driver='codex',reviewSlides=['P03']),metadata={})
        spec=SimpleNamespace(model_dump=lambda **_:dict(deck=dict(revision=1)))
        with patch('pptflow.agent.codex_tools.load_project',return_value=spec):
            with self.assertRaisesRegex(ValueError,'outside requested pages'):
                tools.patch(PatchInput(operations=[dict(slideId='P04',elementId='headline',op='setText',value='wrong page')]))
        shared=dict(deck=dict(revision=1,slides=[dict(slideId=s,elements=[dict(id='chart',type='chart',dataRef='shared')]) for s in ('P03','P04')]))
        with patch('pptflow.agent.codex_tools.load_project',return_value=SimpleNamespace(model_dump=lambda **_:shared)):
            with self.assertRaisesRegex(ValueError,'Shared chart data'):
                tools.patch(PatchInput(operations=[dict(slideId='P03',elementId='chart',op='updateData',value=dict(categories=['new']))]))


if __name__=='__main__':unittest.main()
