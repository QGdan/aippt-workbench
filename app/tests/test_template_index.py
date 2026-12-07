"""Preview deduplication, incremental imports and resumable visual labels."""
import json
from io import BytesIO
from PIL import Image
from test_agent_goal import GoalFixture
from pptflow.template_index import TemplateIndex,directory
from pptflow.runtime import sha256


class TemplateIndexTests(GoalFixture):
    def test_retired_svg_links_remain_reference_only_with_cached_quark_preview(self):
        from pptflow.template_library import RETIRED_SVG_PACKS
        image=self.base/'preview.png';Image.new('RGB',(20,20),'white').save(image)
        index=TemplateIndex(self.base/'index')
        for pack_id in RETIRED_SVG_PACKS:
            index.import_records([dict(title=pack_id,pptRef='quark:'+pack_id,templatePackId=pack_id,previewFile=str(image))])
        for record in index.search()['items']:
            self.assertFalse(record['adapted']);self.assertFalse(record['productionReady'])
            self.assertEqual(record['sourceKind'],'reference');self.assertEqual(record['supportedDrivers'],[])
            self.assertEqual(record['previewDrivers'],[])
            self.assertEqual(record['preview'],'/api/template-index/'+record['id']+'/preview')
            self.assertTrue(index.preview(record['id']).is_file())
            self.assertIn(record['templatePackId'],RETIRED_SVG_PACKS)

    def test_adapted_requires_an_available_registered_pack_and_keeps_preview_cache(self):
        from unittest.mock import patch
        image=self.base/'preview.png';Image.new('RGB',(20,20),'white').save(image)
        index=TemplateIndex(self.base/'index');entry=dict(title='私有参考',pptRef='quark:ppt',previewRef='quark:image',previewFile=str(image))
        index.import_records([entry]);before=index.search()['items'][0]
        index.import_records([dict(title=entry['title'],pptRef=entry['pptRef'],previewRef=entry['previewRef'],templatePackId='private-example')])
        with patch('pptflow.template_library.catalog',return_value={'templates':[]}):
            reference=index.get(before['id']);self.assertFalse(reference['adapted']);self.assertFalse(reference['productionReady']);self.assertEqual(reference['sourceKind'],'reference')
        with patch('pptflow.template_library.catalog',return_value={'templates':[dict(id='private-example',title='私有适配',kind='design',mode='native-pptx',supportedDrivers=['studio'])]}):
            after=index.get(before['id']);self.assertTrue(after['adapted']);self.assertEqual(after['previewHash'],before['previewHash'])
            self.assertEqual(after['supportedDrivers'],[]);self.assertEqual(after['previewDrivers'],['studio']);self.assertEqual(after['templateMode'],'native-pptx')
            self.assertFalse(after['productionReady']);self.assertEqual(after['sourceKind'],'native-legacy')

    def test_linked_codex_original_uses_published_preview_without_index_copy(self):
        from unittest.mock import patch
        index=TemplateIndex(self.base/'index')
        index.import_records([dict(title='Linked original',pptRef='local:original.pptx',templatePackId='native-example')])
        pack=dict(id='native-example',title='Original',kind='design',mode='native-pptx',supportedDrivers=['codex'],
            productionReady=True,sourceKind='native-adapted',cover='/template-library/native-example/01.jpg')
        with patch('pptflow.template_library.catalog',return_value={'templates':[pack]}):
            record=index.search()['items'][0]
            self.assertTrue(record['adapted']);self.assertTrue(record['productionReady']);self.assertEqual(record['sourceKind'],'native-adapted')
            self.assertEqual(record['preview'],pack['cover']);self.assertIsNone(record['previewFile'])

    def test_empty_or_missing_driver_list_is_not_production_ready(self):
        from unittest.mock import patch
        index=TemplateIndex(self.base/'index')
        index.import_records([dict(title='Preview',pptRef='local:preview.pptx',templatePackId='preview')])
        for drivers in (None,[],['studio'],['codex','studio']):
            for ready in (False,True):
                with self.subTest(drivers=drivers,ready=ready):
                    pack=dict(id='preview',title='Preview',kind='design',mode='native-pptx',productionReady=ready,cover='/preview.jpg')
                    if drivers is not None:pack['supportedDrivers']=drivers
                    with patch('pptflow.template_library.catalog',return_value={'templates':[pack]}):
                        record=index.search()['items'][0]
                    active=bool(ready and drivers and 'codex' in drivers)
                    self.assertEqual(record['productionReady'],active)
                    self.assertEqual(record['supportedDrivers'],['codex'] if active else [])
                    self.assertEqual(record['previewDrivers'],['studio'] if drivers and 'studio' in drivers else [])

    def test_legacy_layout_link_keeps_explicit_preview_metadata(self):
        from unittest.mock import patch
        index=TemplateIndex(self.base/'index')
        index.import_records([dict(title='Old layout',pptRef='local:old.pptx',templatePackId='old-layout')])
        pack=dict(id='old-layout',title='Old',kind='layout',sourceKind='legacy-layout',supportedDrivers=[],previewDrivers=['studio'],productionReady=False,cover='/old.jpg')
        with patch('pptflow.template_library.catalog',return_value={'templates':[pack]}):
            record=index.search()['items'][0]
        self.assertEqual((record['sourceKind'],record['previewDrivers']),('legacy-layout',['studio']))
        self.assertFalse(record['productionReady']);self.assertEqual(record['supportedDrivers'],[])
        self.assertEqual(record['preview'],'/old.jpg')

    def test_quark_signatures_do_not_duplicate_resources_or_clear_cached_preview(self):
        image=self.base/'preview.png';Image.new('RGB',(20,20),'white').save(image)
        index=TemplateIndex(self.base/'index')
        index.import_records([dict(title='模板',pptRef='quark:signature-a|ppt',previewRef='quark:signature-a|image',previewFile=str(image))])
        before=index.search()['items'][0]
        index.import_records([dict(title='模板',pptRef='quark:signature-b|ppt',previewRef='quark:signature-b|image')])
        after=index.search();self.assertEqual(after['total'],1);self.assertEqual(before['id'],after['items'][0]['id'])
        self.assertEqual(before['previewHash'],after['items'][0]['previewHash']);self.assertTrue(after['items'][0]['previewFile'])

    def test_duplicate_previews_share_labels_and_changed_preview_is_pending(self):
        image=self.base/'preview.png';Image.new('RGB',(320,180),'#285f75').save(image)
        index=TemplateIndex(self.base/'index');items=[dict(title='商务模板',pptRef='quark:ppt-'+str(i),previewFile=str(image),previewRef='quark:preview-'+str(i)) for i in range(2)]
        self.assertEqual(index.import_records(items)['changed'],2)
        self.assertEqual(index.import_records(items)['changed'],0)
        records=index.search()['items'];self.assertEqual(len({r['previewHash'] for r in records}),1)
        labels=dict(description='浅色背景的商务汇报总览',scenes=['工作汇报'],styles=['极简'],colors=['蓝白'],layouts=['流程图'],density='适中',limitations=['仅判断预览，原生编辑性未验证'])
        index.save_labels(records[0]['previewHash'],labels,'fixture')
        result=index.search('极简 蓝白');self.assertEqual(result['total'],2);self.assertEqual(result['stats']['tagged'],2)
        self.assertEqual(index.search(status='pending')['total'],0)
        self.assertEqual(index.search('%')['total'],0)
        Image.new('RGB',(320,180),'#975323').save(image);index.import_records([items[0]])
        changed=index.search('商务')['items'];self.assertEqual(sorted(r['status'] for r in changed),['pending','tagged'])

    def test_actual_task_uses_one_preview_and_second_task_reuses_labels(self):
        image=self.base/'preview.png';Image.new('RGB',(320,180),'#285f75').save(image)
        index=TemplateIndex(directory(self.config));index.import_records([dict(title='预览样例',pptRef='quark:example',previewFile=str(image))]);id=index.search()['items'][0]['id']
        labels=dict(description='合成纯色图，无可辨认模板页面',scenes=[],styles=[],colors=['蓝色'],layouts=[],density='无法判断',limitations=['不能据此判断可编辑性'])
        bench=self.bench()
        from unittest.mock import patch
        def reply(config,payload,key,timeout):
            self.assertEqual(payload['messages'][1]['content'][1]['type'],'image_url')
            return json.dumps(dict(choices=[dict(finish_reason='stop',message=dict(content=json.dumps(labels)))])),200,'fixture'
        with patch('pptflow.providers.text.send_model',side_effect=reply) as send:
            bench.submit('template-analyze',sha256(self.root/'project.json'),json.dumps(dict(ids=[id])).encode(),'','','');result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result)
        self.assertEqual(send.call_count,1)
        with self.send([]) as send:
            bench.submit('template-analyze',sha256(self.root/'project.json'),json.dumps(dict(ids=[id])).encode(),'','','');result=self.wait(bench)
        self.assertEqual(result['status'],'completed',result);self.assertEqual(send.call_count,0)
        self.assertEqual(index.get(id)['labels'],labels)

    def test_inventory_pairs_preview_names_without_reading_ppt_files(self):
        from pptflow.template_inventory import pair_inventory,local_inventory,quark_inventory
        folder=self.base/'library';folder.mkdir();(folder/'商务方案.pptx').write_bytes(b'Not opened as a PowerPoint')
        Image.new('RGB',(20,20),'white').save(folder/'商务方案_预览图.png')
        values=list(pair_inventory(local_inventory(folder)))
        self.assertEqual(len(values),1);self.assertTrue(values[0]['pptRef'].endswith('.pptx'))
        cloud=[dict(fid='ppt',parent_fid='folder',filename='商务方案.pptx',category=4),dict(fid='image',parent_fid='folder',filename='商务方案_预览图.jpg',category=3,big_thumbnail='https://example.com/preview.jpg')]
        value=list(pair_inventory(quark_inventory(cloud)))[0];self.assertEqual(value['pptRef'],'quark:ppt');self.assertEqual(value['previewUrl'],'https://example.com/preview.jpg')
        cloud[0]['parent_fid']='signature-a|folder';cloud[1]['parent_fid']='signature-b|folder'
        value=list(pair_inventory(quark_inventory(cloud)))[0];self.assertEqual(value['pptRef'],'quark:ppt')
        cloud[1]['parent_fid']='signature-c|other-folder'
        self.assertEqual(list(pair_inventory(quark_inventory(cloud)))[0]['pptRef'],'')
