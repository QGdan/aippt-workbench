"""SVG checks generate temporary synthetic inputs; no historical project dependency."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from lxml import etree as E
from svg_fixture import svg_project
from pptflow.runtime import APP, read_json
from pptflow.adapters.svg import verify_vendor, convert_svg, render_svg
from pptflow.adapters.svg.vendor_worker import transformed_path, convex_polygon

ROOT=APP.parent
VENDOR=ROOT/'app/vendor/svg2pptx'

class SvgAdapter(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory=tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.root,_=svg_project(cls.directory.name)

    def test_pin_and_full_matrix_geometry(self):
        pin=verify_vendor(VENDOR)
        self.assertEqual(pin['commit'],'876c188e34fefc3c4e24919494c752edf25d1ae9')
        # The two vendored converters share a module name; production also uses a fresh worker.
        import subprocess
        code="""import sys
sys.path.insert(0,sys.argv[1])
from pptflow.adapters.svg.vendor_worker import transformed_path,convex_polygon
assert transformed_path('M0 0 H10 V20 Z',[0,1,-1,0,100,200])=='M100 200 L100 210 L80 210 Z'
curve=transformed_path('M0 0 Q10 20 20 0 A10 10 0 0 1 40 0',[1,0,.5,1,4,5])
assert 'C' in curve and 'A' not in curve and 'Q' not in curve
assert convex_polygon('M0 0 L10 0 L10 20 L0 20 Z')
assert not convex_polygon('M0 0 L10 0 L10 20 Z M2 2 L3 2 L3 3 Z')
"""
        subprocess.run([sys.executable,'-B','-X','utf8','-c',code,str(VENDOR/'scripts')],check=True)
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError,'pinned snapshot'):verify_vendor(Path(temp))

    def test_registered_asset_and_path_boundaries(self):
        from pptflow.runtime import runtime
        cfg=runtime()
        for asset in ('absent','../escape','photo'):
            with self.assertRaisesRegex(ValueError,'registered SVG asset'):convert_svg(self.root,asset,cfg)

    def test_mixed_text_and_rotated_geometry_evidence(self):
        pointer=read_json(self.root/'assets/svg-controlled/conversion.json')
        folder=(self.root/pointer['path']).parent
        measured=read_json(folder/'measured.json');mapping=read_json(folder/'object-map.json')['objects']
        joined=''.join(r.get('text','') for r in mapping if 'mixed' in r['ancestorIds'])
        self.assertEqual(joined,'直接文字：混合嵌套片段，尾部文字完整。')
        self.assertEqual(len({r['shapeId'] for r in mapping}),len(mapping))
        shape=next(i for i in measured['items'] if i['sourceId']=='rotated-stage')
        a,b,c,d,x,y=shape['matrix']
        self.assertAlmostEqual(b/a,3**.5/3,places=5)
        tree=E.parse(str(folder/'normalized.svg'))
        native=tree.xpath('//*[@id=$id]',id=shape['normalizedId'])[0]
        self.assertIsNone(native.get('transform'))
        self.assertEqual(native.get('fill'),'#087e8b')
        self.assertTrue(native.get('d').startswith('M'))

    def test_failed_conversion_preserves_pointer_and_hash_rejects_tamper(self):
        from pptflow.runtime import runtime
        cfg=runtime()
        pointer=self.root/'assets/svg-controlled/conversion.json'
        before=pointer.read_bytes()
        with tempfile.TemporaryDirectory() as temp:
            from pptflow.runtime import write_json
            p=Path(temp);(p/'source.svg').write_text('<svg/>',encoding='utf-8')
            import shutil
            shutil.copy2(self.root/'project.json',p/'project.json')
            spec=read_json(p/'project.json')
            # Keep the real contract while isolating resource loading from this failure-path check.
            from pptflow.contracts import Project
            obj=Project.model_validate(spec)
            asset=next(a for a in obj.assetManifest.assets if a.assetId=='svg-controlled');asset.path='source.svg'
            write_json(p/'assets/svg-controlled/conversion.json',{'old':'usable'})
            with patch('pptflow.adapters.svg.load_project',return_value=obj),patch('pptflow.adapters.svg.run',side_effect=OSError('browser unavailable')):
                result=convert_svg(p,'svg-controlled',cfg)
            self.assertEqual(result['status'],'failed')
            self.assertEqual(read_json(p/'assets/svg-controlled/conversion.json'),{'old':'usable'})
            write_json(p/'assets/svg-controlled/conversion.json',{'path':'source.svg','sha256':'0'*64})
            with patch('pptflow.adapters.svg.load_project',return_value=obj):
                with self.assertRaisesRegex(ValueError,'report hash mismatch'):render_svg(p,'svg-controlled',cfg)
        self.assertEqual(pointer.read_bytes(),before)

if __name__=='__main__': unittest.main()
