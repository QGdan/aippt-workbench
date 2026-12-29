"""One disposable document, no model or cloud access. Exercise actual worker and import paths."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock,patch
from pptx import Presentation
from pptx.util import Pt

from pptflow.agent.chapter_data import collect
from pptflow.agent.chapter_session import scoped_context,ScopedTools
from pptflow.agent.codex_tools import PptTools,ContextInput
from pptflow.agent.goal import GoalRequest
from pptflow.agent.stage_methods import production_bundle
from pptflow.agent.tools import ToolContext
from pptflow.agent.worker_directory import route_methods
from pptflow.agent.library_tools import PrepareResourceV5
from pptflow.contracts import load_project
from pptflow.new_document import submit_document
from pptflow.office_bridge import import_pptx
from pptflow.production_scope import production_scope,local_output,scratch
from pptflow.runtime import read_json,write_json,sha256
from pptflow.template_library import pack_folder,manifests
from pptflow.workbench import start_project


class ProductionIsolation(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup)
        root=self.root=Path(tmp.name)/'source';start_project(root)
        spec=read_json(root/'project.json')
        for key in ('approved','unrelated'):
            file=root/'sources'/(key+'.csv');file.write_text('分类,数量(件)\n甲,3\n乙,9\n',encoding='utf8')
            spec['sources'].append(dict(sourceId=key,path='sources/'+file.name,sha256=sha256(file),origin='自测'))
        spec['datasets']=[dict(datasetId='private_series',categories=['甲'],series=[dict(name='数量',values=[1])],
            unit='件',synthetic=False,sourceRefs=[dict(sourceId='unrelated')])]
        spec['deck']['slides'][0]['headline']='OLD_DRAFT'
        write_json(root/'project.json',spec);self.before=sha256(root/'project.json')
        page=dict(slideId='cover',title='独立文稿',objective='说明变化',sourceIds=['approved'])
        draft=dict(outline=dict(title='文稿',brief=spec['brief'],pages=[page],narrative='摘要',limitations=['private_limit']),
            revision=1,messages=[dict(text='private_chat')],materialReading={'raw':'private_reading'},
            sourceFingerprint='test',updatedAt='now',runId='fixture',skills=[])
        write_json(root/'outlines/current.json',draft)
        meta=dict(skillBundle=production_bundle('presentation@84'),orchestration=dict(revision=7),
            outlineSnapshot=draft,layoutSelections={'cover':dict(sourceSlide=None)},contextContractVersion=4,
            executionRoute=dict(id='svg-native'),config={})
        request=GoalRequest(goal='自测',mode='create',firstDraftOnly=True,workflowRef='presentation@84',outlineRevision=1)
        bench=SimpleNamespace(root=root,store=Mock(),model=Mock(),_step=lambda j,n,t,fn,f,m:fn())
        self.ctx=ToolContext(bench,dict(id='local'),'codex',root/'run',request,{},spec,meta,None,lambda _:None)
        self.order=dict(id='30-chapter-001',role='chapter',skills=['ppt-data-bind','ppt-svg-author'],pages=['cover'],
                        assets=[],sources=['approved'],capabilities=['data'],style={})

    def test_worker_and_chart_import(self):
        child=scoped_context(self.ctx,self.order);tools=PptTools(child);tools.folder=child.folder/self.order['id']
        worker=ScopedTools(tools,self.order)
        for data in (child.metadata['outlineSnapshot'],child.spec,tools.context(ContextInput()),tools.context(ContextInput(slideId='cover'))):
            self.assertNotRegex(json.dumps(data),'private_|OLD_DRAFT|unrelated|resourceLibrary')
        for args in [dict(sourceId='unrelated'),dict(method='executor'),dict(assetId='not_registered'),dict(method='resources')]:
            with self.assertRaises(ValueError):worker.check('ppt_context',args)
        worker.call('ppt_skill_help',dict(skillRef='ppt-data-bind@1'),1)
        args=dict(skillRef='ppt-data-bind@1',tool='ppt_map_data',arguments=dict(datasets=[dict(sourceId='unrelated',
            categoryColumn=1,valueColumns=[2],firstDataRow=2,lastDataRow=3)]))
        with self.assertRaises(ValueError):worker.call('ppt_invoke_skill',args,2)
        args['arguments']['datasets'][0]['sourceId']='approved'
        worker.call('ppt_invoke_skill',args,3)
        row=tools.effective_spec()['datasets'][0]
        self.assertEqual(row['series'][0]['values'],[3,9]);self.assertEqual(sha256(self.root/'project.json'),self.before)
        self.assertEqual(collect(child.folder,[self.order],self.ctx.spec),[])
        file=tools.folder/'pages/cover/authored.json'
        write_json(file,dict(nativeObjects=[dict(dataRef='private_series')]))
        with self.assertRaises(ValueError):collect(child.folder,[self.order],self.ctx.spec)
        write_json(file,dict(nativeObjects=[dict(dataRef=row['datasetId'])]))
        rows=collect(child.folder,[self.order],self.ctx.spec);self.assertEqual(rows,[row])
        doc=Presentation();slide=doc.slides.add_slide(doc.slide_layouts[6])
        slide.shapes.add_textbox(Pt(10),Pt(10),Pt(400),Pt(60)).text='来源校验'
        native=child.folder/'draft.pptx';doc.save(native)
        with self.assertRaises(ValueError):import_pptx(self.root,native,'draft.pptx',staged_datasets=rows,page_identity=[])
        self.assertEqual(sha256(self.root/'project.json'),self.before)
        import_pptx(self.root,native,'draft.pptx',staged_datasets=rows)
        self.assertEqual(load_project(self.root).datasets[-1].datasetId,row['datasetId'])

    def test_bound_resource_session_closes_and_native_route_is_generic(self):
        meta=self.ctx.metadata;meta.update(resourcePlan=dict(pending=True,fixedReference='QA'),executionRoute=dict(id='template-fill'))
        order=dict(id='10-resources',role='resources',pages=['cover'],skills=['ppt-resources'])
        child=scoped_context(self.ctx,order);tools=PptTools(child);worker=ScopedTools(tools,order)
        self.assertNotIn('unrelated',json.dumps(child.spec));self.assertTrue(worker.catalog())
        with self.assertRaises(ValueError):worker.check('ppt_context',dict(method='resources',role='donors'))
        self.assertNotIn('transfers',tools.calls['ppt_prepare_resource'][0].model_fields)
        child.request=child.request.model_copy(update={'allowCrossFamilyMaterials':True})
        self.assertEqual(PptTools(child).calls['ppt_prepare_resource'][0],PrepareResourceV5)
        with patch('pptflow.agent.library_tools.prepare',return_value=dict(kind='resource-bound')):tools.prepare_resource(None)
        self.assertEqual(worker.catalog(),[])
        with self.assertRaises(ValueError):worker.check('ppt_context',{})
        meta['layoutSelections']['cover']['sourceSlide']=1
        methods,writers=route_methods(meta,meta['outlineSnapshot']['outline']['pages'],[],[])
        self.assertEqual(methods,['ppt-brief-layout','ppt-native-fill']);self.assertEqual(writers,{'ppt-native-fill':['cover']})

    def test_independent_document_and_idempotent_submission(self):
        from pptflow.workbench import Workbench
        from pptflow.agent.routes import DEFAULT_WORKFLOW
        config=dict(agentStateDir=str(self.root.parent/'temp-state'));model=Mock();model.status.return_value={'ready':True}
        model.lock=Lock();model.connection=[Mock()];model.connection[0].model_dump.return_value={}
        def make(root):return Workbench(root,config,None,model)
        bench=make(self.root);benches={};request=self.ctx.request.model_copy(update={'route':'svg-native','workflowRef':DEFAULT_WORKFLOW})
        def run():return submit_document(bench,self.root.parent/'projects',benches,Lock(),make,
            self.before,'request',request.model_dump_json().encode())
        with patch.object(Workbench,'_launch',side_effect=lambda job,lease:lease.close()) as launch:
            result=run();target=self.root.parent/'projects'/next(iter(benches))
            self.assertEqual(result,run());launch.assert_called_once()
        frozen=read_json(target/'agent-runs'/result['jobId']/'request.json')
        self.assertEqual(frozen['orchestration']['revision'],8)
        self.assertIn('CLI 基础工具',frozen['skillBundle']['workflow']['productionInstructions'])
        self.assertIn('ppt-resources@7',frozen['skillBundle']['workflow']['productionInstructions'])
        project=load_project(target);self.assertEqual([s.sourceId for s in project.sources],['approved'])
        self.assertFalse(project.datasets);self.assertNotIn('OLD_DRAFT',project.model_dump_json())
        self.assertNotIn('private_chat',(target/'outlines/current.json').read_text(encoding='utf8'))
        self.assertFalse((self.root/'sources/approved.csv').samefile(target/project.sources[0].path))
        self.assertEqual(sha256(self.root/'project.json'),self.before)

    def test_forwarded_tools_preserve_cli_and_limit_only_ppt_functions(self):
        from pptflow.agent.codex_driver import restore_tool_schemas
        worker=ScopedTools(PptTools(scoped_context(self.ctx,self.order)),self.order)
        for nested in (True,False):
            names=['shell','view_image','list_mcp_resources','mcp__ppt__ppt_publish',
                   'mcp__ppt__ppt_context','mcp__ppt__ppt_skill_help','mcp__ppt__ppt_invoke_skill']
            payload=dict(tools=[dict(type='function',function=dict(name=name)) if nested else dict(type='function',name=name) for name in names])
            from copy import deepcopy
            legacy=deepcopy(payload)
            restore_tool_schemas(legacy,worker.model_catalog(),worker=True,legacy_ppt_only=True)
            self.assertEqual([(t.get('function') or t)['name'] for t in legacy['tools']],names[-3:])
            payload['tools'].append(dict(type='local_shell'))
            restore_tool_schemas(payload,worker.model_catalog(),worker=True)
            self.assertEqual(payload['tools'][-1],dict(type='local_shell'))
            self.assertEqual([(t.get('function') or t)['name'] for t in payload['tools'][:-1]],names[:3]+names[-3:])
            self.assertNotIn('ppt_map_data',json.dumps(payload))
        self.assertFalse(worker.directory.loaded)

    def test_adaptation_uses_shared_bytes_without_registering_or_linking_back(self):
        from pptflow import quark_runtime as rt,template_library as lib
        from pptflow.agent.library_tools import freeze_previews
        import sqlite3
        shared=self.root.parent/'shared';rid='abcd'*8;key='quark-'+rid[:16]
        original=shared/key/'original.pptx';original.parent.mkdir(parents=True)
        doc=Presentation();slide=doc.slides.add_slide(doc.slide_layouts[6])
        slide.shapes.add_textbox(Pt(10),Pt(10),Pt(400),Pt(60)).text='文稿'
        doc.save(original);digest=sha256(original)
        item=dict(resourceId=rid,title='独立原件',topic='测试',style='测试',bytes=original.stat().st_size)
        catalog=self.root/'catalog.db'
        with sqlite3.connect(catalog) as db:
            db.executescript('CREATE TABLE originals(snapshot,resource_id,ppt_ref);'
                'CREATE TABLE archive_locations(snapshot,asset_id,ref);'
                'CREATE TABLE rendered_overviews(snapshot,resource_id,source_hash,page_count,sheets);')
            db.execute('INSERT INTO originals VALUES(1,?,NULL)',(rid,))
            db.execute("INSERT INTO rendered_overviews VALUES(1,?,?,1,'[]')",(rid,digest))
        db.close()
        def preview(public,*_):
            for name in ('overview.png','01.jpg','preview.json'):(public/name).write_bytes(b'preview')
        with patch.object(rt,'CATALOG',catalog),patch.object(rt,'PRIVATE_PACKS',shared), \
             patch.object(rt,'resolve_candidate',return_value=(1,item,digest)),patch.object(rt,'_previews',side_effect=preview), \
             patch('pptflow.resource_native.attach_pack') as attach,patch('pptflow.resource_library.excluded_pages',return_value=set()), \
             production_scope(self.root,'job'):
            result=rt.create_runtime_pack('QABCDABCDAB');attach.assert_not_called()
            self.assertEqual(result['templateId'],key);self.assertTrue(result['reused'])
            copy=pack_folder(key)/'original.pptx';self.assertFalse(copy.samefile(original))
            frozen=lib.snapshot(key,selected_numbers={1});freeze_previews(frozen)
            self.assertEqual(list(frozen[0]['frozenPreviewPages']),['1'])
            self.assertEqual(sha256(copy),digest);self.assertEqual(sha256(original),digest)
            self.assertEqual(list(original.parent.iterdir()),[original])

    def test_nested_local_template_overlay(self):
        key='quark-disposable';shared=pack_folder(key)
        with production_scope(self.root,'job'):
            local=local_output()/key;write_json(local/'pack.json',dict(id=key,mode='test'))
            self.assertEqual(pack_folder(key),local);self.assertIn(key,[p['id'] for p in manifests()])
            self.assertTrue(scratch(self.root).is_relative_to(self.root/'ai-runs/job'))
            with self.assertRaises(RuntimeError),production_scope(self.root.parent/'other'):
                self.assertEqual(pack_folder(key),shared);raise RuntimeError('cancelled')
            self.assertEqual(pack_folder(key),local)
        self.assertIsNone(local_output());self.assertEqual(pack_folder(key),shared)
