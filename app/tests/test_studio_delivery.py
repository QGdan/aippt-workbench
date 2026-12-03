"""Host delivery receipts and routing: no model-quality claims."""
import tempfile,unittest
from pathlib import Path
from zipfile import ZipFile
from pptflow.agent.studio_delivery import delivery_receipt
from pptflow.agent.upstream_studio import repair_targets
from pptflow.runtime import sha256,write_json


class StudioDelivery(unittest.TestCase):
    def fixture(self,root):
        for folder in ('old/svg_output','new/svg_output','builds/before','builds/after/render/one'):
            (root/folder).mkdir(parents=True)
        svg='<svg xmlns="http://www.w3.org/2000/svg"><g id="title"><text>标题</text></g><g id="body"><text>135万元，未实施</text></g></svg>'
        for n in (1,2):
            (root/'old/svg_output'/f'{n:03d}.svg').write_text(svg,encoding='utf-8')
            (root/'new/svg_output'/f'{n:03d}.svg').write_text(svg.replace('标题','新标题') if n==1 else svg,encoding='utf-8')
        for phase in ('before','after'):
            with ZipFile(root/f'builds/{phase}/deck.pptx','w') as package:
                package.writestr('ppt/notesSlides/notesSlide1.xml','完整讲稿')
                package.writestr('ppt/slides/slide1.xml',phase)
        folder=root/'builds/after/render/one'
        names=['deck.pdf','slide-001.png','slide-002.png']
        for name in names:(folder/name).write_bytes(b'fixture: '+name.encode())
        write_json(folder/'office-result.json',dict(status='completed',sourceUnchanged=True,slideCount=2,
            sourceSha256=sha256(root/'builds/after/deck.pptx'),artifacts=[dict(file=n,sha256=sha256(folder/n)) for n in names]))
        return dict(buildId='after',renderer='Microsoft PowerPoint',officeReport='render/one/office-result.json'),[dict(slideId='one'),dict(slideId='two')]

    def receipt(self,root,exported,pages):
        return delivery_receipt(root,root/'new',pages,exported,source={'project':'old'},before={'buildId':'before'},scope={'one'})

    def test_receipt_identifies_title_change_notes_and_same_build_artifacts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);exported,pages=self.fixture(root);result=self.receipt(root,exported,pages)
            self.assertEqual(result['export']['status'],'verified')
            self.assertTrue(result['export']['sameBuildPptxPdfAndImages'])
            comparison=result['comparison']
            self.assertEqual(comparison['pages'][0]['changedModules'],['title'])
            self.assertTrue(comparison['outsideScopeSvgUnchanged'])
            self.assertTrue(comparison['speakerNotes']['allUnchanged'])

    def test_changed_artifacts_notes_and_outside_scope_remain_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);exported,pages=self.fixture(root)
            (root/'builds/after/render/one/deck.pdf').write_bytes(b'changed')
            (root/'new/svg_output/002.svg').write_text('<svg><text>changed</text></svg>',encoding='utf-8')
            with ZipFile(root/'builds/after/deck.pptx','a') as package:package.writestr('ppt/notesSlides/notesSlide2.xml','新增讲稿')
            result=self.receipt(root,exported,pages)
            self.assertFalse(result['export']['sameBuildPptxPdfAndImages'])
            self.assertFalse(result['comparison']['outsideScopeSvgUnchanged'])
            self.assertFalse(result['comparison']['speakerNotes']['allUnchanged'])

    def test_delivery_warning_does_not_redraw_but_page_defects_still_do(self):
        page=dict(slideId='one',redesign=False,instruction='',issues=[dict(category='delivery',severity='warning',problem='缺导出证明',fix='核对导出记录')])
        self.assertEqual(repair_targets({'pages':[page]},1,delivery_evidence=True),[])
        self.assertEqual(len(repair_targets({'pages':[page]},1)),1)
        page['issues'].append(dict(category='page',severity='warning',problem='正文重叠',fix='拉开文字间距'))
        targets=repair_targets({'pages':[page]},1,delivery_evidence=True)
        self.assertEqual(targets[0]['instruction'],'拉开文字间距')
        self.assertEqual(repair_targets({'pages':[page]},3,delivery_evidence=True),[])


if __name__=='__main__':unittest.main()
