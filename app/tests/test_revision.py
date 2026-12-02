"""Object changes, shared data dependencies and atomic validation before publication."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from pptflow.runtime import APP, init_project, read_json, write_json, sha256
from pptflow.contracts import Project, ClaimLedger
from pptflow.compiler import connector_geometry
from pptflow.layouts import compose
from pptflow.planning.evidence import resolve_ledger
from pptflow.revision import prepare_revision, revise_project
from pptflow.providers.tasks import validate_output


class Revision(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)/'project';init_project(self.root, True)
        self.spec = Project.model_validate(read_json(self.root/'project.json')).model_dump(mode='json')

    def operation(self, slide, element, op, value):
        return dict(slideId=slide, elementId=element, op=op, value=value)

    def patch(self, operations):
        return dict(baseRevision=self.spec['deck']['revision'], operations=operations)

    def test_object_edits_keep_theme_and_other_pages_and_follow_bound_node(self):
        slides=self.spec['deck']['slides'];flow=slides[3]
        node=next(e for e in flow['elements'] if e['type']=='shape' and e.get('text'))
        edge=next(e for e in flow['elements'] if e['type']=='connector' and e['sourceElementId']==node['id'])
        original=connector_geometry(Project.model_validate(self.spec).deck.slides[3],Project.model_validate(self.spec).deck.slides[3].elements[flow['elements'].index(edge)])
        operations=[self.operation(flow['slideId'],node['id'],'setText','新版流程'),
                    self.operation(flow['slideId'],node['id'],'setStyle',dict(fill='gold')),
                    self.operation(flow['slideId'],node['id'],'setBox',dict(y=node['boxPt']['y']+20))]
        result,receipt=prepare_revision(self.spec,self.patch(operations))
        self.assertEqual(result['theme'],self.spec['theme']);self.assertEqual(result['deck']['slides'][:3],slides[:3])
        self.assertEqual(receipt['affectedSlides'],[flow['slideId']]);self.assertEqual(len(receipt['changes']),3)
        page=Project.model_validate(result).deck.slides[3];changed=connector_geometry(page,page.elements[flow['elements'].index(edge)])
        self.assertNotEqual(changed,original)
        self.assertEqual(self.spec['deck']['slides'],slides)

    def test_shared_data_and_table_updates_report_every_reference(self):
        spec=deepcopy(self.spec);page=deepcopy(spec['deck']['slides'][1]);page['slideId']='shared-chart';spec['deck']['slides'].append(page)
        chart=next(e for e in page['elements'] if e['type']=='chart');data=next(d for d in spec['datasets'] if d['datasetId']==chart['dataRef'])
        series=deepcopy(data['series']);series[0]['values'][0]+=5
        table=next(e for e in spec['deck']['slides'][2]['elements'] if e['type']=='table');rows=deepcopy(table['rows']);rows[1][1]='更新后'
        operations=[self.operation(page['slideId'],chart['id'],'updateData',dict(series=series)),self.operation(spec['deck']['slides'][2]['slideId'],table['id'],'updateData',dict(rows=rows))]
        result,receipt=prepare_revision(spec,self.patch(operations))
        self.assertEqual(receipt['changes'][0]['affectedSlides'],[spec['deck']['slides'][1]['slideId'],'shared-chart'])
        self.assertEqual(next(d for d in result['datasets'] if d['datasetId']==chart['dataRef'])['series'],series)
        self.assertEqual(next(e for e in result['deck']['slides'][2]['elements'] if e['type']=='table')['rows'],rows)

    def test_numeric_edits_cannot_disagree_with_reviewed_claim(self):
        spec=deepcopy(self.spec);chart=next(e for e in spec['deck']['slides'][1]['elements'] if e['type']=='chart');data=next(d for d in spec['datasets'] if d['datasetId']==chart['dataRef'])
        loc=dict(sourceId='fixture',cell='B2');spec['sources']=[dict(sourceId='fixture',path='sources/fixture.csv',origin='test fixture')]
        data.update(synthetic=False,sourceRefs=[loc]);value=data['series'][0]['values'][0]
        spec['ledger']['claims']=[dict(claimId='reviewed',text='fixture value',kind='fact',status='verified',reviewNote='fixture only',value=value,unit=data['unit'],period=data['period'],evidence=[loc],datasetBinding=dict(datasetId=data['datasetId'],categoryIndex=0))]
        for s in spec['deck']['slides']:s['claimIds']=[]
        spec['ledger']=resolve_ledger(spec,ClaimLedger.model_validate(spec['ledger']))
        series=deepcopy(data['series']);series[0]['values'][0]+=1
        with self.assertRaisesRegex(ValueError,'differs from dataset'):
            prepare_revision(spec,self.patch([self.operation(spec['deck']['slides'][1]['slideId'],chart['id'],'updateData',dict(series=series))]))

    def test_replace_layout_keeps_claims_notes_and_correct_page_number(self):
        content=dict(catalogRef='research-editorial@1',slides=[dict(slideId=id,layoutId='section',headline='模板换页验证',label='LOCAL FIXTURE',footer='示例',notes='保留原有讲稿与限定',claimIds=['synthetic-note'],slots=dict(chapter=dict(type='text',text='01'),scope=dict(type='text',text='模板测试内容'))) for id in ['first','second']])
        spec=compose(self.spec,content,read_json(APP/'themes/research-editorial.json'),read_json(APP/'layouts/research-editorial.json'))
        patch=dict(baseRevision=spec['deck']['revision'],operations=[self.operation('second','headline','replaceSlide',dict(layoutId='summary',slots={**{f'point{i}':dict(type='text',text=f'第{i}个保留要点') for i in range(1,4)},'next':dict(type='text',text='下一步验证')}))])
        result,receipt=prepare_revision(spec,patch)
        self.assertEqual(result['deck']['slides'][0],spec['deck']['slides'][0]);self.assertEqual(result['theme'],spec['theme'])
        page=result['deck']['slides'][1];self.assertEqual(page['role'],'summary');self.assertEqual(page['notes'],spec['deck']['slides'][1]['notes']);self.assertEqual(page['claimIds'],['synthetic-note'])
        self.assertEqual(next(e['text'] for e in page['elements'] if e['id']=='page'),'02 / 02')
        self.assertEqual(receipt['affectedSlides'],['second'])
        custom=read_json(APP/'layouts/research-editorial.json');custom['revision']=2
        custom['layouts']['summary-variant']=custom['layouts']['summary']
        patch['operations'][0]['value']['layoutId']='summary-variant'
        self.assertEqual(validate_output('revise',patch,spec,catalog=custom)['baseRevision'],spec['deck']['revision'])
        patch['operations'][0]['value']['layoutId']='summary'
        patch['operations'][0]['value']['slots']['point1']['text']='长'*100
        with self.assertRaisesRegex(ValueError,'容量'):prepare_revision(spec,patch)

    def test_later_edit_uses_saved_variant_capacity(self):
        catalog=read_json(APP/'layouts/research-editorial.json')
        variant=deepcopy(catalog['layouts']['summary'])
        variant['slots']['point1']['capacity']['maxLines']=3
        catalog['layouts']['summary-variant']=variant
        slots={f'point{i}':dict(type='text',text='一\n二\n三' if i==1 else '要点') for i in range(1,4)}
        slots['next']=dict(type='text',text='下一步')
        content=dict(catalogRef='research-editorial@1',slides=[dict(slideId='variant-page',
            layoutId='summary-variant',headline='原有标题',label='FIXTURE',footer='示例',slots=slots)])
        spec=compose(self.spec,content,read_json(APP/'themes/research-editorial.json'),catalog)
        patch=dict(baseRevision=spec['deck']['revision'],operations=[self.operation('variant-page','headline','setText','修改后的标题')])
        result,_=prepare_revision(spec,patch,catalog)
        self.assertEqual(result['deck']['slides'][0]['layoutId'],'summary-variant')
        patch['operations'][0]=self.operation('variant-page','point1','setText','一\n二\n三\n四')
        with self.assertRaisesRegex(ValueError,'超过 3 个显式行'):prepare_revision(spec,patch,catalog)

    def test_invalid_patch_and_dry_run_preserve_project_and_build_pointer(self):
        write_json(self.root/'project.json',self.spec);manifest=read_json(self.root/'manifest.json');manifest['currentBuild']='previous-reviewed';write_json(self.root/'manifest.json',manifest)
        before=sha256(self.root/'project.json');slide=self.spec['deck']['slides'][0];text=next(e for e in slide['elements'] if e['type']=='text')
        valid=self.operation(slide['slideId'],text['id'],'setText','补丁修改后的标题')
        for operations in [[valid,self.operation(slide['slideId'],'missing','setText','x')],[self.operation(slide['slideId'],text['id'],'setStyle',dict(fill='gold'))],[self.operation(slide['slideId'],text['id'],'setBox',dict(x=9999))]]:
            patch=self.root/'patch.json';write_json(patch,self.patch(operations))
            with self.assertRaises(ValueError):revise_project(self.root,patch)
            self.assertEqual(sha256(self.root/'project.json'),before);self.assertEqual(list((self.root/'revisions').iterdir()),[])
        write_json(patch,self.patch([valid]));check=revise_project(self.root,patch,dry_run=True)
        self.assertFalse(check['published']);self.assertEqual(sha256(self.root/'project.json'),before)
        result=revise_project(self.root,patch);receipt=read_json(result['receipt']);folder=Path(result['receipt']).parent
        for name,value in receipt['files'].items():self.assertEqual(sha256(folder/name),value)
        self.assertEqual(read_json(self.root/'manifest.json')['currentBuild'],'previous-reviewed')
        with self.assertRaisesRegex(ValueError,'baseRevision'):revise_project(self.root,patch)
        with self.assertRaisesRegex(ValueError,'unknown object'):
            validate_output('revise',self.patch([self.operation(slide['slideId'],'missing','setText','x')]),self.spec)

    def test_asset_replacement_requires_matching_kind_and_fixed_svg_conversion(self):
        page=self.spec['deck']['slides'][0];image=next(e for e in page['elements'] if e['type']=='image')
        spec=deepcopy(self.spec);asset=deepcopy(spec['assetManifest']['assets'][0]);asset['assetId']='second-image';spec['assetManifest']['assets'].append(asset)
        result,_=prepare_revision(spec,self.patch([self.operation(page['slideId'],image['id'],'replaceAsset','second-image')]))
        self.assertEqual(next(e for e in result['deck']['slides'][0]['elements'] if e['id']==image['id'])['assetRef'],'second-image')
        with self.assertRaisesRegex(ValueError,'unknown asset'):
            prepare_revision(spec,self.patch([self.operation(page['slideId'],image['id'],'replaceAsset','missing')]))


if __name__=='__main__':unittest.main()
