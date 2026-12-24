"""Compound narratives count semantic roles, not outline bullets or fixture/page IDs."""
import base64,hashlib,io,json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace as S
from copy import deepcopy
from pptx import Presentation
from pptx.util import Pt
from pptx.enum.shapes import MSO_SHAPE
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from pptflow.narrative_layout import demand,source_plan,check_flow,check_art
from pptflow.agent.svg_layout_bounds import group_requests
from pptflow.template_match import business_data_capability

def questions(n=2):
    return dict(slideId='Generic',title='待决定事项',objective='请分别作出决策',visualSuggestion='先列待确认事项，下方是边界',
                bullets=[f'事项{k}：是否批准该方案？' for k in range(n)]+['当前尚未批准。'])
def chronology():
    return dict(slideId='Unrelated',title='分阶段实施',objective='理解评估与决策',visualSuggestion='时间轴及条件',
                bullets=['背景另列。','第1—2月准备；第3—5月执行。','评估报告后再决定是否继续。','目标尚未达成。'])
def fixture(obstacle=False,motion=None):
    d=Presentation();d.slide_width=Pt(960);d.slide_height=Pt(540);d.slides.add_slide(d.slide_layouts[6]);sl=d.slides.add_slide(d.slide_layouts[6])
    title=sl.shapes.add_textbox(Pt(60),Pt(16),Pt(450),Pt(45));title.text='Sample title'
    fg=[dict(shapeId=title.shape_id,groupPath=[],role='title',action='rewrite')];b=[]
    for i in range(2):
        g=sl.shapes.add_group_shape();lab=g.shapes.add_textbox(Pt(60+430*i),Pt(130),Pt(350),Pt(34));lab.text='Sample heading'
        body=g.shapes.add_textbox(Pt(60+430*i),Pt(230),Pt(350),Pt(50));body.text='Sample evidence'
        fg.extend(dict(shapeId=sh.shape_id,groupPath=[g.shape_id],role=role,action='rewrite') for sh,role in [(lab,'decision-heading'),(body,'decision-detail')])
        b.append(dict(groupId=g.shape_id,role='decision',textIds=[lab.shape_id,body.shape_id]))
    if obstacle:sl.shapes.add_shape(MSO_SHAPE.RECTANGLE,Pt(300),Pt(486),Pt(50),Pt(12))
    if motion:
        from lxml import etree as E
        from pptflow.agent.template_adaptation import NS
        tm=E.SubElement(sl._element,'{'+NS['p']+'}timing');node=E.SubElement(tm,'{'+NS['p']+'}spTgt',spid=str(b[0]['groupId'] if motion!='child' else b[0]['textIds'][0]))
        if motion=='paragraph':E.SubElement(node,'{'+NS['p']+'}txEl')
    buf=io.BytesIO();d.save(buf);raw=buf.getvalue();actual=Presentation(io.BytesIO(raw)).slides[1];base={}
    for key,a in [('layout',actual.slide_layout),('master',actual.slide_layout.slide_master)]:
        base[key]=dict(sha256=hashlib.sha256(a.part.blob).hexdigest(),paintIds=[s.shape_id for s in a.shapes if not s.is_placeholder])
    box=[64,635,1152,74];pf=dict(sourceSlide=2,foregroundText=fg,contentBox=box,narrativeSlot=dict(kind='decision-requests',groups=b,qualificationBox=box,baseArtwork=base,bodyInkIds=[]))
    pk=dict(id='another-pack',nativePptxData=base64.b64encode(raw).decode(),adaptation=dict(canvas=[1280,720],sourceSha256=hashlib.sha256(raw).hexdigest(),pages=[pf]))
    return pk,pf,raw
