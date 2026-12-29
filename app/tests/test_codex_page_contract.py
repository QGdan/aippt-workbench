import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pptflow.agent.codex_tools import PptTools, page_inputs, stable_hash, dependency_hash, publication_current, effective_page_hash, ContextInput
from pptflow.agent.upstream_studio import StudioDirection
from pptflow.runtime import write_json


class CurrentPageContract(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.folder=self.root/'ai-runs'/'run'/'codex'
        self.author=self.folder/'authoring'
        self.author.mkdir(parents=True)
        self.pages=[{'slideId':'A','title':'A'},{'slideId':'B','title':'B'}]
        self.spec={'datasets':[], 'assetManifest':{'assets':[]}}
        self.tool=PptTools.__new__(PptTools)
        self.tool.folder=self.author;self.tool.pages=self.pages;self.tool.pack=None;self.tool.native_template=False
        self.tool.ctx=SimpleNamespace(root=self.root,folder=self.folder,request=SimpleNamespace(mode='create'),metadata={'skillBundle':{'workflow':{'revision':18}}})
        (self.root/'project.json').write_text('{}',encoding='utf8')
        blueprint=dict(readerQuestion='q',takeaway='t',dominantVisual='visual',mustKeepFacts=[],evidencePlacement='notes',assetNeeds=[],adjacentContrast='different',pageMode='svg-native',layoutRef=None,bindings={},editableRoles=[])
        self.design=dict(rationale='r',visualStyle='editorial',palette={},typography={},motif='m',templatePack='',pages=[dict(slideId=p['slideId'],visualBlueprint='v',relationship='r',template='',imagePrompt='',blueprint=blueprint) for p in self.pages])
        write_json(self.author/'design.json',self.design)
        for page in self.design['pages']:
            dest=self.author/'pages'/page['slideId'];dest.mkdir(parents=True)
            write_json(dest/'authored.json',dict(slideId=page['slideId'],blueprintRevision=stable_hash(page),svg='source',nativeObjects=[],dependencyHash=dependency_hash({'svg':'source','nativeObjects':[]},self.spec,self.root,self.author)))
        (self.author/'svg_output').mkdir()
        for i in (1,2):(self.author/'svg_output'/f'{i:03d}.svg').write_text('v1',encoding='utf8')
    def tearDown(self):self.tmp.cleanup()
    def project(self):return SimpleNamespace(model_dump=lambda **kw:self.spec)
    def test_source_and_blueprint_changes_invalidate_fingerprint(self):
        initial=page_inputs(self.author,self.pages,self.spec)
        (self.author/'svg_output'/'002.svg').write_text('v2',encoding='utf8')
        self.assertNotEqual(initial['hash'],page_inputs(self.author,self.pages,self.spec)['hash'])
        self.design['pages'][0]['blueprint']['takeaway']='changed'
        write_json(self.author/'design.json',self.design)
        self.assertNotEqual(initial['pages'][0],page_inputs(self.author,self.pages,self.spec)['pages'][0])
    def test_stale_blueprint_rejected(self):
        value=SimpleNamespace(slideId='A',blueprintRevision='old')
        with self.assertRaisesRegex(ValueError,'BLUEPRINT_STALE'):self.tool.require_blueprint(value,'svg-native')
    def test_duplicate_design_rejected(self):
        self.design['pages'][1]=self.design['pages'][0]
        with self.assertRaisesRegex(ValueError,'duplicate'):self.tool.design(StudioDirection.model_validate(self.design))
    def test_changed_referenced_data_rejected_before_publish(self):
        authored=self.author/'pages'/'A'/'authored.json'
        value=json.loads(authored.read_text(encoding='utf8'))
        value['nativeObjects']=[{'id':'chart','kind':'chart','dataRef':'D'}]
        self.spec['datasets']=[{'datasetId':'D','values':[1]}]
        value['dependencyHash']=dependency_hash(value,self.spec,self.root,self.author)
        write_json(authored,value)
        self.spec['datasets'][0]['values']=[2]
        with patch('pptflow.agent.codex_tools.load_project',return_value=self.project()):
            with self.assertRaisesRegex(ValueError,'PAGE_DEPENDENCY_STALE.*A'):self.tool.publish(None)

    def test_read_only_publication_marks_changed_page_stale(self):
        from pptflow.runtime import sha256
        before=page_inputs(self.author,self.pages,self.spec)
        write_json(self.folder/'published.json',dict(buildId='old',pageInputs=before,projectToken=sha256(self.root/'project.json')))
        self.tool.ctx.metadata['outlineSnapshot']={'outline':{'pages':self.pages}}
        with patch('pptflow.agent.codex_tools.load_project',return_value=self.project()):
            self.assertTrue(publication_current(self.root,self.folder,self.tool.ctx.metadata)['current'])
            (self.author/'svg_output'/'002.svg').write_text('v2',encoding='utf8')
            state=publication_current(self.root,self.folder,self.tool.ctx.metadata)
            self.assertEqual(state['status'],'unpublished_changes')
            self.assertEqual(state['affectedSlides'],['B'])
            self.assertEqual(state['buildId'],'old')

    def test_saved_scope_rejects_untargeted_design_and_inputs(self):
        self.tool.ctx.metadata['skillBundle']['workflow']['revision']=19
        current=page_inputs(self.author,self.pages,self.spec)
        self.tool.ctx.metadata['savedDraft']=dict(repairSlides=['A'],baseline=dict(rows={'B':stable_hash(current['pages'][1])},targets={'A':effective_page_hash(current['pages'][0])},templateSource=current['templateSource'],design=stable_hash({k:v for k,v in self.design.items() if k!='pages'})))
        with self.assertRaisesRegex(ValueError,'REPAIR_SCOPE'):self.tool.repair_scope('B')
        altered=json.loads(json.dumps(self.design));altered['pages'][1]['blueprint']['takeaway']='forbidden'
        with self.assertRaisesRegex(ValueError,'REPAIR_SCOPE'):self.tool.design(StudioDirection.model_validate(altered))
        (self.author/'svg_output'/'002.svg').write_text('forbidden',encoding='utf8')
        with patch('pptflow.agent.codex_tools.load_project',return_value=self.project()):
            with self.assertRaisesRegex(ValueError,'REPAIR_SCOPE.*B'):self.tool.verify_saved_scope()

    def test_explanation_does_not_count_as_page_repair(self):
        initial=page_inputs(self.author,self.pages,self.spec)['pages'][0]
        changed=dict(initial,authored={**initial['authored'],'designExplanation':'changed explanation'})
        self.assertEqual(effective_page_hash(initial),effective_page_hash(changed))

    def test_v20_saved_design_and_direction_readback(self):
        self.tool.ctx.metadata['skillBundle']['workflow']['revision']=20
        self.tool.ctx.metadata['savedDraft']={'repairSlides':['A']}
        self.spec.update(sources=[],documents=[],deck={'slides':[]})
        self.tool.ctx.request.includeNotes=False
        with patch('pptflow.agent.codex_tools.load_project',return_value=self.project()):
            result=self.tool.context(ContextInput(method='savedDesign'))
            parts=[]
            while result.get('format')=='json-fragment':
                parts.append(result['text']);offset=result['nextOffset']
                if offset is None:result=json.loads(''.join(parts));break
                result=self.tool.context(ContextInput(method='savedDesign',offset=offset))
            page=self.tool.context(ContextInput(slideId='A'))
        self.assertEqual(result,self.design)
        self.assertEqual(page['direction'],self.design['pages'][0])
        result['pages'][0]['blueprint']['takeaway']='modified target'
        self.tool.design(StudioDirection.model_validate(result))
        saved=json.loads((self.author/'design.json').read_text(encoding='utf8'))
        self.assertEqual(saved['pages'][1],self.design['pages'][1])
        self.assertEqual(saved['pages'][0]['blueprint']['takeaway'],'modified target')

    def test_unpublished_slide_reports_actual_export_issue(self):
        from unittest.mock import Mock
        from pptflow.agent.codex_tools import Empty
        self.tool.ctx.bench = SimpleNamespace(store=Mock())
        self.tool.ctx.name = 'codex'
        self.tool.ctx.job = {'id': 'run'}
        self.tool.ctx.step = lambda name, title, fn, **kw: fn()
        issue = dict(slideId='P01', problem='invalid image source')
        self.tool.calls = {'ppt_publish': (Empty, '', lambda _: dict(status='needs_attention', issues=[issue]))}
        self.tool.call('ppt_publish', {}, 1)
        with self.assertRaisesRegex(ValueError, 'P01.*invalid image source'):
            self.tool.view(SimpleNamespace(slideId='P01'))
        self.tool.calls['ppt_publish'] = (Empty, '', lambda _: dict(buildId='recovered'))
        self.tool.call('ppt_publish', {}, 2)
        self.assertIsNone(self.tool.publication_blocker)

    def test_svg_image_reference_aliases(self):
        from lxml import etree as E
        from pptflow.agent.upstream_studio import materialize_images
        photo = self.root/'photo.jpg'
        photo.write_bytes(b'original')
        assets = [dict(assetId='photo', mime='image/jpeg', path=photo)]
        def image(attrs):
            svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">'
                   f'<image id="earth" width="660" {attrs}/></svg>')
            return E.fromstring(materialize_images(svg, assets).encode())[0]
        link = 'href="asset:photo"'
        single = image(link)
        both = image(link + ' xlink:' + link)
        self.assertEqual(dict(both.attrib), dict(single.attrib))
        self.assertEqual(single.get('width'), '660')
        self.assertEqual(image('xlink:' + link).get('{http://www.w3.org/1999/xlink}href'), single.get('href'))
        with self.assertRaisesRegex(ValueError, 'earth.*来源冲突'):
            image(link + ' xlink:href="asset:other"')

    def test_v20_registered_source_image_metadata_and_wire_image(self):
        from PIL import Image
        from unittest.mock import Mock
        from pptflow.runtime import sha256
        import base64
        self.tool.ctx.metadata['skillBundle']['workflow']['revision']=20
        file=self.root/'source.png';Image.new('RGB',(7,4),'blue').save(file)
        self.spec.update(sources=[{'sourceId':'S','path':'source.docx'}],documents=[{'sourceId':'S','blocks':[{'kind':'image','assetRef':'IMG'}]}],deck={'slides':[]})
        self.spec['assetManifest']['assets']=[dict(assetId='IMG',kind='image',path='source.png',sourceId='S',provenance='embedded',locator={'sourceId':'S','paragraph':'word/media/image1.png'},sha256=sha256(file))]
        self.tool.ctx.metadata['outlineSnapshot']=dict(outline=dict(pages=self.pages))
        self.tool=PptTools(self.tool.ctx)
        self.tool.ctx.job={'id':'run'};self.tool.ctx.name='codex';self.tool.ctx.bench=SimpleNamespace(store=Mock())
        self.tool.ctx.step=lambda name,title,fn,**kw:fn()
        with patch('pptflow.agent.codex_tools.load_project',return_value=self.project()):
            source=self.tool.context(ContextInput(sourceId='S'))
            response=self.tool.call('ppt_context',{'assetId':'IMG'},'asset')
        self.assertEqual((source['sourceAssets'][0]['width'],source['sourceAssets'][0]['height']),(7,4))
        self.assertEqual(source['sourceAssets'][0]['locator']['paragraph'],'word/media/image1.png')
        self.assertEqual(response['content'][1]['mimeType'],'image/png')
        self.assertEqual(base64.b64decode(response['content'][1]['data']),file.read_bytes())
        self.spec['assetManifest']['assets'][0]['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'哈希不一致'):self.tool.source_asset(self.spec,'IMG')

    def test_v20_preflight_receipt_reuse_and_unknown_block(self):
        from pptflow.agent.codex_driver import inherited_draft_preflight
        from pptflow.runtime import sha256
        build=self.root/'build';build.mkdir();(build/'deck.pptx').write_bytes(b'deck');(build/'project.json').write_bytes(b'project')
        report=build/'render'/'r1'/'office-result.json';report.parent.mkdir(parents=True);report.write_bytes(b'report')
        write_json(build/'build.json',{'outputSha256':sha256(build/'deck.pptx')})
        inputs=page_inputs(self.author,self.pages,self.spec)
        saved=dict(repairSlides=['A'],baseline=dict(rows={'B':stable_hash(inputs['pages'][1])},targets={'A':effective_page_hash(inputs['pages'][0])},templateSource=inputs['templateSource']))
        self.tool.ctx.metadata['savedDraft']=saved;self.tool.ctx.bench=SimpleNamespace(store=object());self.tool.ctx.job={'id':'run'}
        receipt=dict(status='exported',kind='inherited-draft-preflight',buildId='preflight',projectToken=sha256(build/'project.json'),repairSlides=['A'],pageInputs=inputs,buildSha256=sha256(build/'deck.pptx'),buildProjectSha256=sha256(build/'project.json'),officeReportSha256=sha256(report))
        file=self.folder/'inherited-preflight.json';write_json(file,receipt);before=file.read_bytes()
        (self.author/'svg_output'/'001.svg').write_text('partial change',encoding='utf8')
        with patch('pptflow.agent.usage.usage_summary',return_value={'unknownRequests':0}),patch('pptflow.compiler.find_build',return_value=build),patch('pptflow.audit.inspect_office',return_value=(report,None,None)),patch('pptflow.agent.codex_tools.PptTools.publish',side_effect=AssertionError('must not publish')):
            self.assertEqual(inherited_draft_preflight(self.tool.ctx,self.tool.ctx.metadata),receipt)
        self.assertEqual(file.read_bytes(),before)
        with patch('pptflow.agent.usage.usage_summary',return_value={'unknownRequests':1}):
            with self.assertRaisesRegex(ValueError,'结果未知'):inherited_draft_preflight(self.tool.ctx,self.tool.ctx.metadata)
        file.unlink();(self.folder/'events.jsonl').write_text('{}',encoding='utf8')
        with patch('pptflow.agent.usage.usage_summary',return_value={'unknownRequests':0}):
            with self.assertRaisesRegex(ValueError,'预检结果不明'):inherited_draft_preflight(self.tool.ctx,self.tool.ctx.metadata)

    def test_v21_notes_and_background_are_real_input_changes(self):
        notes=self.author/'notes'/'001.md';notes.parent.mkdir();notes.write_text('old note',encoding='utf8')
        before=page_inputs(self.author,self.pages,self.spec,include_notes=True)
        notes.write_text('new note',encoding='utf8')
        after=page_inputs(self.author,self.pages,self.spec,include_notes=True)
        self.assertNotEqual(before['hash'],after['hash'])
        page=before['pages'][0];changed=json.loads(json.dumps(page));changed['blueprint']['blueprint']['backgroundRef']=1
        self.assertNotEqual(effective_page_hash(page,include_background=True),effective_page_hash(changed,include_background=True))
        changed=json.loads(json.dumps(page));changed['authored']['designExplanation']='only explanation'
        self.assertEqual(effective_page_hash(page,include_background=True),effective_page_hash(changed,include_background=True))

    def test_v21_saved_page_states_follow_effective_blueprint(self):
        self.tool.ctx.metadata['skillBundle']['workflow']['revision']=21
        self.tool.native_template=True
        states=self.tool.saved_page_states(self.spec)
        self.assertEqual([p['status'] for p in states],['ready','ready'])
        record=self.author/'pages'/'A'/'authored.json';value=json.loads(record.read_text(encoding='utf8'));value['blueprintRevision']='stale';write_json(record,value)
        (self.author/'pages'/'B'/'authored.json').unlink()
        self.assertEqual([p['status'] for p in self.tool.saved_page_states(self.spec)],['stale','missing'])

    def test_v21_template_preview_frozen_even_if_library_changes(self):
        from PIL import Image
        import base64,hashlib,io
        self.tool.ctx.metadata['skillBundle']['workflow']['revision']=21
        stream=io.BytesIO();Image.new('RGB',(8,5),'red').save(stream,format='JPEG');data=stream.getvalue()
        self.tool.pack={'id':'sample','adaptation':{'pages':[{'sourceSlide':1}]},'frozenPreviewPages':{'1':{'data':base64.b64encode(data).decode(),'sha256':hashlib.sha256(data).hexdigest()}}}
        public=self.root/'library';public.mkdir();(public/'01.jpg').write_bytes(data)
        with patch('pptflow.template_library.public_folder',return_value=public):
            first=self.tool.template_view(SimpleNamespace(sourceSlide=1))
            Image.new('RGB',(8,5),'blue').save(public/'01.jpg')
            second=self.tool.template_view(SimpleNamespace(sourceSlide=1))
        self.assertEqual(first,second)
        self.assertIn(first['sha256'][:16],first['imageFile'])
        (self.root/first['imageFile']).write_bytes(b'tampered')
        with self.assertRaisesRegex(ValueError,'不能覆盖旧收据'):self.tool.template_view(SimpleNamespace(sourceSlide=1))

    def test_v21_improve_delivery_failure_keeps_last_success_and_current_proof(self):
        from dataclasses import make_dataclass
        from contextlib import ExitStack
        from pptflow.runtime import sha256
        build=self.root/'build';build.mkdir();(build/'deck.pptx').write_bytes(b'pptx');(build/'project.json').write_bytes((self.root/'project.json').read_bytes())
        report=build/'office.json';report.write_bytes(b'office');write_json(build/'build.json',{'outputSha256':sha256(build/'deck.pptx')})
        Context=make_dataclass('Context',['root','folder','name','spec','request','metadata'])
        self.tool.ctx=Context(self.root,self.folder,'codex',{},SimpleNamespace(mode='improve'),{'skillBundle':{'workflow':{'revision':21}},'config':{}})
        write_json(self.root/'last-successful-delivery.json',{'buildId':'previous'})
        with ExitStack() as stack:
            stack.enter_context(patch('pptflow.agent.codex_tools.load_project',return_value=self.project()))
            stack.enter_context(patch('pptflow.compiler.build_project',return_value={'buildId':'new'}))
            stack.enter_context(patch('pptflow.preview.preview_project'))
            office=stack.enter_context(patch('pptflow.agent.office.render_office',side_effect=ValueError('Office failed')))
            stack.enter_context(patch('pptflow.compiler.find_build',return_value=build))
            stack.enter_context(patch('pptflow.audit.inspect_office',return_value=(report,None,None)))
            with self.assertRaisesRegex(ValueError,'Office failed'):self.tool.publish(None)
            self.assertEqual(json.loads((self.root/'last-successful-delivery.json').read_text(encoding='utf8'))['buildId'],'previous')
            office.side_effect=None;office.return_value={'status':'exported','buildId':'new','officeReport':'office.json','quality':{'status':'passed','buildId':'new','projectToken':sha256(self.root/'project.json')}}
            self.tool.ctx.job={'id':'job'}
            result=self.tool.publish(None)
            self.assertEqual(result['deliveryProof']['projectToken'],sha256(self.root/'project.json'))
            self.assertTrue(publication_current(self.root,self.folder,self.tool.ctx.metadata)['current'])
            self.assertEqual(json.loads((self.root/'last-successful-delivery.json').read_text(encoding='utf8'))['buildId'],'new')
            (self.root/'project.json').write_text('{"changed":true}',encoding='utf8')
            self.assertFalse(publication_current(self.root,self.folder,self.tool.ctx.metadata)['current'])

    def office_receipts(self,revision=21):
        from PIL import Image
        from pptflow.runtime import APP,read_json,sha256
        self.spec=read_json(APP/'examples/minimal-project/project.json')
        self.spec['deck']['slides']=self.spec['deck']['slides'][:1]
        self.spec['assetManifest']['assets']=[]
        self.spec['deck']['slides'][0]['elements']=[e for e in self.spec['deck']['slides'][0]['elements'] if e['type']!='image']
        write_json(self.root/'project.json',self.spec)
        self.pages=self.pages[:1];self.tool.pages=self.pages
        self.tool.ctx.metadata={'skillBundle':{'workflow':{'revision':revision}},'outlineSnapshot':{'outline':{'pages':self.pages}},'config':{}}
        build=self.root/'builds'/'unit-build';build.mkdir(parents=True)
        # Synthetic artifacts exercise the real Office evidence validator without COM or models.
        (build/'deck.pptx').write_bytes(b'fixture-pptx')
        (build/'project.json').write_bytes((self.root/'project.json').read_bytes())
        reports=[]
        for name,color in [('saved','white'),('later','blue')]:
            report=build/'render'/name/'office-result.json';report.parent.mkdir(parents=True)
            (report.parent/'deck.pdf').write_bytes(b'%PDF-1.7 fixture '+name.encode())
            Image.new('RGB',(1600,900),color).save(report.parent/'slide-001.png')
            write_json(report,dict(status='completed',sourceSha256=sha256(build/'deck.pptx'),sourceUnchanged=True,slideCount=1,textBounds=[],
                artifacts=[dict(file=file,sha256=sha256(report.parent/file)) for file in ('deck.pdf','slide-001.png')]))
            reports.append(report)
        write_json(build/'build.json',dict(inputSha256=sha256(build/'project.json'),outputSha256=sha256(build/'deck.pptx'),files={'render':str(reports[1].relative_to(build))}))
        write_json(self.root/'manifest.json',{'builds':[build.name]})
        receipt=dict(status='exported',buildId=build.name,officeReport=str(reports[0].relative_to(build)),projectToken=sha256(self.root/'project.json'),
            quality=dict(status='passed',buildId=build.name,projectToken=sha256(self.root/'project.json')),
            pageInputs=page_inputs(self.author,self.pages,self.spec,include_notes=revision==21))
        if revision==21:
            receipt['deliveryProof']=dict(projectToken=receipt['projectToken'],buildSha256=sha256(build/'deck.pptx'),officeReportSha256=sha256(reports[0]),qualitySha256=stable_hash(receipt['quality']),patchSha256=None)
        write_json(self.folder/'published.json',receipt)
        return build,*reports,receipt

    def test_v21_current_and_reuse_stay_bound_after_same_build_rerender(self):
        from pptflow.runtime import read_json
        build,saved,later,receipt=self.office_receipts()
        before=(self.folder/'published.json').read_bytes()
        later_pdf=(later.parent/'deck.pdf').read_bytes()
        with patch('pptflow.compiler.build_project',side_effect=AssertionError('must reuse publication')),patch('pptflow.agent.office.render_office',side_effect=AssertionError('must not render')):
            for invalidate_latest in (False,True):
                with self.subTest(invalidate_latest=invalidate_latest):
                    if invalidate_latest:(later.parent/'deck.pdf').write_bytes(b'tampered latest export')
                    self.assertTrue(publication_current(self.root,self.folder,self.tool.ctx.metadata)['current'])
                    self.assertEqual(self.tool.publish(None),receipt)
        self.assertEqual((self.folder/'published.json').read_bytes(),before)
        (later.parent/'deck.pdf').write_bytes(later_pdf)
        for invalid in ('missing','escape','hash','artifact','quality','proof'):
            with self.subTest(invalid=invalid):
                changed=read_json(self.folder/'published.json')
                pdf=saved.parent/'deck.pdf';original=pdf.read_bytes()
                if invalid=='missing':changed.pop('officeReport')
                elif invalid=='escape':changed['officeReport']='../../project.json'
                elif invalid=='hash':changed['officeReport']=str(later.relative_to(build))
                elif invalid=='artifact':pdf.write_bytes(b'tampered original export')
                elif invalid=='quality':changed['quality']['status']='needs_attention'
                else:changed.pop('deliveryProof')
                write_json(self.folder/'published.json',changed);unchanged=(self.folder/'published.json').read_bytes()
                self.assertEqual(publication_current(self.root,self.folder,self.tool.ctx.metadata)['status'],'unverified')
                with self.assertRaisesRegex(ValueError,'交付证据不匹配'):self.tool.publish(None)
                self.assertEqual((self.folder/'published.json').read_bytes(),unchanged)
                pdf.write_bytes(original);write_json(self.folder/'published.json',receipt)

    def test_v21_publish_proof_uses_exported_report_instead_of_latest(self):
        from dataclasses import make_dataclass
        from pptflow.runtime import read_json,sha256
        build,saved,later,receipt=self.office_receipts()
        Context=make_dataclass('Context',['root','folder','name','spec','request','metadata','job'])
        self.tool.ctx=Context(self.root,self.folder,'codex',self.spec,SimpleNamespace(mode='improve'),self.tool.ctx.metadata,{'id':'run'})
        with patch('pptflow.compiler.build_project',return_value={'buildId':build.name}),patch('pptflow.preview.preview_project'),patch('pptflow.agent.office.render_office',return_value={k:v for k,v in receipt.items() if k not in ('deliveryProof','pageInputs')}):
            result=self.tool.publish(None)
        self.assertEqual(result['deliveryProof']['officeReportSha256'],sha256(saved))
        self.assertNotEqual(result['deliveryProof']['officeReportSha256'],sha256(later))
        self.assertTrue(publication_current(self.root,self.folder,self.tool.ctx.metadata)['current'])
        delivery=read_json(self.root/'last-successful-delivery.json')
        self.assertEqual(delivery['officeReport'],receipt['officeReport'])
        self.assertEqual(delivery['officeReportSha256'],sha256(saved))

    def test_frozen_v18_to_v20_reuse_keeps_latest_report_behavior(self):
        from pptflow.audit import inspect_office
        build,saved,later,receipt=self.office_receipts(18)
        for revision in (18,19,20):
            with self.subTest(revision=revision):
                self.tool.ctx.metadata['skillBundle']['workflow']['revision']=revision
                with patch('pptflow.audit.inspect_office',wraps=inspect_office) as inspect:
                    self.assertEqual(self.tool.publish(None),receipt)
                inspect.assert_called_once_with(build)
                self.assertTrue(publication_current(self.root,self.folder,self.tool.ctx.metadata)['current'])

    def test_patch_and_rewritten_page_cannot_import(self):
        before=page_inputs(self.author,self.pages,self.spec)
        write_json(self.folder/'published.json',dict(buildId='old',pageInputs=before,projectToken='old'))
        write_json(self.folder/'native-patch.json',dict(affectedSlides=['A']))
        (self.author/'svg_output'/'002.svg').write_text('v2',encoding='utf8')
        with patch('pptflow.agent.codex_tools.load_project',return_value=self.project()):
            with self.assertRaisesRegex(ValueError,'NATIVE_PATCH_CONFLICT.*A'):self.tool.publish(None)
        self.assertEqual(json.loads((self.folder/'published.json').read_text(encoding='utf8'))['buildId'],'old')
