"""Manual canvas operations stay editable in the actual exported PPTX."""
import json,zipfile
from test_agent_goal import GoalFixture
from pptflow.runtime import read_json,sha256
from pptflow import native


class CanvasEditing(GoalFixture):
    def test_manual_style_geometry_and_object_order_compile(self):
        bench=self.bench();spec=read_json(self.root/'project.json')
        operations=[dict(slideId='cover',elementId='headline',op='setStyle',value=dict(fontFamily='Arial',fontSize=28,color='C02030',bold=True,italic=True)),
            dict(slideId='cover',elementId='headline',op='setBox',value=dict(x=80,y=90,w=500,h=120)),
            dict(slideId='cover',elementId='new_shape',op='addElement',value=dict(type='shape',shape='rect',fill='accent',style='body',boxPt=dict(x=100,y=300,w=160,h=70))),
            dict(slideId='cover',elementId='new_shape',op='setOrder',value=dict(index=0))]
        bench.submit('patch',sha256(self.root/'project.json'),json.dumps(dict(baseRevision=spec['deck']['revision'],manual=True,operations=operations)).encode(),'','','')
        result=self.wait(bench);self.assertEqual(result['status'],'completed',result)
        after=read_json(self.root/'project.json');self.assertEqual(after['deck']['slides'][0]['elements'][0]['id'],'new_shape')
        title=next(e for e in after['deck']['slides'][0]['elements'] if e['id']=='headline')
        self.assertEqual(after['theme']['textStyles'][title['style']]['fontFamily'],'Arial')
        self.assertEqual(title['boxPt']['x'],80)
        file=self.root/'builds'/result['result']['buildId']/'deck.pptx'
        with zipfile.ZipFile(file) as z:
            xml=z.read('ppt/slides/slide1.xml').decode();self.assertIn('Arial',xml);self.assertIn('C02030',xml)

    def test_python_pptx_toolbox_is_independent_of_agent_runtime(self):
        deck=native.create();page=native.add_slide(deck)
        native.add_text(page,'Native skill tools',[40,40,500,60],font='Arial')
        native.add_shape(page,[40,140,200,100]);native.add_table(page,[['A','B'],['one','two']],[300,140,250,100])
        path=native.save(deck,self.base/'native-tools.pptx');value=native.inspect(path)
        self.assertEqual(len(value['slides'][0]['objects']),3)
        self.assertEqual(value['slides'][0]['objects'][0]['text'],'Native skill tools')
