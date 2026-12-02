"""Source linkage, extraction boundaries and failed-import preservation."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
import fitz
from openpyxl import Workbook
from pptflow.runtime import init_project, read_json, write_json, sha256
from pptflow.contracts import load_project
from pptflow.ingest import ingest_project
from pptflow.ingest.models import DatasetSelection
from pptflow.ingest.tabular import read_tables, dataset_from_selection


def mapping(**changes):
    result=dict(datasetId='real-count',sheet=None,categories='A2:A3',series=[dict(name='城市数',cells='B2:B3')],
                unit='个',unitCell='B1',period='2024',periodCells='D2:D3')
    result.update(changes)
    return DatasetSelection.model_validate(result)


class Ingest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.folder=Path(self.temp.name);self.root=self.folder/'project';init_project(self.root,True)

    def csv(self, text='类别,城市数（个）,城市占比（%）,报告年份\n达标,222,65.5,2024\n超标,117,34.5,2024\n'):
        file=self.folder/'data.csv';file.write_text(text,encoding='utf-8-sig');return file

    def test_csv_values_units_period_and_invalid_ranges(self):
        tables=read_tables(self.csv());data=dataset_from_selection(tables,mapping(),'csv-real')
        self.assertEqual(data['series'][0]['values'],[222,117]);self.assertFalse(data['synthetic'])
        self.assertEqual(data['period'],'2024');self.assertEqual(data['sourceRefs'][-1]['cell'],'D2:D3')
        for changes,error in [({'unit':'万元'},'Unit cell'),({'period':'2023'},'Period cells'),
            ({'sheet':'不存在'},'sheet not found'),({'categories':'A1:B2'},'single column'),
            ({'series':[dict(name='错行',cells='B1:B2')]},'same rows')]:
            with self.subTest(changes=changes),self.assertRaisesRegex(ValueError,error):
                dataset_from_selection(tables,mapping(**changes),'csv-real')
        for value in ('','NaN','1,000','65.5%','=1+1','1e999'):
            bad=deepcopy(tables);bad[0]['rows'][1][1]=value
            with self.subTest(value=value),self.assertRaises(ValueError):dataset_from_selection(bad,mapping(),'csv-real')
        bad=deepcopy(tables);bad[0]['rows'][2][0]='达标'
        with self.assertRaisesRegex(ValueError,'Duplicate category'):dataset_from_selection(bad,mapping(),'csv-real')

    def test_xlsx_sheet_formula_merge_and_missing_preservation(self):
        book=Workbook();sheet=book.active;sheet.title='数据'
        for row in read_tables(self.csv())[0]['rows']:sheet.append(row)
        sheet['B2']='=111*2';sheet['C3']=None;sheet.merge_cells('E1:F1')
        file=self.folder/'data.xlsx';book.save(file);book.close()
        tables=read_tables(file)
        self.assertEqual(tables[0]['formulas'],['B2']);self.assertIsNone(tables[0]['rows'][2][2])
        with self.assertRaisesRegex(ValueError,'Formula cells'):dataset_from_selection(tables,mapping(sheet='数据'),'xlsx-real')
        tables[0]['formulas']=[];tables[0]['rows'][1][1]='222'
        with self.assertRaisesRegex(ValueError,'merged cells'):
            dataset_from_selection(tables,mapping(sheet='数据',unitCell='E1'),'xlsx-real')

    def test_publish_no_clobber_and_upstream_validation(self):
        file=self.csv();selected=self.folder/'selection.json'
        write_json(selected,dict(datasets=[mapping().model_dump(mode='json')]))
        manifest=(self.root/'manifest.json').read_bytes()
        result=ingest_project(self.root,file,'csv-real','正文人工校对转录',selected)
        self.assertTrue(result['published']);spec=load_project(self.root)
        self.assertEqual(spec.datasets[-1].series[0].values,[222,117])
        original=(self.root/'project.json').read_bytes()
        with self.assertRaisesRegex(ValueError,'already published'):ingest_project(self.root,file,'csv-real','再次导入',selected)
        selected_data=read_json(selected);selected_data['datasets'][0]['datasetId']='bad-lineage'
        selected_data['datasets'][0]['upstreamRefs']=[dict(sourceId='missing',pageIndex=0)]
        write_json(selected,selected_data)
        with self.assertRaisesRegex(ValueError,'Unknown upstream'):ingest_project(self.root,file,'bad-csv','错误上游测试',selected)
        self.assertEqual(original,(self.root/'project.json').read_bytes())
        self.assertEqual(manifest,(self.root/'manifest.json').read_bytes())
        self.assertEqual(list((self.root/'docir/bad-csv').glob('*/report.json'))[0].is_file(),True)

    def pdf(self):
        file=self.folder/'native.pdf';doc=fitz.open();page=doc.new_page(width=500,height=600)
        page.insert_text((35,40),'中文原生文本测试',fontname='china-s',fontsize=14)
        for y in (100,130,160,190):page.draw_line((35,y),(335,y))
        for x in (35,185,335):page.draw_line((x,100),(x,190))
        for x,y,text in [(45,120,'Category'),(195,120,'Count'),(45,150,'A'),(195,150,'222'),(45,180,'B')]:
            page.insert_text((x,y),text)
        page.insert_image(fitz.Rect(35,230,235,360),filename=str(self.root/'assets/village.png'))
        doc.save(file);doc.close();return file

    def test_native_pdf_original_coordinates_and_table_cells(self):
        file=self.pdf();selected=self.folder/'pages.json'
        write_json(selected,dict(sourceSha256=sha256(file),pages=[dict(pageIndex=0,printedPage='i')]))
        result=ingest_project(self.root,file,'native-pdf','合成测试 PDF，非真实报告',selected)
        report=read_json(result['report']);blocks=report['document']['blocks']
        self.assertEqual(report['pages'][0]['physicalPage'],1);self.assertEqual(report['pages'][0]['printedPage'],'i')
        self.assertTrue(any('中文原生文本测试' in b['text'] for b in blocks))
        table=next(b for b in blocks if b['kind']=='table');self.assertEqual(table['rows'][1],['A','222'])
        self.assertIn(table['rows'][2][1],('',None));self.assertTrue(report['tables'][0]['cells'])
        self.assertTrue(any(b.get('assetRef') for b in blocks));load_project(self.root)

    def test_empty_text_pdf_requires_ocr_without_publishing(self):
        file=self.folder/'no-text.pdf';doc=fitz.open();p=doc.new_page();p.draw_rect((50,50,200,200),fill=(0,1,0));doc.save(file);doc.close()
        before=(self.root/'project.json').read_bytes()
        result=ingest_project(self.root,file,'needs-ocr','轮廓字情形测试')
        self.assertEqual(result['status'],'needs_ocr');self.assertFalse(result['published'])
        self.assertEqual(before,(self.root/'project.json').read_bytes())

    def test_ocr_binding_rejects_wrong_hash_and_wrong_original_page(self):
        file=self.pdf();excerpt=self.folder/'excerpt.pdf';excerpt.write_bytes(file.read_bytes())
        raw=self.folder/'ocr.json';write_json(raw,dict(code=200,data=dict(schema_version='1.4.0',pages=[dict(page_number=1,status='Success')],
            elements=[dict(element_id='text1',page_number=1,type='NarrativeText',text='中文原生文本测试',coordinates=[.05,.02,.7,.02,.7,.1,.05,.1])])))
        selected=self.folder/'binding.json';binding=dict(sourceSha256=sha256(file),inputPdfSha256=sha256(excerpt),resultSha256='0'*64,pages=[dict(pageIndex=0,printedPage='07')])
        write_json(selected,binding);before=(self.root/'project.json').read_bytes()
        with self.assertRaisesRegex(ValueError,'hash mismatch'):ingest_project(self.root,file,'bad-ocr','测试',selected,raw,excerpt)
        binding['resultSha256']=sha256(raw)
        with fitz.open(excerpt) as doc:
            doc[0].insert_text((20,450),'Wrong original');doc.save(self.folder/'wrong.pdf')
        binding['inputPdfSha256']=sha256(self.folder/'wrong.pdf');write_json(selected,binding)
        with self.assertRaisesRegex(ValueError,'differs from original'):ingest_project(self.root,file,'wrong-ocr','测试',selected,raw,self.folder/'wrong.pdf')
        self.assertEqual(before,(self.root/'project.json').read_bytes())
        binding['inputPdfSha256']=sha256(excerpt);write_json(selected,binding)
        result=ingest_project(self.root,file,'good-ocr','测试',selected,raw,excerpt)
        self.assertEqual(read_json(result['report'])['document']['blocks'][0]['locator']['printedPage'],'07')

    def test_image_pixels_and_unchanged_source(self):
        file=self.root/'assets/village.png';before=sha256(file)
        result=ingest_project(self.root,file,'evidence-image','图片原件测试')
        spec=load_project(self.root);self.assertEqual(before,sha256(file))
        self.assertEqual(spec.documents[-1].blocks[0].assetRef,'evidence-image-image')
        self.assertEqual(read_json(result['report'])['coordinateSpace'],'original-image-pixels')


if __name__=='__main__':unittest.main()