class NarrativeLayoutTests(unittest.TestCase):
    def test_two_ranges_in_one_bullet_not_one_or_four_stages(self):
        x=demand(chronology());self.assertEqual(x['primaryCount'],2);self.assertEqual(x['primaryBullets'],[1]);self.assertEqual(x['intervals'],[[1,2,'月'],[3,5,'月']]);self.assertEqual(x['terminalBullets'],[2]);self.assertEqual(sorted(set(x['primaryBullets']+x['remainingBullets'])),list(range(x['bulletCount'])))
    def test_wrong_order_and_missing_terminal_never_gain_same_five_step_permission(self):
        q=chronology();q['bullets'][1]='第4-6月准备；第3-5月执行。';self.assertFalse(demand(q)['valid']);q=chronology();q['bullets'][2]='评估情况';self.assertNotEqual(demand(q)['kind'],'phases-then-decision')
    def test_decision_reqs_are_not_decorative_qualifications(self):
        p=questions();p['bullets'].insert(0,'两地范围为拟议方案。');n=demand(p);self.assertEqual(n['primaryCount'],2);self.assertEqual(n['primaryBullets'],[1,2]);self.assertEqual(n['remainingBullets'],[0,3])
    def test_uses_other_family_page_and_two_groups_not_blue6_or_three(self):
        pk,pf,raw=fixture();n=demand(questions());out=source_plan(pk,pf,raw,n,'other-id');self.assertEqual(out['sourceSlide'],2);self.assertEqual(len(out['groups']),2)
        with self.assertRaisesRegex(ValueError,'数量'):source_plan(pk,pf,raw,demand(questions(3)),'other-id')
        with self.assertRaisesRegex(ValueError,'未核准'):source_plan(pk,pf,raw,demand(chronology()),'other-id')
    def test_changed_inherited_artwork_and_intrusion_in_band_are_blocked(self):
        pk,pf,raw=fixture(True)
        with self.assertRaisesRegex(ValueError,'占用'):source_plan(pk,pf,raw,demand(questions()),'A')
        pk,pf,raw=fixture();pf['narrativeSlot']['baseArtwork']['layout']['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'底图'):source_plan(pk,pf,raw,demand(questions()),'A')
    def test_whole_object_animation_stays_child_or_paragraph_target_is_not_granted(self):
        for policy in ('whole','child','paragraph'):
            pk,pf,raw=fixture(motion=policy)
            if policy=='whole':self.assertEqual(source_plan(pk,pf,raw,demand(questions()),'A')['sourceSlide'],2)
            else:
                with self.assertRaisesRegex(ValueError,'动画依赖'):source_plan(pk,pf,raw,demand(questions()),'A')
    def test_disallowed_oversized_headline_never_reaches_render(self):
        pk,pf,raw=fixture();pf['applyDeclaredTextWidths']=True;pf['textBoxOverrides']=[dict(shapeId=pf['foregroundText'][0]['shapeId'],widthPt=2000)]
        with self.assertRaisesRegex(ValueError,'标题扩宽'):source_plan(pk,pf,raw,demand(questions()),'A')
    def test_unknown_source_text_and_wrong_parent_fail_closed(self):
        pk,pf,raw=fixture();pf['narrativeSlot']['groups'][1]['textIds']=pf['narrativeSlot']['groups'][0]['textIds']
        with self.assertRaisesRegex(ValueError,'组内'):source_plan(pk,pf,raw,demand(questions()),'A')
        pk,pf,raw=fixture();pf['foregroundText'].pop()
        with self.assertRaisesRegex(ValueError,'样例'):source_plan(pk,pf,raw,demand(questions()),'A')
    def test_local_supplement_not_free_deck_or_data_frame(self):
        pk,pf,raw=fixture();b=source_plan(pk,pf,raw,demand(questions()),'A')
        with self.assertRaisesRegex(ValueError,'不承载'):business_data_capability(pk,pf,raw,'table','A')
        with self.assertRaisesRegex(ValueError,'必须规划'):check_flow(S(flow=[S(newIds=[],box=None)],dropIds=[]),b)
        with self.assertRaisesRegex(ValueError,'删除'):check_flow(S(flow=[S(newIds=['conditions'],box=[64,635,1152,74])],dropIds=[4]),b)
        for svg in ('<svg/>','<svg><image href="raw.png"/></svg>','<svg><rect/><text>Conditions</text></svg>'):
            with self.assertRaisesRegex(ValueError,'可编辑文字'):check_art(S(svg=svg,nativeObjects=[],replaceShapeIds=[],allowFullCanvas=False),b)
    def test_adding_authorization_for_another_role_does_not_unlock_legacy_overlay(self):
        from pptflow.agent.template_adaptation import TemplatePage,validate_matched_objects
        pk,pf,raw=fixture();v=TemplatePage(slideId='Legacy',sourceSlide=2,explanation='old text-only route',texts=[],svg='<svg><text>Not authorized here</text></svg>')
        with self.assertRaisesRegex(ValueError,'不能借用'):validate_matched_objects(pk,v,pf,selection={'preserveSourcePage':True,'sourceSlide':2})
    def test_only_new_source_verified_template_companions_use_real_converter_trace(self):
        with tempfile.TemporaryDirectory() as d:
            parent=Path(d);name='Any';p=parent/'pages'/name;p.mkdir(parents=True);(p/'authored.json').write_text('{"nativeObjects":[]}')
            bp=dict(pageMode='template',layoutPlan=dict(flow=[dict(role='limits',newIds=['limits'],box=[60,635,1000,66])]))
            arg=({name:dict(blueprint=bp)},[dict(slideId=name)],parent,[1280,720])
            for s,yes in [({},False),(dict(sourceTextPolicy='strict-region'),False),(dict(narrativeBinding={'kind':'decision-requests'}),True)]:
                (p/'template.json').write_text(json.dumps({'layoutSelection':s}));self.assertEqual(bool(group_requests(*arg)),yes)
if __name__=='__main__':unittest.main()
