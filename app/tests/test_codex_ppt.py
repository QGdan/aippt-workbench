"""Targeted transport/scope tests; real model validation is a separate workbench run."""
import io,json,os,unittest
from types import SimpleNamespace
from unittest.mock import patch
from pptflow.mcp import serve_stdio
from pptflow.agent.codex_driver import returned_usage,chat_tool_images,Broker
from pptflow.agent.usage import RunLimit
from pptflow.agent.codex_tools import PptTools,PatchInput,validate_asset_links,inline_schema,PageInput,ContextInput
from pptflow.agent.goal import GoalRequest


class CodexPpt(unittest.TestCase):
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
            tools.folder=Path(directory)/'authoring';tools.ctx=SimpleNamespace(folder=Path(directory),request=GoalRequest(goal='create',mode='create'),root='unused')
            with patch('pptflow.agent.codex_tools.load_project',return_value=SimpleNamespace(model_dump=lambda **_:spec)):
                overview=tools.context(ContextInput());page=tools.context(ContextInput(slideId='P01'))
            self.assertNotIn('project',overview);self.assertNotIn('documents',overview)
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

    def test_provider_limit_is_rethrown_to_workbench_instead_of_generic_cli_failure(self):
        broker=object.__new__(Broker);broker.token='test';broker.fatal=None
        failure=RunLimit('limit')
        handler=SimpleNamespace(headers={'Authorization':'Bearer test','Content-Length':'2'},rfile=io.BytesIO(b'{}'),path='/v1/chat/completions')
        with patch.object(broker,'proxy',side_effect=failure):
            with self.assertRaises(RunLimit):broker.dispatch(handler)
        self.assertIs(broker.fatal,failure)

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
        self.assertNotIn('driver',GoalRequest(goal='old').model_dump(mode='json'))
        self.assertEqual(GoalRequest(goal='new',driver='codex').driver,'codex')
        tools=object.__new__(PptTools)
        tools.ctx=SimpleNamespace(root='unused',request=GoalRequest(goal='edit P03',mode='improve',driver='codex',reviewSlides=['P03']))
        spec=SimpleNamespace(model_dump=lambda **_:dict(deck=dict(revision=1)))
        with patch('pptflow.agent.codex_tools.load_project',return_value=spec):
            with self.assertRaisesRegex(ValueError,'outside requested pages'):
                tools.patch(PatchInput(operations=[dict(slideId='P04',elementId='headline',op='setText',value='wrong page')]))
        shared=dict(deck=dict(revision=1,slides=[dict(slideId=s,elements=[dict(id='chart',type='chart',dataRef='shared')]) for s in ('P03','P04')]))
        with patch('pptflow.agent.codex_tools.load_project',return_value=SimpleNamespace(model_dump=lambda **_:shared)):
            with self.assertRaisesRegex(ValueError,'Shared chart data'):
                tools.patch(PatchInput(operations=[dict(slideId='P03',elementId='chart',op='updateData',value=dict(categories=['new']))]))


if __name__=='__main__':unittest.main()
