"""Long-source coverage, reusable readings and canonical production-stage events."""
import json
from urllib.error import HTTPError
from io import BytesIO
from test_agent_goal import GoalFixture
from pptflow.planning.materials import material_context
from pptflow.runtime import read_json,sha256
from pptflow.agent.stage_methods import method_context
from pptflow.agent.skills import load_bundle
from pptflow.agent.progress import execution_state


class SourceReading(GoalFixture):
    def test_docx_embedded_image_is_published_with_source_and_usable_asset(self):
        from zipfile import ZipFile
        from PIL import Image
        from pptflow.agent.upstream_studio import assets_context,materialize_images
        image=BytesIO();Image.new('RGB',(12,8),'blue').save(image,format='PNG')
        data=BytesIO()
        with ZipFile(data,'w') as archive:
            archive.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>产品界面</w:t></w:r></w:p></w:body></w:document>')
            archive.writestr('word/media/image1.png',image.getvalue())
        bench=self.bench();bench.submit('upload',sha256(self.root/'project.json'),data.getvalue(),'source.docx','source','原始文档')
        self.assertEqual(self.wait(bench)['status'],'completed')
        spec=read_json(self.root/'project.json');asset=spec['assetManifest']['assets'][0]
        self.assertEqual(asset['locator']['paragraph'],'word/media/image1.png')
        self.assertEqual(asset['sourceId'],'source')
        from types import SimpleNamespace
        assets=assets_context(SimpleNamespace(root=self.root))
        self.assertIn('data:image/png;base64,',materialize_images('<svg xmlns="http://www.w3.org/2000/svg"><image href="asset:source-image1"/></svg>',assets))

    def test_page_materials_find_long_block_tail_and_keep_original_location(self):
        from pptflow.planning.pages import page_materials
        text='背景说明与一般介绍。'*700+'最终预算为73万元，启动时间为2027年3月，试点地点滨河园。'
        spec=self.source_spec(text)
        result=page_materials(spec,dict(title='滨河园73万元预算',objective='2027年3月启动安排',bullets=[]))
        self.assertTrue(all(t in json.dumps(result,ensure_ascii=False) for t in ('73万元','2027年3月','滨河园')))
        for block in result[0]['blocks']:
            start=block['characterOffset'];self.assertEqual(block['text'],text[start:start+len(block['text'])]);self.assertEqual(block['locator'],{'paragraph':'p1'})
        self.assertLessEqual(sum(len(json.dumps(b,ensure_ascii=False)) for b in result[0]['blocks']),14000)

    def source_spec(self,text):
        return dict(sources=[dict(sourceId='source',origin='合成资料',path='long.txt')],documents=[dict(sourceId='source',blocks=[dict(blockId='b1',kind='text',text=text,locator={'paragraph':'p1'})])],datasets=[],assetManifest={'assets':[]})

    def test_long_paragraph_keeps_ending_and_reports_partial_block_omission(self):
        text='前'*9000+'后文关键结论'
        doc=material_context(self.source_spec(text))['documents'][0]
        self.assertEqual(''.join(b['text'] for b in doc['blocks']),text)
        self.assertEqual(doc['omittedCharacters'],0)
        doc=material_context(self.source_spec('前'*30000))['documents'][0]
        self.assertEqual((doc['readCharacters'],doc['omittedCharacters'],doc['omittedBlocks']),(26000,4000,1))

    def test_failed_second_reading_resumes_first_receipt_and_includes_tail(self):
        bench=self.bench();text='开头证据。'+'背景'*14000+'末尾唯一结论：预算为73万元。'
        bench.submit('upload',sha256(self.root/'project.json'),text.encode(),'long.txt','source','合成长资料')
        self.assertEqual(self.wait(bench)['status'],'completed')
        spec=read_json(self.root/'project.json');id=spec['documents'][0]['blocks'][0]['blockId']
        first=dict(summary='背景材料',findings=[dict(blockId=id,quote='开头证据',point='保留原始范围')],limitations=[])
        seen=[]
        failure=HTTPError(self.model.connection[0].endpoint,524,'timeout',{},BytesIO(b'{}'))
        from unittest.mock import patch
        values=iter([first,failure])
        def fail(config,payload,key,timeout):
            seen.append(json.loads(payload['messages'][1]['content'])['context']);value=next(values)
            if isinstance(value,Exception):raise value
            return json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content=json.dumps(value)))])),200,'fixture'
        with patch('pptflow.providers.text.send_model',side_effect=fail):
            job=bench.submit('outline-create',sha256(self.root/'project.json'),json.dumps(dict(brief=spec['brief'],instruction='聚焦预算',pageCount=1)).encode(),'','','');self.assertEqual(self.wait(bench)['status'],'failed')
        notes=list((self.root/'.pptflow/material-readings').rglob('notes.json'));self.assertEqual(len(notes),1);before=notes[0].read_bytes()
        second=dict(summary='末尾预算',findings=[dict(blockId=id,quote='预算为73万元',point='预算73万元')],limitations=[])
        content=dict(title='预算',brief=spec['brief'],narrative='预算与范围',pages=[dict(slideId='budget',title='预算为73万元',objective='说明预算',bullets=['预算为73万元'],sourceIds=['source'])])
        following=[]
        with self.send([second,dict(message='已读取全文并生成大纲',outline=content)],following):
            bench.resume_task(job['id']);result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(notes[0].read_bytes(),before)
        self.assertEqual(len(following),2)
        materials=following[-1]['materials'];self.assertEqual(materials['sourceCoverage'][0]['readCharacters'],len(text))
        self.assertIn('73万元',json.dumps(materials,ensure_ascii=False))

    def test_planning_loads_reference_text_and_progress_keeps_canonical_stages(self):
        methods=method_context('outline')
        self.assertEqual([p['path'] for p in methods['upstreamReferences']],['references/plan-core.md','references/strategist.md'])
        self.assertIn('Communication Contract',methods['upstreamReferences'][0]['text'])
        bench=self.bench();metadata={'skillBundle':load_bundle('presentation@14').model_dump(mode='json')}
        job,lease=bench.store.create(self.root,'stage-audit','stage-audit','agent',sha256(self.root/'project.json'),json.dumps(dict(mode='create')).encode(),metadata,'开始')
        try:
            for stage in ('production','design','production','refinement','delivery'):
                bench.store.update(self.root,job['id'],'stage.'+stage,stage=stage,progress=dict(stageId=stage,status='running'))
            bench.store.update(self.root,job['id'],status='completed')
            state=execution_state(bench.store,self.root,job['id'])
            self.assertEqual([s['stageId'] for s in state['stages']],['design','production','refinement','delivery'])
            self.assertTrue(all(s['status']=='unknown' and s['skills'] for s in state['stages']))  # Stage-start events alone are not completion receipts.
        finally:lease.close()

    def test_invalid_quote_gets_one_focused_correction(self):
        bench=self.bench();text='开头证据。'+'背景'*14000+'末尾结论。'
        bench.submit('upload',sha256(self.root/'project.json'),text.encode(),'quote.txt','source','合成引用验证');self.assertEqual(self.wait(bench)['status'],'completed')
        spec=read_json(self.root/'project.json');id=spec['documents'][0]['blocks'][0]['blockId']
        def notes(quote):return dict(summary='资料概览',findings=[dict(blockId=id,quote=quote,point='来源内容')],limitations=[])
        content=dict(title='引用核对',brief=spec['brief'],narrative='说明原文',pages=[dict(slideId='one',title='资料要点',objective='说明证据',bullets=['原文要点'],sourceIds=['source'])])
        seen=[]
        with self.send([notes('不存在的原文'),notes('开头证据'),notes('末尾结论'),dict(message='已核对引用',outline=content)],seen):
            bench.submit('outline-create',sha256(self.root/'project.json'),json.dumps(dict(brief=spec['brief'],pageCount=1)).encode(),'','','');result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result);self.assertIn('correction',seen[1]);self.assertEqual(len(seen),4)
