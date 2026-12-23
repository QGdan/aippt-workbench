"""预览色系、占比、低分辨率提示和缓存复用的本地检查。"""
from pathlib import Path
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from PIL import Image
from pptflow.preview_profile import describe, profiles
from pptflow.template_index import TemplateIndex


class PreviewProfileTests(unittest.TestCase):
    def test_light_sheet_keeps_blue_and_ignores_tiny_red_accent(self):
        image = Image.new('RGB',(100,100),'white')
        image.paste('#003399',(0,0,20,100))
        image.paste('#ff0000',(99,0,100,100))
        result = describe(image)
        self.assertEqual(result['tone'],'偏亮')
        self.assertEqual([(c['name'],c['percent']) for c in result['palette']], [('白色',79.0),('蓝色',20.0)])
        self.assertEqual(result['palette'][1]['hex'],'#003399')
        self.assertIn('短边不足 640 像素',result['flags'])

    def test_shared_jpeg_is_reused_without_model_labels(self):
        with TemporaryDirectory() as tmp:
            index=TemplateIndex(Path(tmp))
            image=Path(tmp)/'original.png'
            Image.new('RGB',(880,1600),'#151515').save(image)
            index.import_records([dict(title=key,pptRef=key,previewFile=str(image)) for key in ('one','two')])
            names={entry['previewFile'] for entry in index.search()['items']}
            first=profiles(index,names)
            self.assertEqual(len(first),1)
            profile=next(iter(first.values()))
            self.assertEqual((profile['tone'],profile['width'],profile['height']),('偏暗',880,1600))
            self.assertNotIn('短边不足 640 像素',profile['flags'])
            with patch('pptflow.preview_profile.describe',side_effect=AssertionError('recomputed')):
                self.assertEqual(first,profiles(index,names))
            self.assertEqual(index.search()['stats']['tagged'],0)

    def test_noise_is_excluded_from_samples_but_retained_on_image(self):
        image=Image.new('RGB',(100,100),'white')
        image.paste('#003399',(0,0,20,20))
        before=image.tobytes()
        with patch('pptflow.preview_profile.qr_regions',return_value=[[[0,0],[.19,0],[.19,.19],[0,.19]]]):
            result=describe(image)
        self.assertEqual(result['excluded'],4)
        self.assertEqual([c['name'] for c in result['palette']],['白色'])
        self.assertEqual(before,image.tobytes())
