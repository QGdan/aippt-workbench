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

    def test_factual_edit_requires_returned_passages(self):
        page=dict(slideId='one',redesign=False,instruction='先核对原文',issues=[dict(category='fact',severity='warning',problem='预算需核对',fix='将预算改为36万元')])
        self.assertEqual(repair_targets({'pages':[page]},1,delivery_evidence=True),[])
        targets=repair_targets({'pages':[page]},1,delivery_evidence=True,verified_facts={'one'})
        self.assertEqual(targets[0]['instruction'],'将预算改为36万元')

    def test_shared_passages_are_deduplicated_and_stay_in_page_source_scope(self):
        from pptflow.agent.studio_context import shared_source_lookups
        passage=dict(status='found',query=dict(sourceId='brief',query='预算'),passages=[dict(text='预算36万元')])
        evidence=dict(pages={'one':[dict(sourceId='brief')],'two':[dict(sourceId='brief')],'three':[dict(sourceId='other')]})
        reads={'one':[passage],'two':[passage]}
        shared=shared_source_lookups(evidence,reads,{'two','three'})
        self.assertEqual(shared['two'],[passage]);self.assertEqual(shared['three'],[])
        self.assertEqual(reads,{'one':[passage],'two':[passage]})

    def test_content_receipt_reads_native_text_and_expected_notes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);exported,pages=self.fixture(root)
            slide='<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:sp><p:txBody><a:p><a:r><a:t>标题</a:t></a:r></a:p></p:txBody></p:sp></p:sld>'
            note='<p:notes xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><p:sp><p:nvSpPr><p:nvPr><p:ph type="body"/></p:nvPr></p:nvSpPr><p:txBody><a:p><a:r><a:t>完整讲稿</a:t></a:r></a:p></p:txBody></p:sp></p:notes>'
            with ZipFile(root/'builds/after/deck.pptx','w') as package:
                for n,page in enumerate(pages,1):
                    page['notes']='完整讲稿';package.writestr(f'ppt/slides/slide{n}.xml',slide);package.writestr(f'ppt/notesSlides/notesSlide{n}.xml',note)
                    rels=f'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide" Target="../notesSlides/notesSlide{n}.xml"/></Relationships>'
                    package.writestr(f'ppt/slides/_rels/slide{n}.xml.rels',rels)
            content=self.receipt(root,exported,pages)['content']
            self.assertEqual(content['status'],'inspected');self.assertTrue(content['allOutlineNotesPresent'])
            self.assertEqual([p['nativeTextObjects'] for p in content['pages']],[1,1])


if __name__=='__main__':unittest.main()
