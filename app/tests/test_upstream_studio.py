"""Native export integration and source preservation; no model-quality claims."""
from pathlib import Path
import tempfile,unittest
from pptx import Presentation
from pptflow.agent.upstream_studio import validate_svg,export_native,source_snapshot,studio
from pptflow.runtime import runtime,write_json,read_json,sha256
from pptflow.workbench import start_project
from pptflow.office_bridge import import_pptx

SVG='''<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720" font-family="Microsoft YaHei" lang="zh-CN" data-pptx-page-role="content"><rect id="background" width="1280" height="720" fill="#F5F2EA" data-pptx-role="background"/><g id="heading" data-pptx-bounds="0 0 1280 180"><text id="headline" x="72" y="130" font-size="48" fill="#1B3034">原生制作</text></g><g id="figure" data-pptx-bounds="0 180 1280 540"><path d="M0 540 Q640 140 1280 450 L1280 720 L0 720 Z" fill="#075F60"/><text x="72" y="220" font-size="26" fill="#1B3034">50例，仅用于演示</text></g></svg>'''


class NativeStudio(unittest.TestCase):
    def test_current_completed_result_does_not_regenerate(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);start_project(root)
            saved=dict(status='generated',buildId='existing',projectToken=sha256(root/'project.json'),reviewSlides=['cover'])
            write_json(root/'ai-runs/run/upstream-studio/quality/result.json',saved)
            ctx=SimpleNamespace(root=root,job={'id':'run'},request=SimpleNamespace(reviewSlides=['cover']))
            self.assertEqual(studio(ctx),saved)

    def test_svg_rejects_active_content_and_external_images(self):
        validate_svg(SVG)
        for value in [SVG.replace('</svg>','<script>bad()</script></svg>'),SVG.replace('</svg>','<image href="https://example.com/a.png"/></svg>')]:
            with self.assertRaises(ValueError):validate_svg(value)

    def test_nested_edit_export_uses_short_ooxml_workspace(self):
        with tempfile.TemporaryDirectory() as temporary:
            author=Path(temporary)/('a'*65)/('b'*55);(author/'svg_output').mkdir(parents=True)
            (author/'svg_output/001.svg').write_text(SVG,encoding='utf-8')
            (author/'notes').mkdir();(author/'notes/001.md').write_text('保留讲稿',encoding='utf-8')
            file=export_native(author,runtime())
            self.assertEqual(len(Presentation(file).slides),1)
            self.assertIn(str(Path(__file__).resolve().parents[2]/'tmp'),(author/'svg_to_pptx.py.log').read_text(encoding='utf-8'))

    def test_official_export_remains_editable_and_retains_page_identity(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary);author=root/'author';(author/'svg_output').mkdir(parents=True);(author/'svg_output/001.svg').write_text(SVG,encoding='utf-8');(author/'notes').mkdir();(author/'notes/001.md').write_text('保留来源与限制',encoding='utf-8')
            file=export_native(author,runtime());deck=Presentation(file)
            def flatten(shapes):
                return [child for shape in shapes for child in (flatten(shape.shapes) if shape.shape_type==6 else [shape])]
            shapes=flatten(deck.slides[0].shapes)
            self.assertTrue(any(s.has_text_frame and '50例' in s.text for s in shapes))
            self.assertTrue(any(s._element.find('.//{http://schemas.openxmlformats.org/drawingml/2006/main}custGeom') is not None for s in shapes))
            project=root/'project';start_project(project)
            identity=[dict(slideId='stable_slide',title='原生制作',notes='保留来源与限制')];import_pptx(project,file,'native.pptx',page_identity=identity)
            page=read_json(project/'project.json')['deck']['slides'][0]
            self.assertEqual((page['slideId'],page['headline'],page['notes']),('stable_slide','原生制作','保留来源与限制'))
            class Context:pass
            ctx=Context();ctx.root=project;ctx.job={'id':'run'}
            write_json(project/'upstream-authoring/current.json',dict(projectToken=sha256(project/'project.json'),project='author'))
            self.assertIsNotNone(source_snapshot(ctx))
            value=read_json(project/'project.json');value['deck']['slides'][0]['notes']='用户新修改';write_json(project/'project.json',value)
            self.assertIsNone(source_snapshot(ctx))
