"""Office-import object IDs differ from actual nested PowerPoint shape names."""
import unittest
from pptflow.compiler import edit_plan


class EditTargets(unittest.TestCase):
    def test_imported_text_and_image_use_saved_shape_paths(self):
        spec=dict(deck=dict(slides=[dict(headline='标题',elements=[
            dict(id='headline',type='text',text='标题'),dict(id='object_10_11',type='image')])]),datasets=[])
        mapping=dict(slides=[dict(elements={
            'headline':dict(type='text',name='TextBox 7',path=[8,7]),
            'object_10_11':dict(type='image',name='Picture 11',path=[10,11])})])
        plan=edit_plan(spec,mapping)
        self.assertEqual([p['elementId'] for p in plan],['headline','object_10_11'])
        self.assertEqual([(p['name'],p.get('path')) for p in plan],[('TextBox 7',[8,7]),('Picture 11',[10,11])])


if __name__=='__main__':unittest.main()
