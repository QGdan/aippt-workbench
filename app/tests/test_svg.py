"""WF05 checks use the retained browser and native-object evidence for the actual regressions."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from lxml import etree as E
from pptflow.runtime import APP, read_json
from pptflow.adapters.svg import verify_vendor, convert_svg, render_svg
from pptflow.adapters.svg.vendor_worker import transformed_path, convex_polygon

ROOT=APP.parent
VENDOR=ROOT/'PPT技术路线验证/fusion/vendor/svg2pptx'

class SvgAdapter(unittest.TestCase):
    def test_pin_and_full_matrix_geometry(self):
        pin=verify_vendor(VENDOR)
        self.assertEqual(pin['commit'],'876c188e34fefc3c4e24919494c752edf25d1ae9')
        sys.path.insert(0,str(VENDOR/'scripts'))
        self.assertEqual(transformed_path('M0 0 H10 V20 Z',[0,1,-1,0,100,200]),'M100 200 L100 210 L80 210 Z')
        curve=transformed_path('M0 0 Q10 20 20 0 A10 10 0 0 1 40 0',[1,0,.5,1,4,5])
        self.assertIn('C',curve);self.assertNotIn('A',curve);self.assertNotIn('Q',curve)
        self.assertTrue(convex_polygon('M0 0 L10 0 L10 20 L0 20 Z'))
        self.assertFalse(convex_polygon('M0 0 L10 0 L10 20 Z M2 2 L3 2 L3 3 Z'))
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError,'pinned snapshot'):verify_vendor(Path(temp))

    def test_registered_asset_and_path_boundaries(self):
        from pptflow.runtime import runtime
        cfg=runtime()
        for asset in ('absent','../escape','photo'):
            with self.assertRaisesRegex(ValueError,'registered SVG asset'):convert_svg(ROOT/'work',asset,cfg)

    def test_mixed_text_and_rotated_geometry_evidence(self):
        pointer=read_json(ROOT/'work/assets/svg-controlled/conversion.json')
        folder=(ROOT/'work'/pointer['path']).parent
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
        pointer=ROOT/'work/assets/svg-controlled/conversion.json'
        before=pointer.read_bytes()
        with tempfile.TemporaryDirectory() as temp:
            from pptflow.runtime import write_json
            p=Path(temp);(p/'source.svg').write_text('<svg/>',encoding='utf-8')
            import shutil
            shutil.copy2(ROOT/'work/project.json',p/'project.json')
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

    def test_periodic_mixed_tail_and_explicit_picture_boundary(self):
        pointer=read_json(ROOT/'work/assets/svg-periodic/conversion.json')
        folder=(ROOT/'work'/pointer['path']).parent
        mapping=read_json(folder/'object-map.json')['objects']
        expected={
            'text4255':'radioactive elements havemasses in parenthesis',
            'text4353':'• 1 kJ/mol ≈ 0.0103636 eV • all elements are implied to have an oxidationstate of zero.'}
        for source,text in expected.items():
            actual=''.join(r.get('text','') for r in mapping if source in r['ancestorIds'])
            self.assertEqual(actual,text)
        picture=[r for r in mapping if r.get('fallback')]
        self.assertEqual([(r['sourceId'],r['fallback']) for r in picture],[('text4319','affine-text-transform')])

if __name__=='__main__': unittest.main()
