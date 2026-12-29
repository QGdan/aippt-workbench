"""Use an editable connector and a decision shape; no Office process, fixture deck or model."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase

from pptx import Presentation
from pptx.enum.shapes import MSO_CONNECTOR,MSO_SHAPE
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Pt

from pptflow.agent.process_geometry import geometry,signals,preview
from pptflow.runtime import sha256,write_json


class ProcessSignals(TestCase):
    def test_preview_measures_actual_tip_not_diamond_box_and_keeps_old_workflows(self):
        page=Presentation();slide=page.slides.add_slide(page.slide_layouts[6])
        slide.shapes.add_shape(MSO_SHAPE.DIAMOND,Pt(100),Pt(100),Pt(100),Pt(100))
        def arrow(x):
            shape=slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT,Pt(x),Pt(240),Pt(x),Pt(200))
            shape.line.width=Pt(1)
            end=OxmlElement('a:tailEnd');end.set('type','triangle')
            shape._element.spPr.get_or_add_ln().append(end)
            return shape.shape_id
        attached=arrow(150);missed=arrow(200)
        with TemporaryDirectory() as tmp:
            path=Path(tmp);deck=path/'deck.pptx';page.save(deck)
            office=dict(sourceSha256=sha256(deck),sourceUnchanged=True,textBounds=[dict(
                slide=1,shapeId=99,coordinateSpace='slide',bound=[190,210,25,10],text='回流')])
            def render(tools,folder,original):
                write_json(folder/'render/office-result.json',office)
                return folder/'preview.png'
            tools=SimpleNamespace(ctx=SimpleNamespace(metadata={'orchestration':{'revision':4}}),art={'pages':{'p':{'kind':'mechanism'}}})
            self.assertIsNone(preview(tools,'p',deck,path,render)[1])
            tools.ctx.metadata['orchestration']['revision']=5
            evidence=preview(tools,'p',deck,path,render)[1]
            self.assertEqual(evidence,signals(geometry(deck,1),office,1))
            self.assertEqual(evidence['arrowPaths'],2)
            self.assertEqual([v['shapeId'] for v in evidence['unmatchedTips']],[missed])
            self.assertEqual([v['arrow'] for v in evidence['textIntersections']],[missed])
            self.assertNotEqual(attached,missed)
            office['sourceSha256']='different'
            with self.assertRaisesRegex(ValueError,'来源不一致'):preview(tools,'p',deck,path,render)

class FlowExport(TestCase):
    def test_shared_marker_and_one_line_are_adjusted_without_changing_text_or_paths(self):
        from pptflow.agent.flow_authoring import prepare
        from pptflow.agent.native_workspace import xml,tag
        svg='''<svg xmlns="http://www.w3.org/2000/svg"><defs><marker id="tip"><path fill="#125598" d="M0 0L4 2L0 4Z"/></marker></defs>
        <g marker-end="url(#tip)" stroke="#125598"><path d="M0 20H60"/><path stroke="#778899" d="M0 60H100"/></g>
        <g transform="translate(48 620)" id="limit" data-pptx-bounds="48 620 860 32"><text x="0" y="26" font-size="24">拟议方案，尚未实施</text></g></svg>'''
        plan={'flow':[dict(newIds=['limit'],box=[48,620,860,32])]}
        out,receipt=prepare(svg,plan);tree=xml(out)
        self.assertEqual(receipt['markerColors'],1)
        self.assertEqual(receipt['baselines'][0]['toY'],23.6)
        self.assertEqual(tree.find('.//'+tag('text')).text,'拟议方案，尚未实施')
        paths=tree.findall(tag('g')+'/'+tag('path'))
        self.assertEqual([p.get('d') for p in paths],['M0 20H60','M0 60H100'])
        self.assertEqual([p.get('marker-end') for p in paths],['url(#tip)','url(#tip-778899)'])
        self.assertEqual(prepare(out,plan),(out,{}))

    def test_failed_write_cannot_complete_from_partial_svg(self):
        from unittest.mock import Mock
        from pptflow.agent.chapter_session import ScopedTools
        from pptflow.agent.page_gallery import confirmed_proof
        from pptflow.agent.codex_tools import PptTools,dependency_hash,stable_hash
        from pptflow.agent.stage_methods import production_bundle
        with TemporaryDirectory() as tmp:
            folder=Path(tmp);sid='detail';spec={'datasets':[],'assetManifest':{'assets':[]}}
            bundle=production_bundle('presentation@83');bundle['skills']=[s for s in bundle['skills'] if s['skillId']=='ppt-svg-author']
            meta=dict(skillBundle=bundle,outlineSnapshot=dict(outline=dict(pages=[dict(slideId=sid,title='正文')])),layoutSelections={sid:{'sourceSlide':None}})
            t=PptTools(SimpleNamespace(root=folder,folder=folder,metadata=meta,request=SimpleNamespace(mode='create',firstDraftOnly=True)))
            sc=ScopedTools(t,dict(role='chapter',pages=[sid],skills=['ppt-svg-author']))
            self.assertTrue(t.gallery)
            entry=dict(slideId=sid,blueprint=dict(pageMode='svg-native'))
            write_json(t.folder/'design.json',dict(pages=[entry]))
            svg=t.folder/'svg_output/001.svg';svg.parent.mkdir();svg.write_text('<svg/>')
            data=dict(svg='<svg/>',blueprintRevision=stable_hash(entry))
            write_json(t.folder/'pages'/sid/'authored.json',dict(data,dependencyHash=dependency_hash(data,spec,folder,t.folder)))
            self.assertEqual(t.saved_page_states(spec)[0]['status'],'preview_missing')
            with self.assertRaisesRegex(ValueError,'实际页图'):confirmed_proof(t,dict(content=[]))
