"""Reading intent must refer to the actual source or newly produced page, not decorative boilerplate."""
import base64,io,sys,unittest
from pathlib import Path
from types import SimpleNamespace as S
from hashlib import sha256
from pptx import Presentation
from pptx.util import Pt
from pptx.enum.shapes import MSO_SHAPE
from lxml import etree as E
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from pptflow.agent.layout_plan import validate_plan,validate_art,verified_zones,apply_moves
from pptflow.agent.native_template import NS
from pptflow.agent.stage_methods import production_bundle
from pptflow.agent.codex_driver import frozen_methods
from pptflow.agent.routes import DEFAULT_WORKFLOW
from pptflow.agent.skills import load_bundle
from pptflow.agent.upstream_studio import StudioDirection
class LayoutPlanTests(unittest.TestCase):
    def test_old_method_stays_pinned_new_methods_really_enter_driver_input(self):
        old={'skillBundle':production_bundle('presentation@25'),'executionRoute':{'id':'template-fill'}}
        new={'skillBundle':production_bundle(DEFAULT_WORKFLOW),'executionRoute':{'id':'template-fill'}}
        oldbody,oldr=frozen_methods(old);body,rs=frozen_methods(new)
        self.assertEqual(DEFAULT_WORKFLOW,'presentation@67')
        aligned,aligned_records=frozen_methods(dict(old,skillBundle=production_bundle('presentation@30')))
        regional,regional_records=frozen_methods(dict(old,skillBundle=production_bundle('presentation@29')))
        measured,measured_records=frozen_methods(dict(old,skillBundle=production_bundle('presentation@28')))
        last,last_records=frozen_methods(dict(old,skillBundle=production_bundle('presentation@27')))
        prior,prior_records=frozen_methods(dict(old,skillBundle=production_bundle('presentation@26')))
        editorial,editorial_records=frozen_methods(dict(old,skillBundle=production_bundle('presentation@33')))
        hybrid,hybrid_records=frozen_methods(dict(old,skillBundle=production_bundle('presentation@32')))
        for rev,records,txt in ((12,oldr,oldbody),(13,prior_records,prior),(14,last_records,last),(15,measured_records,measured),(16,regional_records,regional),(17,aligned_records,aligned),(18,hybrid_records,hybrid),(19,editorial_records,editorial),(51,rs,body)):
            for name in ('ppt-art-director','ppt-upstream-author'):
                revision=(19 if rev==51 else 18) if name=='ppt-upstream-author' and rev>=19 else rev
                ref=f'{name}@{revision}';digest=next(r['sha256'] for r in records if r['ref']==ref)
                self.assertIn(ref+' (sha256 '+digest+')',txt)
        self.assertNotIn('layoutPlan',oldbody);self.assertIn('layoutPlan',body)
    def test_separate_explicit_duties_before_svg(self):
        from pptflow.agent.design_decision import role_bindings
        from pptflow.agent.page_gallery import content_groups
        page=dict(slideId='S',bullets=['费用由主任审批','项目组负责现场培训'])
        reader=dict(primary='allocation',secondary='decision')
        flow=[dict(contentIds=['b1','b2'],newIds=['duties'])]
        bp=dict(layoutPlan=dict(flow=flow))
        with self.assertRaisesRegex(ValueError,'b1.*b2'):
            role_bindings(page,bp,reader)
        self.assertEqual(role_bindings(page,bp,dict(primary='history')), {})
        before=content_groups(bp)
        flow[0].update(box=[0,0,40,80],newIds=['moved'])
        self.assertEqual(content_groups(bp),before)
        flow[:]=[dict(contentIds=[key],newIds=[key]) for key in ('b1','b2')]
        self.assertNotEqual(content_groups(bp),before)
        self.assertEqual(role_bindings(page,bp,reader),{'b1':'approval','b2':'execution'})

    def test_total_weight_in_preview_and_native_table(self):
        import json
        from pptflow.agent.native_workspace import NativeObject, data_object
        item=NativeObject(id='fees',kind='table',box=dict(x=10,y=10,w=500,h=220),dataRef='data',tableTotal=True)
        data=dict(categories=['甲','乙'],series=[dict(name='数量',values=[5,7])])
        for plain in (True,False):
            root=data_object(item,data,plain_total=plain)
            label,value=json.loads(root[0].text)['rows'][-1]
            self.assertTrue(label['bold'])
            self.assertEqual(value['text'],'12')
            self.assertEqual(value['bold'],not plain)
            self.assertEqual(root[-1].get('font-weight'),'normal' if plain else 'bold')

    def test_cannot_displace_an_occupied_region(self):
        from pptflow.agent.foreground import RegionalPlan,redistribute,text_pairs
        selection=dict(foregroundText=[],reflowZones=[])
        roles=[]
        for group in (20,30):
            ids=[group+1,group+2]
            texts=[dict(shapeId=i,role=r,action='rewrite-or-clear') for i,r in zip(ids,['support-heading','support-copy'])]
            selection['foregroundText'].extend(texts)
            selection['reflowZones'].append(dict(groupId=group,texts=texts))
            roles.append(dict(role='主体',priority='support',sourceIds=ids,wording=[dict(shapeId=i,text=str(i)) for i in ids]))
        selection['regionPairs']=text_pairs(selection)
        roles[0]['destinationGroup']=30
        plan=RegionalPlan(flow=roles,compositionReason='阅读顺序')
        with self.assertRaisesRegex(ValueError,'已占用'):redistribute(plan,selection)

    def test_image_only_review_uses_short_path_and_reuses_result(self):
        import tempfile
        from unittest.mock import patch
        from pptflow.agent.vision import BlindRequest,independent_review
        from pptflow.runtime import write_json
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            run='a'*32
            folder=root/'ai-runs'/run/'codex'
            target=root/'builds'/'20261224T122133-abcd1234'
            render=target/'render'/'one'
            digest=sha256(b'png').hexdigest()
            report='render/one/office-result.json'
            write_json(folder/'published.json',dict(buildId=target.name,officeReport=report))
            write_json(target/'project.json',dict(deck=dict(slides=[dict(slideId='P06')])))
            write_json(render/'office-result.json',dict(artifacts=[dict(file='slide-001.png',sha256=digest)]))
            (render/'slide-001.png').write_bytes(b'png')
            bench=S(root=root,store=S(request=lambda *_:({'skillBundle':{'workflow':{'revision':29}}},None)))
            req=BlindRequest(runId=run,buildId=target.name,slideId='P06',imageSha256=digest)
            reply=dict(firstImpression='标题',readerAnswer='金额',hierarchy='表格在右',issues=[],verdict='clear')
            with patch('pptflow.agent.codex_tools.publication_current',return_value={'current':True}),patch('pptflow.compiler.find_build',return_value=target),patch('pptflow.agent.vision.generate',return_value=reply) as call:
                session=S(credentials=lambda:({'model':'offline'},'unused'))
                result=independent_review(bench,session,req)
                self.assertEqual(result['status'],'completed')
                self.assertEqual(independent_review(bench,session,req),result)
                call.assert_called_once()
                self.assertEqual(call.call_args.args[2],{})
                self.assertEqual(len(call.call_args.kwargs['images']),1)
                self.assertLess(len(str(call.call_args.args[4].relative_to(folder))),55)

    def test_measured_row_and_shortage(self):
        from pptflow.agent.foreground import allocate
        zone=dict(groupId=3,box=[20,50,300,65])
        items=[({},lambda w:40 if w>=100 else 80)]*2
        axis,boxes=allocate(zone,'auto',items)
        self.assertEqual(axis,'row')
        self.assertLess(boxes[0][0]+boxes[0][2],boxes[1][0])
        with self.assertRaisesRegex(ValueError,'放不下'):allocate(zone,'column',items)

    def test_visual_reading_needs_its_image_and_actionable_finding(self):
        from pptflow.agent.codex_reviews import assess_readings
        row=dict(visualReadings=[dict(slideId='P06',verdict='needs_revision')],reviewedSlides=['P06'],
                 pageImagesRead={},status='passed',findings=[])
        with self.assertRaisesRegex(ValueError,'发布页图'):assess_readings(row)
        row['pageImagesRead']['P06']=dict(officeText=dict(overflow=[]))
        with self.assertRaisesRegex(ValueError,'blocking'):assess_readings(row)
        row['findings']=[dict(slideId='P06',severity='blocking',category='visual')]
        row['status']='needs_repair'
        assess_readings(row)
        self.assertEqual(row['visualStatus'],'needs_revision')

    def test_foreground_actions_apply_to_visible_roles_not_just_slide_hash(self):
        sel={'sourceSlide':3,'foregroundText':[dict(shapeId=2,action='rewrite'),dict(shapeId=5,action='rewrite-or-clear'),dict(shapeId=9,action='clear')],'nativeContentBinding':{'shapeId':13}}
        flow={'flow':[{'role':'Decision','sourceIds':[2]},{'role':'Editable data','sourceIds':[13]}]}
        ok=S(texts=[S(shapeId=2,text='Decision'),S(shapeId=5,text=''),S(shapeId=9,text='')],nativeObjects=[S(id='data')],svg='<svg/>')
        validate_art(flow,sel,ok)
        ok.replaceShapeIds=[99]
        with self.assertRaisesRegex(ValueError,'删除'):validate_art(flow,sel,ok)
        ok.replaceShapeIds=[]
        ok.texts[1].text='Unplanned sample'
        with self.assertRaisesRegex(ValueError,'取舍'):validate_art(flow,sel,ok)
        for x in [dict(flow=[dict(role='No data',sourceIds=[2])]),dict(flow=[dict(role='fake',sourceIds=[2,13,9])]),{}]:
            with self.assertRaises(ValueError):validate_plan(x,sel)
    def test_added_and_free_groups_have_real_names_content_and_positions(self):
        zone=dict(role='Process',newIds=['story'],box=[40,70,350,130]);plan={'flow':[zone]};sel={'sourceSlide':None}
        svg='<svg xmlns="http://www.w3.org/2000/svg"><g id="story" transform="translate(40 70)"><text x="3" y="30">Action</text></g></svg>'
        v=S(svg=svg,nativeObjects=[]);validate_art(plan,sel,v)
        for bad in (svg.replace('40 70','140 170'),svg.replace('</svg>','<text x="1" y="1">extra headline</text></svg>'),svg.replace('id="story"','id="other"')):
            with self.assertRaises(ValueError):validate_art(plan,sel,S(svg=bad,nativeObjects=[]))
        obj=S(id='table',box=S(x=48,y=80,w=100,h=80));z={'flow':[dict(role='Values',newIds=['table'],box=[40,70,350,130])]}
        v=S(svg='<svg/>',nativeObjects=[obj]);validate_art(z,sel,v);obj.box.x=610
        with self.assertRaisesRegex(ValueError,'位置'):validate_art(z,sel,v)
        with self.assertRaisesRegex(ValueError,'授权'):validate_plan(plan,{'sourceSlide':1,'localOverlayBox':[0,0,20,20]})
    def test_group_reflow_uses_source_permissions_and_embedded_coordinate_space(self):
        d=Presentation();d.slide_width=Pt(960);d.slide_height=Pt(540);sl=d.slides.add_slide(d.slide_layouts[6]);g=sl.shapes.add_group_shape()
        headline=g.shapes.add_textbox(Pt(120),Pt(240),Pt(230),Pt(32));headline.text='Headline'
        body=g.shapes.add_textbox(Pt(120),Pt(300),Pt(230),Pt(72));body.text='Body'
        def fixture():
            out=io.BytesIO();d.save(out);raw=out.getvalue()
            pf={'sourceSlide':1,'foregroundText':[{'shapeId':obj.shape_id,'groupPath':[g.shape_id],'role':kind,'action':'rewrite-or-clear'} for obj,kind in [(headline,'heading'),(body,'support')]],'reflowTextGroups':[g.shape_id]}
            pk={'adaptation':{'sourceSha256':sha256(raw).hexdigest(),'canvas':[1280,720]},'nativePptxData':base64.b64encode(raw).decode()}
            return pk,pf
        pk,pf=fixture();zones=verified_zones(pk,pf);sx,sy,sw,sh=zones[0]['box'];flow=[dict(role='Decision',sourceIds=[headline.shape_id]),dict(role='Evidence',sourceIds=[body.shape_id])]
        sel={'sourceSlide':1,'foregroundText':pf['foregroundText'],'reflowZones':zones}
        plan=dict(flow=flow,moves=[dict(shapeId=body.shape_id,box=[sx,sy+55,sw-5,50])])
        original=E.tostring(g._element.grpSpPr.xfrm);apply_moves(sl._element,plan,sel,pk,pf);self.assertEqual(original,E.tostring(g._element.grpSpPr.xfrm))
        self.assertAlmostEqual(body.top.pt,240+55*.75,places=2)
        for bb in ([sx+sw,sy+50,sw,50],[sx,sy,sw,30]):
            with self.assertRaises(ValueError):validate_plan(dict(flow=flow,moves=[dict(shapeId=body.shape_id,box=bb)]),sel)
        timing=E.SubElement(sl._element,'{'+NS['p']+'}timing');E.SubElement(timing,'{'+NS['p']+'}spTgt',spid=str(body.shape_id))
        pk,pf=fixture()
        with self.assertRaisesRegex(ValueError,'动画'):verified_zones(pk,pf)
