"""Evidence binding, computation confidence, gaps and executable planning revisions."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from pptflow.runtime import APP,read_json,write_json,init_project,sha256
from pptflow.contracts import load_project,ClaimLedger
from pptflow.planning.evidence import calculate,resolve_ledger
from pptflow.planning.service import prepare_plan,plan_project


class Planning(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)/'project';init_project(self.root,True)
        source=self.root/'sources/data.csv';source.write_text('类别,城市数（个）,年份\n达标,222,2024\n超标,117,2024\n',encoding='utf-8')
        spec=read_json(self.root/'project.json')
        loc=dict(sourceId='src',cell='B2:B3')
        spec['sources']=[dict(sourceId='src',path='sources/data.csv',origin='合成测试来源',sha256=sha256(source))]
        spec['documents']=[dict(sourceId='src',parser='fixture',blocks=[dict(blockId='src-block',kind='table',locator=loc,rows=[['222'],['117']])])]
        spec['datasets'].append(dict(datasetId='real',categories=['达标','超标'],series=[dict(name='城市数',values=[222,117])],unit='个',period='2024',synthetic=False,sourceRefs=[loc]))
        write_json(self.root/'project.json',spec);self.spec=load_project(self.root).model_dump(mode='json')
        self.theme=read_json(APP/'themes/research-editorial.json');self.catalog=read_json(APP/'layouts/research-editorial.json')
        facts=[dict(claimId=id,text=text,kind='fact',status='verified',unit='个',period='2024',metric=id,scope='339个城市',reviewNote='测试fixture数值已对照',
            datasetBinding=dict(datasetId='real',categoryIndex=index)) for id,text,index in [('attained','达标城市222个',0),('exceeded','超标城市117个',1)]]
        self.input=dict(schemaVersion=1,catalogRef='research-editorial@1',narrative='结论及证据',ledger=dict(claims=facts+[
            dict(claimId='total',text='总计339个城市',kind='calculation',unit='个',period='2024',inputs=['attained','exceeded'],formula='{attained}+{exceeded}',precision=0)]),
            slides=[dict(slideId='first',layoutId='section',headline='达标情况',label='TEST',footer='合成测试fixture',
                objective='回答城市数量',speakerNotes='先交代总体再说明分类。',durationSeconds=30,claimIds=['attained','exceeded','total'],
                slots=dict(chapter=dict(type='text',text='01'),scope=dict(type='text',claimRef='total')))],assetTasks=[])

    def test_dataset_binding_and_formula_chain(self):
        ledger=resolve_ledger(self.spec,ClaimLedger.model_validate(self.input['ledger']));claims={c['claimId']:c for c in ledger['claims']}
        self.assertEqual(claims['total']['value'],339);self.assertEqual(claims['total']['status'],'verified')
        self.assertEqual(claims['total']['evidence'],claims['attained']['evidence'])
        for change,message in [(dict(value=223),'differs from dataset'),(dict(unit='%'),'unit/period'),(dict(reviewNote=''),'reviewNote')]:
            bad=deepcopy(self.input['ledger']);bad['claims'][0].update(change)
            with self.assertRaisesRegex(ValueError,message):resolve_ledger(self.spec,ClaimLedger.model_validate(bad))

    def test_formula_language_cycles_and_unknown_locators(self):
        for expression,inputs,values in [('__import__("os")+{a}',['a'],dict(a=1)),('{a}**2',['a'],dict(a=1)),('{a}/0',['a'],dict(a=1)),('{missing}', ['a'],dict(a=1))]:
            with self.subTest(expression=expression),self.assertRaises(ValueError):calculate(expression,inputs,values)
        bad=deepcopy(self.input['ledger']);bad['claims'][0].update(kind='calculation',datasetBinding=None,inputs=['total'],formula='{total}')
        with self.assertRaisesRegex(ValueError,'cycle'):resolve_ledger(self.spec,ClaimLedger.model_validate(bad))
        bad=deepcopy(self.input['ledger']);bad['claims'][0].update(datasetBinding=None,evidence=[dict(sourceId='src',cell='Z99')])
        with self.assertRaisesRegex(ValueError,'locator'):resolve_ledger(self.spec,ClaimLedger.model_validate(bad))

    def test_competing_values_and_explicit_adoption(self):
        bad=deepcopy(self.input['ledger']);other=deepcopy(bad['claims'][0]);other.update(claimId='other',datasetBinding=None,value=221,evidence=[dict(sourceId='src',cell='B2:B3')]);bad['claims'].append(other)
        ledger=resolve_ledger(self.spec,ClaimLedger.model_validate(bad));claims={c['claimId']:c for c in ledger['claims']}
        self.assertEqual(claims['attained']['status'],'disputed');self.assertEqual(claims['total']['status'],'unverified')
        self.assertEqual(len(ledger['conflicts']),1)
        bad['conflicts']=[dict(**ledger['conflicts'][0])];bad['conflicts'][0].update(adoptedClaimId='attained',decisionNote='本测试采用已绑定数据集的值，另一个值保留为争议')
        ledger=resolve_ledger(self.spec,ClaimLedger.model_validate(bad));claims={c['claimId']:c for c in ledger['claims']}
        self.assertEqual(claims['total']['status'],'verified');self.assertEqual(claims['other']['status'],'disputed')

    def test_inference_cannot_upgrade_a_calculation(self):
        raw=deepcopy(self.input['ledger']);raw['claims'][0].update(kind='inference',datasetBinding=None,value=222,evidence=[dict(sourceId='src',cell='B2:B3')],qualifier='仅作解释')
        ledger=resolve_ledger(self.spec,ClaimLedger.model_validate(raw));self.assertEqual(ledger['claims'][2]['status'],'unverified')
        plan=deepcopy(self.input);plan['ledger']=raw
        prepared=prepare_plan(self.spec,plan,self.theme,self.catalog);self.assertTrue(prepared['gaps'])

    def test_missing_required_material_and_budget_preserve_current(self):
        for alteration in ('asset','budget','unverified'):
            plan=deepcopy(self.input)
            if alteration=='asset':plan['assetTasks']=[dict(taskId='missing',slideId='first',kind='image',assetRef='not-present',purpose='必需证据图')]
            if alteration=='budget':plan['slides'][0]['durationSeconds']=9999
            if alteration=='unverified':plan['ledger']['claims'][0]['status']='unverified'
            file=self.root/'plan.json';write_json(file,plan)
            before=(self.root/'project.json').read_bytes();manifest=(self.root/'manifest.json').read_bytes()
            result=plan_project(self.root,file)
            self.assertEqual(result['status'],'needs_materials');self.assertFalse(result['published'])
            self.assertEqual(before,(self.root/'project.json').read_bytes());self.assertEqual(manifest,(self.root/'manifest.json').read_bytes())
            self.assertTrue((Path(result['report']).parent/'outline.json').is_file());self.assertFalse(list((self.root/'revisions').iterdir()))

    def test_published_artifacts_and_notes_are_bound(self):
        plan=deepcopy(self.input)
        plan['slides'][0]['slots']['scope']=dict(type='text',claimRef='total',field='value',decimals=0,suffix='个城市')
        plan['slides'].append(dict(**deepcopy(plan['slides'][0])));plan['slides'][1].update(slideId='appendix',section='appendix',durationSeconds=9999)
        plan['assetTasks']=[dict(taskId='later-data',slideId='appendix',kind='chart',required=False,purpose='可选年度序列，尚无原始数据')]
        file=self.root/'plan.json';write_json(file,plan);manifest=(self.root/'manifest.json').read_bytes()
        result=plan_project(self.root,file);self.assertEqual(result['status'],'planned')
        revision=Path(result['receipt']).parent;receipt=read_json(result['receipt'])
        for name,digest in receipt['files'].items():self.assertEqual(sha256(revision/name),digest)
        spec=load_project(self.root);self.assertEqual(spec.deck.slides[0].elements[-1].text,'339个城市')
        self.assertFalse(any(e.id in ('label','footer') for e in spec.deck.slides[0].elements))
        self.assertIn('审核标签',spec.deck.slides[0].notes)
        self.assertIn('CSV!B2:B3',spec.deck.slides[0].notes);self.assertIn('{attained}+{exceeded}',spec.deck.slides[0].notes)
        self.assertEqual(read_json(self.root/'claims.json'),spec.ledger.model_dump(mode='json'))
        self.assertEqual(manifest,(self.root/'manifest.json').read_bytes())
        outline=read_json(revision/'outline.json');self.assertEqual(outline['mainSeconds'],30);self.assertEqual(outline['appendixSeconds'],9999)
        self.assertEqual(read_json(revision/'asset-plan.json')['tasks'][0]['status'],'missing')

    def test_bad_input_and_density_do_not_publish(self):
        for change,error in [(lambda p:p['slides'][0].update(claimIds=['unknown']),'Unknown page claim'),
            (lambda p:p['slides'][0].update(headline='长'*100),'超过'),
            (lambda p:p['slides'][0]['slots']['scope'].update(claimRef='unknown'),'Slot claim')]:
            plan=deepcopy(self.input);change(plan);file=self.root/'plan.json';write_json(file,plan)
            before=(self.root/'project.json').read_bytes()
            with self.assertRaisesRegex(ValueError,error):plan_project(self.root,file)
            self.assertEqual(before,(self.root/'project.json').read_bytes())

    def test_table_claim_cells_and_chart_source_match(self):
        plan=deepcopy(self.input)
        plan['slides'][0].update(layoutId='comparison',slots=dict(conclusion=dict(type='text',text='明确数量与来源')))
        plan['assetTasks']=[dict(taskId='table',slideId='first',slot='table',kind='table',purpose='分类计数',claimIds=['attained','exceeded'],
            rows=[['类别','城市数'],['达标',dict(claimRef='attained',decimals=0)],['超标',dict(claimRef='exceeded',decimals=0)]])]
        result=prepare_plan(self.spec,plan,self.theme,self.catalog)
        self.assertEqual(result['content']['slides'][0]['slots']['table']['rows'][1],['达标','222'])
        plan['assetTasks']=[dict(taskId='wrong-chart',slideId='first',kind='chart',purpose='测试',dataRef=self.spec['datasets'][0]['datasetId'],claimIds=['attained'])]
        with self.assertRaisesRegex(ValueError,'Synthetic chart'):prepare_plan(self.spec,plan,self.theme,self.catalog)


if __name__=='__main__':unittest.main()
