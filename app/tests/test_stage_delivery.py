"""Focused checks for content stages, document intake and recoverable native editing."""
import json
from copy import deepcopy
from test_agent_goal import GoalFixture
from pptflow.runtime import read_json,sha256,write_json
from pptflow.agent.stage_methods import method_context,production_bundle
from pptflow.planning.draft import read_outline
from pptflow.editor import edit_slides,replay_history,history_state
from pptflow.revision import prepare_revision
from pptflow.agent.mutation import commit_project


class StageDelivery(GoalFixture):
    def test_review_source_context_matches_authoring_without_repeating_long_text(self):
        from pptflow.planning.pages import page_materials,page_source_context
        spec=dict(sources=[dict(sourceId='demo',path='materials/社区资料.txt')],documents=[dict(sourceId='demo',blocks=[dict(blockId='b1',kind='paragraph',text='预算135万元，尚未实施。',locator=dict(paragraphId='p1'))])])
        page=dict(slideId='P01',title='预算',objective='核对预算',bullets=['135万元'],sourceIds=['demo'])
        authored=page_materials(spec,page);review=page_source_context(spec,page)
        self.assertEqual(authored[0]['sourceName'],review[0]['sourceName'])
        self.assertEqual(review[0]['sourceName'],'社区资料.txt')
        self.assertEqual(review[0]['blocks'][0]['locator'],dict(paragraphId='p1'))
        self.assertNotIn('text',review[0]['blocks'][0])

    def test_interrupted_template_review_recovers_source_without_overwriting_user_changes(self):
        from types import SimpleNamespace
        from pptflow.agent.upstream_studio import source_snapshot
        source=dict(projectToken='old-token',project='upstream-authoring/recovered',templatePack={'id':'private-example'})
        write_json(self.root/'upstream-authoring/current.json',source)
        write_json(self.root/'ai-runs/run/upstream-studio/run-source.json',dict(projectToken=sha256(self.root/'project.json'),source=source))
        ctx=SimpleNamespace(root=self.root,job={'id':'run'})
        self.assertEqual(source_snapshot(ctx),source)
        spec=read_json(self.root/'project.json');spec['deck']['slides'][0]['headline']='用户之后的修改';write_json(self.root/'project.json',spec)
        self.assertIsNone(source_snapshot(ctx))

    def test_incomplete_creation_is_resumable_not_completed(self):
        from unittest.mock import patch
        from pptflow.agent.progress import execution_state
        bench=self.bench()
        with patch('pptflow.agent.goal.run_goal',return_value=dict(status='incomplete_deck',summary='占位稿不能交付',buildId=None)):
            job=bench.submit('agent',sha256(self.root/'project.json'),json.dumps(dict(goal='制作完整文稿',mode='create')).encode(),'','','');result=self.wait(bench)
        self.assertEqual(result['status'],'interrupted');self.assertTrue(execution_state(bench.store,self.root,job['id'])['canResume'])

    def test_placeholder_build_does_not_match_saved_creation_outline(self):
        from pptflow.agent.goal import matches_saved_outline
        spec=read_json(self.root/'project.json');metadata=dict(outlineSnapshot=dict(outline=dict(pages=[dict(slideId='P01'),dict(slideId='P02')])))
        self.assertFalse(matches_saved_outline(metadata,spec))
        spec['deck']['slides']=[dict(slideId='P01'),dict(slideId='P02')];self.assertTrue(matches_saved_outline(metadata,spec))
        spec['deck']['slides'].reverse();self.assertFalse(matches_saved_outline(metadata,spec))

    def post(self,bench,action,body):
        bench.submit(action,sha256(self.root/'project.json'),json.dumps(body).encode(),'','','')
        result=self.wait(bench);self.assertEqual(result['status'],'completed',result);return result

    def test_outline_chat_save_and_relevant_methods(self):
        bench=self.bench();brief=read_json(self.root/'project.json')['brief']
        bench._model_key=lambda *_:'offline-fixture'  # send_model is mocked below
        content=dict(title='资料演示',brief=brief,narrative='从问题到方案',pages=[dict(slideId='page_one',title='问题',objective='说明问题',bullets=['现状'])])
        seen=[]
        with self.send([dict(message='已生成大纲',outline=content)],seen):self.post(bench,'outline-create',dict(brief=brief,pageCount=1))
        self.assertEqual(read_outline(self.root)['revision'],1)
        self.assertEqual(seen[0]['pageCount'],1)
        self.assertEqual(seen[0]['assignment']['skills'],['ppt-content-plan@4'])
        self.assertEqual(seen[0]['assignment']['role'],'outline')
        self.assertNotIn('currentOutline',seen[0]);self.assertNotIn('conversation',seen[0])
        revised=deepcopy(content);revised['pages'][0]['title']='用户修改后的问题'
        with self.send([dict(message='已更新标题',outline=revised)],seen):self.post(bench,'outline-chat',dict(outlineRevision=1,message='修改标题'))
        self.assertEqual(seen[1]['assignment']['skills'],['ppt-outline-dialog@3'])
        self.assertEqual(seen[1]['currentOutline']['pages'][0]['title'],'问题')
        self.assertNotIn('upstreamReferences',seen[1]['methods'])
        from pptflow.agent.inspection import task_trace
        trace=task_trace(bench.store,self.root,bench.job['id'])
        self.assertEqual(trace['executionFlow']['driverTitle'],'独立大纲 Agent')
        self.assertEqual(trace['outlineOrder']['baseRevision'],1)
        revised['pages'][0]['bullets']=['人工保存']
        self.post(bench,'outline-save',dict(outlineRevision=2,outline=revised))
        self.assertEqual(read_outline(self.root)['revision'],3)
        self.assertEqual(read_outline(self.root)['skills'],[])
        self.assertEqual(read_outline(self.root)['outline']['pages'][0]['bullets'],['人工保存'])
        self.assertEqual(len(read_outline(self.root)['messages']),5)
        self.assertTrue((self.root/'outlines/0001/outline.json').is_file())
        stages=production_bundle('presentation@7')['workflow']['stages']
        self.assertNotIn('outline',[s['stageId'] for s in stages]);self.assertTrue(method_context('refine')['skills'])

    def test_text_docx_pptx_intake_retains_locations(self):
        from pptflow.ingest.documents import extract_document
        from pptflow.contracts import DocIR
        from zipfile import ZipFile
        from pptflow import native
        text=self.base/'资料.txt';text.write_text('项目问题\n\n解决方案',encoding='utf-8')
        docx=self.base/'资料.docx'
        with ZipFile(docx,'w') as z:z.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>文档段落</w:t></w:r></w:p></w:body></w:document>')
        deck=native.create();page=native.add_slide(deck);native.add_text(page,'原幻灯片文字',[30,30,500,50]);pptx=native.save(deck,self.base/'资料.pptx')
        for file,expected in [(text,'项目问题'),(docx,'文档段落'),(pptx,'原幻灯片文字')]:
            document=DocIR.model_validate(extract_document(file,'source')['document'])
            self.assertIn(expected,document.blocks[0].text);self.assertTrue(document.blocks[0].locator.paragraph)

    def test_history_page_management_and_native_chart_table_edits(self):
        original=read_json(self.root/'project.json');count=len(original['deck']['slides'])
        result=edit_slides(self.root,dict(action='duplicate',slideId='cover'));copy=result['selectedSlideId']
        self.assertEqual(len(read_json(self.root/'project.json')['deck']['slides']),count+1)
        replay_history(self.root);self.assertEqual(len(read_json(self.root/'project.json')['deck']['slides']),count)
        self.assertTrue(history_state(self.root)['canRedo']);replay_history(self.root,True)
        edit_slides(self.root,dict(action='move',slideId=copy,index=0))
        self.assertEqual(read_json(self.root/'project.json')['deck']['slides'][0]['slideId'],copy)
        edit_slides(self.root,dict(action='add',slideId=copy));self.assertFalse(history_state(self.root)['canRedo'])
        spec=read_json(self.root/'project.json');ops=[dict(slideId=copy,elementId='chart_new',op='addElement',value=dict(type='chart',chartType='bar',dataRef='data_new',boxPt=dict(x=80,y=180,w=400,h=200),dataset=dict(datasetId='data_new',categories=['甲','乙'],series=[dict(name='示例',values=[1,2])],unit='',synthetic=True)))]
        candidate,_=prepare_revision(spec,dict(baseRevision=spec['deck']['revision'],manual=True,operations=ops))
        commit_project(self.root,sha256(self.root/'project.json'),candidate)
        self.assertEqual(read_json(self.root/'project.json')['datasets'][0]['series'][0]['values'],[1,2])
        replay_history(self.root);self.assertFalse(read_json(self.root/'project.json')['datasets'])
        replay_history(self.root,True);self.assertTrue(read_json(self.root/'project.json')['datasets'])

    def test_repeated_typography_edits_update_the_same_object_style(self):
        spec=read_json(self.root/'project.json')
        def change(spec,size):return prepare_revision(spec,dict(baseRevision=spec['deck']['revision'],manual=True,operations=[dict(slideId='cover',elementId='headline',op='setStyle',value=dict(fontSize=size))]))[0]
        first=change(spec,30);second=change(first,36)
        title=next(e for e in second['deck']['slides'][0]['elements'] if e['id']=='headline')
        self.assertEqual(second['theme']['textStyles'][title['style']]['fontSize'],36)

    def test_delete_all_objects_produces_an_editable_blank_page(self):
        spec=read_json(self.root/'project.json');page=spec['deck']['slides'][0]
        operations=[dict(slideId=page['slideId'],elementId=e['id'],op='removeElement',value={}) for e in page['elements']]
        candidate,_=prepare_revision(spec,dict(baseRevision=spec['deck']['revision'],manual=True,operations=operations))
        self.assertEqual(candidate['deck']['slides'][0]['elements'],[])
