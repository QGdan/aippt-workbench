"""Read the actual published PPTX files and exercise the frozen resource boundary."""
import json,unittest
from pptx import Presentation
from pptflow.runtime import APP
from pptflow.template_library import catalog,snapshot,summary,prototype,public_file,pack_folder,public_folder
from pptflow.agent.native_workspace import NativeObject,data_object,template_contract,apply_template
from pptflow.agent.skills import load_bundle


def historical_snapshot(selected):
    """Recreate metadata frozen before retirement; read it under current code."""
    import base64
    from hashlib import sha256
    from pptflow.runtime import read_json
    folder=pack_folder(selected);pack=read_json(folder/'pack.json')
    pack['layouts']=[dict(layout,path=f'workbench/{selected}/'+layout['file'],svg=(folder/layout['file']).read_text(encoding='utf-8')) for layout in pack['layouts']]
    pack['overviewData']='data:image/png;base64,'+base64.b64encode((public_folder(selected)/'overview.png').read_bytes()).decode()
    pack['resourceHash']=sha256(json.dumps(pack,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return [pack]


class TemplatePacks(unittest.TestCase):

    def test_runtime_quark_freeze_completes_only_missing_source_roles(self):
        from copy import deepcopy
        from hashlib import sha256
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from zipfile import ZipFile
        from lxml import etree as E
        from pptx.opc.constants import RELATIONSHIP_TYPE as RT
        from pptx.util import Pt
        from pptflow import template_library as lib, quark_runtime
        from pptflow.runtime import read_json
        from pptflow.agent.native_template import NS

        # A single source slide, with its own accent mapping and non-default scheme.
        doc=Presentation(); slide=doc.slides.add_slide(doc.slide_layouts[6])
        slide.shapes.add_textbox(Pt(10),Pt(10),Pt(120),Pt(30)).text='Title'
        master=slide.slide_layout.slide_master
        clrmap=dict(master._element.find('p:clrMap',NS).attrib,accent3='accent4')
        override=slide._element.find('p:clrMapOvr',NS)
        for node in list(override): override.remove(node)
        E.SubElement(override,'{'+NS['a']+'}overrideClrMapping',**clrmap)
        theme_part=master.part.part_related_by(RT.THEME)
        xml=E.fromstring(theme_part.blob)
        scheme=xml.find('a:themeElements/a:clrScheme',NS)
        scheme.find('a:accent4/a:srgbClr',NS).set('val','2846AD')
        scheme.find('a:lt2/a:srgbClr',NS).set('val','EFE3B1')
        theme_part._blob=E.tostring(xml)

        with TemporaryDirectory() as tmp:
            folder=Path(tmp)/'quark-test'; folder.mkdir()
            original=folder/'original.pptx'; doc.save(original)
            source=original.read_bytes()
            item=dict(title='Example',topic='Test',style='Demo',resourceId='test')
            with patch.object(quark_runtime,'_previews',side_effect=lambda public,*_:(public/'overview.png').write_bytes(b'overview')):
                quark_runtime._build(original,item,sha256(source).hexdigest(),1,[],folder)
            manifest_path=folder/'pack.json'; persisted=manifest_path.read_bytes()
            generated=read_json(manifest_path)
            for revision in (quark_runtime.REVISION,quark_runtime.REVISION-1):
                cached=deepcopy(generated); cached['revision']=revision
                previous=deepcopy(cached)
                with patch.object(lib,'manifests',return_value=[cached]),patch.object(lib,'pack_folder',return_value=folder),patch.object(lib,'public_folder',return_value=folder/'public'):
                    frozen=lib.snapshot(cached['id'],selected_numbers={1})[0]
                colors=frozen['theme']['colors']
                self.assertEqual(colors['tertiary'],'#2846AD')
                self.assertEqual(colors['soft'],'#EFE3B1')
                self.assertEqual(cached,previous)
                self.assertEqual(colors,{**previous['theme']['colors'],'tertiary':'#2846AD','soft':'#EFE3B1'})
                unhashed={k:v for k,v in frozen.items() if k!='resourceHash'}
                self.assertEqual(frozen['resourceHash'],sha256(json.dumps(unhashed,sort_keys=True,ensure_ascii=False).encode()).hexdigest())
            self.assertEqual(manifest_path.read_bytes(),persisted)
            self.assertEqual(original.read_bytes(),source)

            native=NativeObject.model_validate(dict(kind='table',id='demo',box=dict(x=0,y=0,w=400,h=200),dataRef='demo',tableTotal=True))
            table=data_object(native,dict(categories=['A'],series=[dict(name='count',values=[5])]),frozen['theme'])
            self.assertIn('#EFE3B1',E.tostring(table,encoding='unicode'))
            # Install into an independent output, never into the original source.
            out=Path(tmp)/'output.pptx'; out.write_bytes(source)
            lib.install_theme(out,frozen['theme'])
            with ZipFile(out) as package:
                result=E.fromstring(package.read('ppt/theme/theme1.xml')).find('a:themeElements/a:clrScheme',NS)
                self.assertEqual(result.find('a:accent3/a:srgbClr',NS).get('val'),'2846AD')
                self.assertEqual(result.find('a:accent6/a:srgbClr',NS).get('val'),'EFE3B1')

            # Already declared colors, including a manually refined runtime pack, win.
            cached=deepcopy(generated);cached['theme']['colors']['tertiary']='#314159'
            with patch.object(lib,'manifests',return_value=[cached]),patch.object(lib,'pack_folder',return_value=folder),patch.object(lib,'public_folder',return_value=folder/'public'):
                colors=lib.snapshot(cached['id'],selected_numbers={1})[0]['theme']['colors']
            self.assertEqual((colors['tertiary'],colors['soft']),('#314159','#EFE3B1'))

            # An unsupported transform is not replaced with a guessed RGB value.
            from io import BytesIO
            E.SubElement(scheme.find('a:accent4/a:srgbClr',NS),'{'+NS['a']+'}tint',val='60000')
            theme_part._blob=E.tostring(xml)
            alternate=BytesIO(); doc.save(alternate)
            unresolved=lib._freeze_quark_theme(generated,alternate.getvalue(),{1})
            self.assertEqual(unresolved['unresolvedSourceColors'],['tertiary'])
            self.assertNotIn('tertiary',unresolved['colors'])
            # This table needs soft, but not a third chart series color.
            data_object(native,dict(categories=['A'],series=[dict(name='count',values=[5])]),unresolved)
            with self.assertRaisesRegex(ValueError,'tertiary'): lib.install_theme(out,unresolved)
            self.assertEqual(Presentation(BytesIO(alternate.getvalue())).slides[0].shapes[0].text,'Title')


    def test_archive_only_resources_keep_old_urls_and_frozen_fixture_paths(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from pptflow import template_library as library
        from pptflow.runtime import write_json
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);app=root/'app';archived=root/'archive/retired-svg-templates'
            write_json(app/'web/template-library/catalog.json',dict(templates=[]))
            for pack_id in library.RETIRED_SVG_PACKS:
                folder=archived/'app/template-packs'/pack_id;public=archived/'app/web/template-library'/pack_id
                layout=dict(file='templates/blank.svg',title='历史自由构图',role='blank')
                write_json(folder/'pack.json',dict(id=pack_id,title=pack_id,revision=1,description='历史包',categories=[],theme=dict(colors={},typography={}),rules=[],layouts=[layout]))
                (folder/'templates').mkdir();(folder/layout['file']).write_text('<svg xmlns="http://www.w3.org/2000/svg"/>',encoding='utf-8')
                write_json(public/'preview.json',dict(renderer='fixture',slides=[dict(title='历史页',image=f'/template-library/{pack_id}/01.jpg')]))
                for name in ('overview.png','01.jpg','template.pptx'):(public/name).write_bytes((pack_id+'/'+name).encode())
            # An old source copy must not shadow the canonical archived copy.
            write_json(app/'template-packs/business-review/pack.json',dict(id='business-review',title='stale'))
            with patch.object(library,'APP',app),patch.object(library,'PACKS',app/'template-packs'),patch.object(library,'PRIVATE_PACKS',root/'private'),patch.object(library,'RETIRED_ROOT',archived):
                self.assertEqual(library.catalog()['templates'],[])
                self.assertEqual({p['id'] for p in library.manifests()},library.RETIRED_SVG_PACKS)
                self.assertEqual(library.snapshot('auto'),[])
                for pack_id in library.RETIRED_SVG_PACKS:
                    self.assertEqual(pack_folder(pack_id),archived/'app/template-packs'/pack_id)
                    for name in ('overview.png','01.jpg','template.pptx'):
                        file=public_file(f'/template-library/{pack_id}/{name}')
                        self.assertEqual(file,archived/'app/web/template-library'/pack_id/name)
                        self.assertEqual(file.read_bytes(),(pack_id+'/'+name).encode())
                    with self.assertRaisesRegex(ValueError,'退役'):snapshot(pack_id)
                    frozen=historical_snapshot(pack_id)[0];layout=frozen['layouts'][0]
                    self.assertEqual(prototype(layout['path'],[frozen]),layout['svg'])
                with self.assertRaisesRegex(ValueError,'发布'):public_file('/template-library/business-review/pack.json')

    def test_package_keeps_ignored_retired_tree_and_checks_archived_document_links(self):
        import io,runpy,tempfile
        from pathlib import Path
        from unittest.mock import patch
        from zipfile import ZipFile
        package=runpy.run_path(str(APP.parent/'workflow/package-aippt.py'))
        checker=runpy.run_path(str(APP.parent/'workflow/check-release-package.py'))
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'.git').mkdir();(root/'workflow').mkdir()
            keep=['archive/retired-svg-templates/README.md','archive/retired-svg-templates/workflow/build-template-packs.py','archive/retired-svg-templates/app/template-packs/research-defense/pack.json','archive/retired-svg-templates/app/web/template-library/research-defense/template.pptx']
            exclude=['archive/releases/old-release.zip','archive/retired-svg-templates/old-release.zip']
            for name in keep+exclude:
                file=root/name;file.parent.mkdir(parents=True,exist_ok=True);file.write_bytes(b'fixture')
            with patch('subprocess.check_output',return_value=b'README.md\0'):
                paths={p.relative_to(root).as_posix() for p in package['source_paths'](root)}
            self.assertTrue(set(keep)<=paths);self.assertFalse(set(exclude)&paths)
        data=io.BytesIO()
        with ZipFile(data,'w') as archive:
            for name in ('技术交接报告.md','交付说明.md','AIPPT智能体技术实现文档.md','app/docs/workbench.md','app/docs/lightweight-skills.md'):archive.writestr(name,'fixture')
            archive.writestr('app/pyproject.toml','fixture')
            archive.writestr('archive/retired-svg-templates/README.md','[产品版本](../../app/pyproject.toml) [历史资源](app/template-packs/)')
            archive.writestr('archive/retired-svg-templates/app/template-packs/README.md','[产品版本](../../../../app/pyproject.toml)')
            checker['check_document_links'](archive)
            archive.writestr('archive/retired-svg-templates/broken/README.md','[缺失](missing.svg)')
            with self.assertRaises(AssertionError):checker['check_document_links'](archive)
        data=io.BytesIO()
        with ZipFile(data,'w') as archive:
            archive.writestr('archive/releases/old-release.zip',b'fixture')
            with self.assertRaisesRegex(AssertionError,'Historical release ZIPs'):checker['check_document_links'](archive)

    def test_retired_svg_packs_cannot_enter_new_tasks_but_frozen_sources_remain(self):
        from unittest.mock import patch
        from pptflow import template_library as library
        retired={'business-review','product-proposal','research-defense','editorial-story'}
        self.assertEqual(library.RETIRED_SVG_PACKS,retired)
        self.assertFalse(retired.intersection(p['id'] for p in catalog()['templates']))
        with patch.object(library,'manifests',side_effect=AssertionError('auto must not load template files')):
            self.assertEqual(snapshot('auto'),[])
            self.assertEqual(snapshot('auto','科研 经营 汇报 编辑叙事'),[])
        for pack_id in retired:
            with self.subTest(pack=pack_id),self.assertRaisesRegex(ValueError,'退役'):
                snapshot(pack_id)
            frozen=historical_snapshot(pack_id)[0];layout=frozen['layouts'][0]
            self.assertEqual(prototype(layout['path'],[frozen]),layout['svg'])
            self.assertTrue(public_file('/template-library/'+pack_id+'/overview.png').is_file())

    def test_auto_task_with_empty_packages_can_save_design_and_write_free_svg(self):
        import sys,tempfile
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import patch
        from pptflow.workbench import Workbench,ModelSession,start_project
        from pptflow.runtime import sha256,read_json
        from pptflow.agent.codex_tools import PptTools,PageInput
        from pptflow.agent.upstream_studio import StudioDirection
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);start_project(root)
            config=dict(agentStateDir=str(root/'state'),python=sys.executable)
            bench=Workbench(root,config,None,ModelSession(dict(model='not-called',protocol='chat-completions',endpoint='https://fixture.test/v1/chat/completions',apiKeyEnv='')))
            outline=dict(revision=1,outline=dict(pages=[dict(slideId='P01',title='自由制作',notes='合成测试')]))
            request=dict(goal='自由 SVG 单页',mode='create',driver='codex',workflowRef='presentation@22',templateId='auto',outlineRevision=1)
            with patch.object(bench,'_launch',side_effect=lambda job,lease:lease.close()) as launch,patch('pptflow.planning.draft.read_outline',return_value=outline):
                job=bench.submit('agent',sha256(root/'project.json'),json.dumps(request).encode(),'','','','auto-free-svg')
                metadata,frozen=bench.store.request(root,job['id'])
                self.assertEqual(metadata['templatePackages'],[])
                self.assertEqual(metadata['executionRoute']['id'],'svg-native')
                self.assertEqual(metadata['executionRoute']['ruleSources'],[])
                from pptflow.agent.goal import GoalRequest
                ctx=SimpleNamespace(root=root,folder=root/'codex',request=GoalRequest.model_validate_json(frozen),metadata=metadata)
                tools=PptTools(ctx);self.assertIsNone(tools.pack);self.assertFalse(tools.native_template)
                blueprint=dict(readerQuestion='什么是自由制作',takeaway='空包可正常制作',dominantVisual='文字',mustKeepFacts=[],evidencePlacement='正文',assetNeeds=[],adjacentContrast='单页',pageMode='svg-native',layoutRef=None,bindings={},editableRoles=[])
                design=dict(rationale='按内容自由构图',visualStyle='editorial',palette={'paper':'#FFFFFF','ink':'#172B43'},typography={'heading':'Microsoft YaHei','body':'Microsoft YaHei'},motif='留白',templatePack='',pages=[dict(slideId='P01',visualBlueprint='自由文字',relationship='单一主张',template='',imagePrompt='',blueprint=blueprint)])
                self.assertEqual(tools.design(StudioDirection.model_validate(design))['status'],'design_saved')
                _,revision=tools.blueprint('P01')
                svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720"><text x="80" y="180" font-family="Microsoft YaHei" font-size="40">自由制作</text></svg>'
                result=tools.write_page(PageInput(slideId='P01',blueprintRevision=revision,designExplanation='按当前内容自由绘制，无模板包',svg=svg,nativeObjects=[]))
                self.assertEqual(result['status'],'page_ready')
                self.assertTrue((tools.folder/'svg_output/001.svg').is_file())
                self.assertEqual(read_json(tools.folder/'pages/P01/authored.json')['svg'],svg)
                self.assertEqual(launch.call_count,1)
                bench.store.update(root,job['id'],status='cancelled')
                for pack_id in ('business-review','product-proposal','research-defense','editorial-story'):
                    with self.subTest(pack=pack_id),self.assertRaisesRegex(ValueError,'退役'):
                        bench.submit('agent',sha256(root/'project.json'),json.dumps(dict(request,templateId=pack_id)).encode(),'','','','retired-'+pack_id)
                self.assertEqual(launch.call_count,1)

    def test_native_catalog_priority_and_normal_selection_freeze(self):
        import base64,sys,tempfile
        from hashlib import sha256
        from pathlib import Path
        from unittest.mock import patch
        from pptflow import template_library as library
        from pptflow.workbench import Workbench,ModelSession,start_project
        from pptflow.runtime import sha256 as file_hash
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);private=root/'packs'
            source=Presentation();slide=source.slides.add_slide(source.slide_layouts[6])
            shape=slide.shapes.add_textbox(0,0,1000000,500000);shape.text='Sample title'
            adaptation=dict(schemaVersion=1,canvas=[1280,720],pages=[dict(sourceSlide=1,role='cover',replaceableShapeIds=[])])
            for id,adapted in [('native-old',False),('native-codex',True)]:
                folder=private/id;(folder/'public').mkdir(parents=True)
                pack=json.loads((pack_folder('research-defense')/'pack.json').read_text(encoding='utf-8'))
                pack.update(id=id,mode='native-pptx',nativePptx='original.pptx',layouts=[])
                if adapted:pack['adaptation']=adaptation
                (folder/'pack.json').write_text(json.dumps(pack),encoding='utf-8');source.save(folder/'original.pptx')
                (folder/'public/template.pptx').write_bytes((folder/'original.pptx').read_bytes())
                (folder/'public/overview.png').write_bytes(b'preview');(folder/'public/01.jpg').write_bytes(b'page preview')
                (folder/'public/preview.json').write_text(json.dumps(dict(renderer='fixture',slides=[dict(title='cover',image=f'/template-library/{id}/01.jpg')])),encoding='utf-8')
            with patch.object(library,'PRIVATE_PACKS',private):
                entries=library.catalog()['templates'];self.assertEqual(entries[0]['id'],'native-codex');self.assertEqual(entries[-1]['id'],'native-old')
                self.assertEqual(entries[0]['sourceKind'],'native-adapted');self.assertTrue(entries[0]['productionReady'])
                self.assertEqual(entries[-1]['supportedDrivers'],[]);self.assertFalse(entries[-1]['productionReady'])
                self.assertEqual(entries[-1]['previewDrivers'],['studio'])
                for entry in entries:
                    if entry['sourceKind'] in ('native-adapted','builtin-svg'):
                        self.assertEqual(entry['supportedDrivers'],['codex']);self.assertTrue(entry['productionReady'])
                        self.assertEqual(entry['previewDrivers'],[])
                    else:
                        self.assertEqual(entry['supportedDrivers'],[]);self.assertFalse(entry['productionReady'])
                        self.assertEqual(entry['previewDrivers'],['studio'])
                self.assertEqual({p['sourceKind'] for p in entries[1:-1]},{'legacy-layout'})
                self.assertEqual(library.public_file(entries[0]['cover']).read_bytes(),b'page preview')
                self.assertEqual(library.snapshot('auto'),[])
                project=root/'project';start_project(project)
                bench=Workbench(project,dict(agentStateDir=str(root/'state'),python=sys.executable),None,
                    ModelSession(dict(model='not-called',protocol='chat-completions',endpoint='https://fixture.test/v1/chat/completions',apiKeyEnv='')))
                outline=dict(revision=1,outline=dict(pages=[dict(slideId='P01',title='One page')]))
                request=json.dumps(dict(goal='One page freeze',mode='create',driver='codex',templateId='native-codex',outlineRevision=1)).encode()
                with patch.object(bench,'_launch',side_effect=lambda job,lease:lease.close()) as launch,patch('pptflow.planning.draft.read_outline',return_value=outline):
                    job=bench.submit('agent',file_hash(project/'project.json'),request,'','','','native-selection')
                    metadata,frozen_input=bench.store.request(project,job['id']);frozen=metadata['templatePackages'][0]
                    self.assertEqual(metadata['executionRoute']['id'],'template-fill');self.assertEqual(metadata['outlineSnapshot'],outline)
                    self.assertEqual(frozen['adaptation'],adaptation)
                    self.assertEqual(base64.b64decode(frozen['nativePptxData']),(private/'native-codex/original.pptx').read_bytes())
                    self.assertEqual(frozen['frozenPreviewPages']['1']['sha256'],sha256(b'page preview').hexdigest())
                    (private/'native-codex/original.pptx').write_bytes(b'changed later')
                    (private/'native-codex/pack.json').write_text('{}')
                    self.assertEqual(bench.store.request(project,job['id']),(metadata,frozen_input));self.assertEqual(launch.call_count,1)
                    bench.store.update(project,job['id'],status='cancelled')

    def test_explicit_zero_padded_page_number_survives_export_field_conversion(self):
        from pathlib import Path
        import tempfile,zipfile
        from pptflow.agent.upstream_studio import preserve_page_number_format
        from lxml import etree as E
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);(root/'svg_output').mkdir();(root/'svg_output/002.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"><g id="page-number"><text>02</text></g></svg>')
            file=root/'deck.pptx';data=b'<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:p><a:fld type="slidenum"><a:rPr sz="1400"/><a:t>2</a:t></a:fld></a:p></p:sld>'
            with zipfile.ZipFile(file,'w') as z:z.writestr('ppt/slides/slide2.xml',data);z.writestr('ppt/media/photo.png',b'unchanged source image')
            preserve_page_number_format(file,root)
            with zipfile.ZipFile(file) as z:
                xml=E.fromstring(z.read('ppt/slides/slide2.xml'));ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
                self.assertEqual(xml.find('.//a:r/a:t',ns).text,'02');self.assertEqual(xml.find('.//a:r/a:rPr',ns).get('sz'),'1400');self.assertIsNone(xml.find('.//a:fld',ns));self.assertEqual(z.read('ppt/media/photo.png'),b'unchanged source image')

    def test_shared_masters_are_identical_including_blank_layouts(self):
        from lxml import etree as E
        from pptflow.template_library import manifests
        for manifest in manifests():
            pack=historical_snapshot(manifest['id'])[0];masters={}
            for layout in pack['layouts']:
                root=E.fromstring(layout['svg'].encode());key=root.get('data-pptx-master')
                layers=[E.tostring(n,method='c14n') for n in root if n.get('data-pptx-layer')=='master']
                if key in masters:self.assertEqual(layers,masters[key],(manifest['id'],layout['path']))
                masters[key]=layers

    def test_private_pack_resources_are_frozen_and_cannot_shadow_builtin(self):
        import tempfile,shutil
        from pathlib import Path
        from unittest.mock import patch
        from pptflow import template_library as library
        with tempfile.TemporaryDirectory() as temporary,patch.object(library,'PRIVATE_PACKS',Path(temporary)):
            root=Path(temporary)/'private-example';(root/'templates').mkdir(parents=True);(root/'public').mkdir()
            pack=json.loads((pack_folder('research-defense')/'pack.json').read_text(encoding='utf-8'));pack.update(id='private-example',layouts=[dict(file='templates/blank.svg',title='自由构图',role='blank')])
            (root/'pack.json').write_text(json.dumps(pack),encoding='utf-8');shutil.copyfile(pack_folder('research-defense')/'templates/blank.svg',root/'templates/blank.svg')
            shutil.copyfile(public_folder('research-defense')/'overview.png',root/'public/overview.png')
            (root/'public/preview.json').write_text(json.dumps(dict(renderer='Microsoft PowerPoint',slides=[dict(image='/template-library/private-example/overview.png',title='总览')])));(root/'public/template.pptx').write_bytes(b'loader fixture')
            entry=next(p for p in library.catalog()['templates'] if p['id']=='private-example');self.assertTrue(entry['private'])
            frozen=library.snapshot('private-example')[0];before=frozen['layouts'][0]['svg'];(root/'templates/blank.svg').write_text('changed')
            self.assertEqual(library.prototype(frozen['layouts'][0]['path'],[frozen]),before)
            self.assertEqual(library.public_file(entry['overview']),root/'public/overview.png')
            duplicate=Path(temporary)/'research-defense';duplicate.mkdir();(duplicate/'pack.json').write_bytes((pack_folder('research-defense')/'pack.json').read_bytes())
            with self.assertRaisesRegex(ValueError,'重复'):library.manifests()

    def test_template_photo_bytes_stay_out_of_model_text_but_in_native_master(self):
        from pptflow.agent.upstream_studio import design_svg
        source='<svg xmlns="http://www.w3.org/2000/svg"><image id="photo" data-pptx-layer="master" href="data:image/png;base64,YWJj" x="0" y="0" width="1280" height="720"/></svg>'
        self.assertNotIn('YWJj',design_svg(source,[]))
        self.assertIn('YWJj',apply_template('<svg xmlns="http://www.w3.org/2000/svg"/>','workbench/private/blank.svg',source))

    def test_owned_single_page_edit_keeps_the_frozen_native_workflow(self):
        from unittest.mock import patch
        from pptflow.agent.tools import ToolContext,ReviseSlide,revise_slide
        from pptflow.agent.goal import GoalRequest
        ctx=ToolContext(None,{},'turn-1',APP,GoalRequest(goal='只调整第二页',reviewSlides=['page2']),{}, {},dict(skillBundle=dict(workflow=dict(productionProfile='ppt-master'))),None,lambda _:None)
        with patch('pptflow.agent.upstream_studio.source_snapshot',return_value={'templatePack':{'id':'research-defense'}}),patch('pptflow.agent.upstream_studio.studio',return_value={'status':'generated'}) as studio:
            revise_slide(ctx,ReviseSlide(tool='revise_slide',slideId='page2',instruction='统一字体'))
            args,kwargs=studio.call_args;self.assertEqual(args[0].request.reviewSlides,['page2']);self.assertEqual(kwargs['revisions'],{'page2':'统一字体'})
        with self.assertRaisesRegex(ValueError,'指定'):
            revise_slide(ctx,ReviseSlide(tool='revise_slide',slideId='page3',instruction='修改'))

    def test_actionable_font_warning_is_repaired_without_requiring_full_redesign(self):
        from pptflow.agent.upstream_studio import repair_targets
        page=dict(slideId='page',redesign=False,instruction='',issues=[dict(severity='warning',fix='恢复主题标题字体')])
        self.assertEqual(repair_targets(dict(pages=[page]),1)[0]['instruction'],'恢复主题标题字体')
        self.assertEqual(repair_targets(dict(pages=[page]),3),[])
        page['issues'][0]['severity']='suggestion';self.assertEqual(repair_targets(dict(pages=[page]),1),[])
        from pptflow.planning.pages import native_page
        with self.assertRaisesRegex(ValueError,'不提供freeform'):
            native_page(dict(slides=[dict(layoutId='freeform')]),dict(layouts={}),{})

    def test_archived_packs_have_matching_native_chart_table_and_fonts(self):
        packs=[p for p in catalog(include_retired=True)['templates'] if p['kind']=='design' and not p.get('private')]
        self.assertEqual({p['id'] for p in packs},{'business-review','product-proposal','research-defense','editorial-story'})
        for entry in packs:
            pack=historical_snapshot(entry['id'])[0];theme=pack['theme'];deck=Presentation(public_file(entry['download']))
            self.assertEqual(len(deck.slides),entry['pages'])
            for page in entry['slides']:self.assertTrue(public_file(page['image']).is_file())
            self.assertGreaterEqual(len(deck.slide_masters),2)
            chart=next(s.chart for page in deck.slides for s in page.shapes if s.has_chart)
            self.assertEqual(list(chart.series[0].values),[32,51,68,87]);self.assertEqual(list(chart.series[1].values),[40,50,65,80])
            self.assertEqual(str(chart.series[0].format.fill.fore_color.rgb),theme['colors']['accent'][1:])
            self.assertEqual(str(chart.series[1].format.fill.fore_color.rgb),theme['colors']['secondary'][1:])
            table=next(s.table for page in deck.slides for s in page.shapes if s.has_table)
            self.assertEqual(str(table.cell(0,0).fill.fore_color.rgb),theme['colors']['accent'][1:]);self.assertEqual(table.cell(4,3).text,'2026')
            from zipfile import ZipFile
            from lxml import etree as E
            ns={'a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
            with ZipFile(public_file(entry['download'])) as archive:
                for name in archive.namelist():
                    if name.startswith('ppt/theme/theme') and name.endswith('.xml'):
                        part=E.fromstring(archive.read(name))
                        self.assertEqual(part.find('.//a:clrScheme/a:accent1/a:srgbClr',ns).get('val'),theme['colors']['accent'][1:])
            font=table.cell(1,1).text_frame.paragraphs[0].runs[0].font.name
            if font=='+mn-lt':
                from zipfile import ZipFile
                from lxml import etree as E
                with ZipFile(public_file(entry['download'])) as archive:
                    for name in archive.namelist():
                        if name.startswith('ppt/theme/theme') and name.endswith('.xml'):
                            minor=E.fromstring(archive.read(name)).find('.//{http://schemas.openxmlformats.org/drawingml/2006/main}minorFont')
                            self.assertEqual(minor[0].get('typeface'),theme['typography']['body'])
            else:self.assertEqual(font,theme['typography']['body'])

    def test_snapshot_supplies_prototype_and_keeps_image_bytes_out_of_text_context(self):
        pack=historical_snapshot('research-defense')[0];layout=pack['layouts'][0];source=prototype(layout['path'],[pack])
        self.assertIn('SimSun',source);self.assertTrue(template_contract(layout['path'],source)['slots'])
        self.assertNotIn('overviewData',json.dumps(summary(pack)));self.assertNotIn('svg',summary(pack)['layouts'][0])
        self.assertRegex(pack['resourceHash'],r'^[0-9a-f]{64}$')
        with self.assertRaisesRegex(ValueError,'冻结'):prototype(layout['path'],[])
        with self.assertRaisesRegex(ValueError,'不存在'):snapshot('missing-pack')
        with self.assertRaisesRegex(ValueError,'路径|发布'):public_file('/template-library/research-defense/../../pack.json')
        blank=next(p for p in pack['layouts'] if p['role']=='blank')
        svg='<svg xmlns="http://www.w3.org/2000/svg"><g id="headline" data-pptx-bounds="80 80 800 100"><text font-family="SimSun">标题<tspan>续行</tspan></text></g></svg>'
        from lxml import etree as E
        result=E.fromstring(apply_template(svg,blank['path'],blank['svg'],pack['theme']).encode())
        self.assertTrue(all(e.get('font-family')=='SimSun' for e in result.iter() if E.QName(e).localname in ('text','tspan')))

    def test_new_theme_does_not_change_old_workflow_or_unselected_legacy_contract(self):
        self.assertNotIn('templateThemes',load_bundle('presentation@13').workflow.model_dump(mode='json'))
        self.assertTrue(load_bundle('presentation@14').workflow.templateThemes)
        self.assertEqual(snapshot('presentation_core'),[])
        item=NativeObject(id='data',kind='chart',dataRef='sample',box=dict(x=80,y=160,w=700,h=400))
        data=dict(categories=['A'],series=[dict(name='测试',values=[12])])
        legacy=data_object(item,data);theme=historical_snapshot('editorial-story')[0]['theme'];themed=data_object(item,data,theme)
        read=lambda node:json.loads(node[0].text)
        self.assertEqual(read(legacy)['style']['colors'][0],item.fill)
        self.assertEqual(read(themed)['style']['colors'][0],theme['colors']['accent'])
