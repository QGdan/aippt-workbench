"""Isolated single-page SVG and native template checks up to import. No model or live server."""
import os,json,shutil,sys,tempfile,unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
from lxml import etree as E
ROOT=Path(__file__).resolve().parents[2];APP=ROOT/'app';sys.path.insert(0,str(APP/'src'))
from pptflow.agent.codex_tools import PptTools
from pptflow.agent.goal import GoalRequest
from pptflow.agent.tools import ToolContext
from pptflow.agent.svg_layout_bounds import _native_ink,IDENTITY
from pptflow.ingest import ingest_project
from pptflow.planning.draft import source_fingerprint
from pptflow.runtime import read_json,write_json,sha256
from pptflow.workbench import ModelSession,Workbench,start_project

class DesignGuideTests(unittest.TestCase):
    def test_decision_scope_and_overview(self):
        from pptflow.agent.page_gallery import decision_review
        from pptflow.agent.codex_context import hybrid_overview
        def row(t,g,y):
            return dict(text=t,groupPath=[g],coordinateSpace='slide',bound=[10,y,200,20])
        rows=[row('待批准',1,10),row('中心负责人',1,35),row('系统适配',1,70),
              row('信息化负责人',1,95),row('非报价',2,240)]
        focus=dict(issues={})
        decision_review(rows,focus)
        self.assertEqual(set(focus['issues']),{'scope','roles'})
        rows[2]['groupPath']=[3]
        rows[4]['bound'][1]=40
        other=dict(issues={})
        decision_review(rows,other)
        self.assertFalse(other['issues'])
        pages=[dict(sourceSlide=i,role='主题') for i in (1,2)]
        route=dict(ruleSources=[dict(pages=pages,rules=['保留母版'])])
        summary,template=hybrid_overview(route,dict(pages=pages),pages[1])
        self.assertEqual(template['pages'],pages[1:])
        self.assertEqual(summary['ruleSources'],[dict(rules=['保留母版'])])
        self.assertEqual(len(route['ruleSources'][0]['pages']),2)

    def test_statement_evidence(self):
        from pptflow.agent.type_scale import plain_quantities, inspect_svg
        from pptflow.agent.page_gallery import editorial_review, shared_issues
        svg='<svg><g id="facts" fill="#123A62"><text font-size="58" fill="#0B5CA2" font-weight="bold">80<tspan font-size="30"> 万元</tspan></text></g></svg>'
        fixed=plain_quantities(svg,18)
        self.assertEqual(fixed,plain_quantities(fixed,18))
        self.assertNotIn('bold',fixed)
        self.assertEqual(fixed.count('font-size="24.000"'),2)
        self.assertIn('80<tspan',fixed)
        plan=dict(flow=[dict(newIds=['facts'],box=[0,0,240,90],typeRole='number')])
        warnings=inspect_svg(fixed,plan,dict(plainData=True,revision=2,typePt=dict(body=18),mode='projection'))
        self.assertIn('80',[r['text'] for r in warnings])
        self.assertNotIn('未形成字号层级',str(warnings))
        def item(i,text):
            return dict(text=text,shapeId=i,groupPath=[1],coordinateSpace='slide',bound=[0,25*i,120,20],fontSize=18)
        rows=[item(i,t) for i,t in enumerate(['待批准','80万元','负责人','准备','培训'])]
        first=dict(readingFocus=editorial_review(rows,18))
        second=dict(readingFocus=editorial_review(rows[1:],18))
        self.assertEqual(set(first['readingFocus']['issues']),{'density','detached'})
        self.assertEqual(shared_issues([first,second]),[first['readingFocus']['issues']['detached']])
        self.assertFalse(shared_issues([first,dict(readingFocus=editorial_review(rows[2:],18))]))

    def test_reading_focus(self):
        from pptflow.agent.page_gallery import reading_focus
        def line(n,s,y,pt=18):
            return dict(text=s,coordinateSpace='slide',shapeId=n,bound=[0,y,90,20],
                        fontSize=pt,groupPath=[1 if n==1 else 2])
        rows=[line(1,'拟议上限80万元',0,28),line(2,'80 万元',50,40),
              line(3,'待批准',80),line(4,'非报价',150),line(5,'负责人',110)]
        rows.append(dict(line(6,'80万元',45,80),coordinateSpace='cell-local-size-only'))
        result=reading_focus(rows)
        self.assertEqual(result['values'],[dict(value='80万元',mentions=2,largestId=2,
                         emphasizedIds=[1,2],nearestCaveatId=4,gapPt=80)])
        self.assertEqual(result['busiestGroups'][0]['lines'],4)
        rows[0]['text']='拟议上限'
        rows[3]['bound'][1]=72
        better=reading_focus(rows)['values'][0]
        self.assertEqual((better['emphasizedIds'],better['gapPt']),([2],2))

    def test_cross_region_clearance(self):
        from pptflow.agent.scene_finish import negotiate
        from pptflow.agent.reference_composition import FreeRecipe
        recipe=FreeRecipe(caseId='2',sceneAnchor='auto',freeScene=True)
        for locked,length,allowed in [(True,60,False),(False,880,False),(False,60,True)]:
            title,body,ground=[40,40,1200,100],[40,160,1200,300],[40,480,1200,200]
            def fit(text,role,width):
                return dict(status='measured',minWidth=60,lines=['line']*(1 if length<width else 2))
            plan=negotiate(recipe,title,body,ground,locked,fit,'title','示例',None,20)
            self.assertEqual('lane' in plan,allowed)
            if allowed:
                self.assertEqual(title[2],body[2])
                self.assertEqual(body[2]+20,plan['lane'])
                self.assertEqual(ground[1],title[1])
            else:
                self.assertEqual(ground,plan['original'])
                self.assertEqual(title[2],1200)

    def test_scene_rejects_opaque_subject(self):
        from PIL import Image
        from pptflow.agent.reference_composition import SceneRecipe
        from pptflow.agent.scene_layers import scene
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'image.png'
            Image.new('RGB',(160,90),'white').save(path)
            assets={key:dict(path=path) for key in ('a','b')}
            recipe=SceneRecipe(caseId='1',sceneAnchor='auto',
                               parts=[dict(kind='image',ref=k) for k in assets])
            with self.assertRaisesRegex(ValueError,'透明轮廓'):
                scene(recipe,assets,[0,0,480,360],None,[])

    def test_continuity_cues(self):
        from pptflow.agent.visual_rhythm import continuity
        def declared(sid,x):
            flow=[dict(role='标题',box=[x,30,600,60]),dict(role='正文',box=[40,100,500,410])]
            return dict(slideId=sid,blueprint=dict(layoutPlan=dict(flow=flow)))
        outlines=[dict(slideId=k) for k in 'abcd']
        decisions={k:dict(relation='decision' if k=='b' else 'comparison') for k in 'abcd'}
        cues=continuity([declared(k,x) for k,x in zip('dcba',[180,90,40,40])],
                        outlines,{'d':{'sourceSlide':1}},decisions)
        self.assertEqual(cues['b']['previous'],'a')
        self.assertTrue(cues['b']['inspect'])
        self.assertEqual(cues['c']['usualOrigin'],[40,30])
        self.assertNotIn('origin',cues['d'])
        pages=[declared(k,40) for k in 'abcd']
        for page,x in zip(pages,[60,70,140,160]):
            page['blueprint']['layoutPlan']['flow'].append(dict(role='chart',box=[x,150,420,240]))
        cues=continuity(pages,outlines,{'d':{'sourceSlide':1}},decisions,compare_roles=True)
        self.assertTrue(any('对照 a 的 图表' in note for note in cues['c']['inspect']))
        self.assertNotIn('tracks',cues['d'])

    def test_shared_tracks_and_reading_order(self):
        from pptflow.agent.layout_system import band_layout
        from pptflow.agent.reference_composition import BandedRecipe,adjust_recipe,split
        groups=[['b2','b1','b3'],['b4','b5','b6']]
        rows=[dict(id='b'+str(i),text='长说明' if i in (1,5) else '短') for i in range(1,7)]
        recipe=BandedRecipe(caseId='9',structure='grid',bands=groups)
        def measured(text,role,w):
            lines=2 if text=='长说明' and w<380 else 1
            return dict(status='measured',minWidth=40,height=30*lines,lines=['行']*lines)
        def layout(equal):
            return band_layout([0,0,960,240],rows,recipe.model_copy(update={'equalColumns':equal}),
                               split,measured,lambda r:0,lambda r:'body',16)
        _,offsets,fixed=layout(True)
        self.assertEqual(offsets['b2'],-15)
        _,_,flex=layout(False)
        self.assertLess(flex[0]['height'],fixed[0]['height'])
        self.assertEqual(flex[0]['widths'],flex[1]['widths'])
        flat=adjust_recipe({'patterns':{'9':['rows',30,'']}},recipe,'structure',{})
        self.assertEqual(flat.order,sum(groups,[]))
        self.assertFalse(flat.bands)

    def test_material_frame_and_scale(self):
        from pptflow.agent.page_gallery import image_fit,signature,relationship,visual_options
        from PIL import Image
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'source.png'
            Image.new('RGB',(240,120)).save(path)
            asset=dict(assetId='photo',kind='image',sourceId='s',path=str(path))
            page=dict(sourceIds=['s'])
            info=visual_options(page,{},[dict(asset,sourceId='other'),asset])
            self.assertTrue(info['images'][0]['pageSource'])
            fit=image_fit('<svg><image href="asset:photo" width="90" height="90"/></svg>',[asset])
            self.assertEqual(fit[0]['contain'],[90,45])
        def sample(distance):
            rows=[dict(text=str(i),bound=[distance*i,50,100,40],coordinateSpace='slide') for i in (1,2)]
            text,axes=signature(rows)
            return dict(text=text,axes=axes,sha256=str(distance))
        self.assertEqual(relationship(sample(80),sample(120)),'同一文字结构')

    @unittest.skipUnless(os.environ.get('PPTFLOW_OFFICE_GALLERY')=='1','Opt in to local PowerPoint export')
    def test_gallery_replay(self):
        with tempfile.TemporaryDirectory() as td:
            project,folder,t,sid,invoke=offline_page(Path(td),50,slide_id='P06')
            from pptflow.agent.page_gallery import Verdict
            from pptflow.agent.codex_tools import ContextInput
            self.assertIn('images',t.context(ContextInput(slideId=sid))['visualOptions'])
            title=t.pages[0]['title']
            texts=[title,*t.pages[0]['bullets'][:2]]
            def option(vertical):
                flow=[]
                svg='<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720" lang="zh-CN"><rect width="1280" height="720" fill="#FFFFFF"/>'
                boxes=[[70,55,1120,110],[70,250,545,130],[655,250,545,130]]
                if vertical:boxes[1:]=[[70,220,1100,130],[70,420,1100,130]]
                for i,(x,y,w,h) in enumerate(boxes):
                    key=['headline','system','operation'][i]
                    flow.append(dict(role='标题' if not i else '分项',newIds=[key],box=[x,y,w,h],priority='primary' if not i else 'support',contentIds=['title' if not i else f'b{i}']))
                    svg+=f'<g id="{key}" transform="translate({x} {y})"><text x="12" y="65" font-family="Microsoft YaHei" font-size="{48 if not i else 27}" fill="#16354A">{texts[i]}</text></g>'
                return dict(layoutPlan=dict(flow=flow,compositionReason='金额分组'),designChoice=dict(layout='custom',relation='allocation',reason='分项可读'),visualBlueprint='逐行核对' if vertical else '并列核对',designExplanation='分项核对',svg=svg+'</svg>')
            one=option(False)
            bp=dict(readerQuestion='如何分配？',takeaway=title,dominantVisual='分项',evidencePlacement='原文',adjacentContrast='单页',pageMode='svg-native',headline=title,evidenceGrouping='金额紧邻用途',visualChoice='可编辑文字',assetPlan=dict(mainSource='editable',purpose='核算'),layoutPlan=one['layoutPlan'],designChoice=one['designChoice'])
            design=dict(rationale='逐项对照',visualStyle='editorial',palette={'background':'#FFFFFF','body':'#16354A','secondary':'#365568','accent':'#226890','risk':'#783333'},typography={'body':'Microsoft YaHei','heading':'Microsoft YaHei'},motif='留白',pages=[dict(slideId=sid,relationship='分项',visualBlueprint=one['visualBlueprint'],blueprint=bp)])
            invoke('ppt-art-director@35','ppt_save_design',design,1)
            draft=dict(slideId=sid,blueprintRevision=t.blueprint(sid)[1],designExplanation='分项核对',svg=one['svg'],alternative=option(True))
            response=t.call('ppt_invoke_skill',dict(skillRef='ppt-upstream-author@19',tool='ppt_write_page',arguments=draft),'2')
            self.assertEqual(sum(i['type']=='image' for i in response['content']),2)
            out=json.loads(response['content'][0]['text'])
            out['views']=[json.loads(i['text']) for i in response['content'][1:] if i['type']=='text']
            self.assertEqual(out['comparison'],'文字空间关系变化')
            verdict=Verdict(proofId=out['views'][1]['proofId'],firstRead=title,hierarchy='标题先读',materialFit='金额与用途成组',tradeoff='逐行留白更多',residualRisk='只测部分文案')
            published=invoke('ppt-deliver@9','ppt_publish',verdict.model_dump(),3)
            self.assertTrue(published['visualSelection']['matchesPreview'])
            self.assertEqual(t.blueprint(sid)[0]['visualBlueprint'],'逐行核对')

    def curated_page(self,td,revision):
        project,folder,t,sid,invoke=offline_page(Path(td),revision,slide_id='P06',picture=True,source_budget=revision in (61,62,63,64,65))
        from pptflow.agent.codex_tools import ContextInput
        self.assertTrue(t.context(ContextInput(slideId=sid))['designGuide']['examples'])
        title=t.pages[0]['title']
        one=dict(visualBlueprint='按预算分项核对',designChoice=dict(layout='custom',relation='allocation',reason='分项核对'),layoutPlan=dict(flow=[dict(role='标题',priority='primary',newIds=['subject'],box=[64,48,1152,88],contentIds=['title'])],compositionReason='标题先读'))
        bp=dict(readerQuestion='如何分配？',takeaway=title,dominantVisual='分项',evidencePlacement='原文',adjacentContrast='单页',pageMode='svg-native',headline=title,evidenceGrouping='金额紧邻用途',visualChoice='可编辑文字',assetPlan=dict(mainSource='editable',purpose='核算'),layoutPlan=one['layoutPlan'],designChoice=one['designChoice'])
        design=dict(rationale='逐项对照',visualStyle='editorial',palette={'background':'#FFFFFF','body':'#16354A','secondary':'#365568','accent':'#226890','risk':'#783333'},typography={'body':'Microsoft YaHei','heading':'Microsoft YaHei'},motif='留白',pages=[dict(slideId=sid,relationship='分项',visualBlueprint=one['visualBlueprint'],blueprint=bp)])
        director='ppt-art-director@'+str(revision-15)
        saved=invoke(director,'ppt_save_design',design,1)
        self.assertEqual(saved['designFeedback'][sid]['continuity']['origin'],[64,48])
        library=t.knowledge['clusters']
        keys=list(library)
        if len(keys)<2:
            self.skipTest('Optional donor pack unavailable')
        def show(args,i):
            response=t.call('ppt_invoke_skill',dict(skillRef=director,tool='ppt_compose',arguments=args),str(i))
            self.assertEqual(sum(x['type']=='image' for x in response['content']),2,response['content'][0].get('text'))
            views=[json.loads(x['text']) for x in response['content'][1:] if x['type']=='text']
            self.assertEqual(views[0]['boundCopy'],views[1]['boundCopy'])
            self.assertFalse([v['overflow'] for v in views if v['overflow']])
            self.assertEqual(len(views[0]['visualEvidence']['edgeSharePct']),9)
            return views
        return t,sid,invoke,show,keys,title

    def test_data_encoding(self):
        from pptflow.agent.modular_layout import encoding
        book=dict(family='Microsoft YaHei')
        data=dict(categories=['2026-11','2026-12','2027-01'],series=[dict(name='金额',values=[3,4,1])])
        self.assertEqual(encoding(data,None,book)['kind'],'line')
        data['categories'][-1]='2027-03'
        self.assertEqual(encoding(data,None,book)['kind'],'column')
        with self.assertRaises(ValueError):
            encoding(data,'line',book)
        data['categories']=['分类说明'*8+str(i) for i in range(3)]
        self.assertEqual(encoding(data,None,book)['kind'],'table')
        from pptflow.agent.native_workspace import common_axis
        first=dict(data,unit='万元')
        second=dict(first,series=[dict(name='金额',values=[-6,3,5])])
        axes=common_axis([first,second])
        self.assertLessEqual(axes['minimum'],-6)
        self.assertGreaterEqual(axes['maximum'],5)
        with self.assertRaises(ValueError):
            common_axis([first,dict(second,unit='元')])

    @unittest.skipUnless(os.environ.get('PPTFLOW_OFFICE_CASES')=='1','Opt in to modular composition export')
    def test_modular_direction(self):
        from zipfile import ZipFile
        from pptflow.agent.page_gallery import Verdict
        with tempfile.TemporaryDirectory() as td:
            t,sid,invoke,show,keys,title=self.curated_page(td,65)
            mapped=invoke('ppt-upstream-author@19','ppt_map_data',dict(datasets=[
                dict(sourceId='budget',unit='预算万元',firstDataRow=i,lastDataRow=i+1,
                     categoryColumn=1,valueColumns=[2]) for i in (2,4)]),70)
            parts=[dict(kind='image',ref=k+'-image') for k in ('fixture','cutout')]
            parts.extend(dict(kind='chart',ref=d['datasetId']) for d in mapped['datasets'])
            recipe=dict(caseId='9',modular=True,sharedScale=True,structure='stack',language='8',metrics={'b3':'36万元'},
                        clusters={'b1':keys[0],'b2':keys[1]},harmonize=True,parts=parts,
                        sceneAnchor='auto',middleImage='middle-image',photoFinish='both',contact=True)
            a,b=show(dict(concept=recipe),71)
            self.assertNotEqual(a['composition']['tracks'],b['composition']['tracks'])
            self.assertEqual(b['composition']['span'],'b5')
            for view in (a,b):
                plan=view['composition']
                if plan['boxes']['b1'][1]==plan['boxes']['b2'][1]:
                    self.assertEqual(plan['boxes']['b1'][3],plan['boxes']['b2'][3])
                self.assertEqual(set(plan['plots']),{'p3','p4'})
                self.assertEqual(plan['boxes']['p3'][3],plan['boxes']['p4'][3])
                self.assertEqual(set(plan['boxes']),{'b1','b2','b3','b4','b5','p1','p3','p4'})
                boxes=list(plan['boxes'].values())
                for i,(x,y,w,h) in enumerate(boxes):
                    for u,v,r,d in boxes[i+1:]:
                        self.assertTrue(x+w<=u or u+r<=x or y+h<=v or v+d<=y)
            verdict=Verdict(proofId=b['proofId'],firstRead=title,hierarchy='总额与两组分项',
                materialFit='占位图仅用于检查空间',tradeoff='复核第二种分组',residualRisk='离线验证')
            result=invoke('ppt-deliver@9','ppt_publish',verdict.model_dump(),72)
            self.assertTrue(result['visualSelection']['matchesPreview'])
            self.assertEqual(read_json(t.folder/'gallery/choice.json')['composition']['tracks'],b['composition']['tracks'])
            from pptflow.agent.codex_tools import ContextInput
            self.assertTrue(t.context(ContextInput(method='artifacts'))['artifacts'])
            with ZipFile(next(Path(td).rglob('deck.pptx'))) as z:
                xml=z.read('ppt/slides/slide1.xml')
                for key in keys[:2]:
                    self.assertIn(key.encode(),xml)
                self.assertIn('36万元'.encode(),xml)
                self.assertEqual(xml.count(b'<p:pic>'),3)
                charts=[z.read(n) for n in z.namelist() if n.startswith('ppt/charts/chart') and n.endswith('.xml')]
                self.assertEqual(len(charts),2)
                scales=[E.fromstring(c).find('.//{*}valAx/{*}scaling') for c in charts]
                for scale in scales:
                    self.assertEqual(float(scale.find('{*}min').get('val')),0)
                    self.assertEqual(float(scale.find('{*}max').get('val')),a['composition']['commonAxis']['maximum'])
                self.assertGreaterEqual(a['composition']['commonAxis']['maximum'],12)
                for label in ('系统适配','人员培训','试点运营','评估与复盘'):
                    self.assertIn(label.encode(),b''.join(charts))

    @unittest.skipUnless(os.environ.get('PPTFLOW_OFFICE_CASES')=='1','Opt in to reference case export')
    def test_joint_direction(self):
        from zipfile import ZipFile
        from pptflow.agent.page_gallery import Verdict
        with tempfile.TemporaryDirectory() as td:
            t,sid,invoke,show,keys,title=self.curated_page(td,61)
            mapped=invoke('ppt-upstream-author@19','ppt_map_data',dict(datasets=[dict(sourceId='budget',
                unit='预算万元',firstDataRow=2,lastDataRow=5,categoryColumn=1,valueColumns=[2])]),70)
            joint=dict(caseId='9',structure='asymmetric',language='8',emphasis='b3',focusPhrase='36万元',
                       clusters={'b1':keys[0]},harmonize=True,evidenceRef=mapped['datasets'][0]['datasetId'],
                       parts=[dict(kind='image',ref=k+'-image') for k in ('fixture','cutout')],
                       sceneAnchor='auto',middleImage='middle-image',photoFinish='both',groundPct=15,
                       contact=True,lightFrom='left')
            a,b=show(dict(concept=joint),71)
            self.assertEqual(a['jointPlan']['pairedWith'],'chart')
            self.assertEqual(b['jointPlan']['pairedWith'],'scene')
            self.assertTrue(a['scenePlan']['contactFootprint'])
            self.assertIn('areaDelta',a['sceneReview']['pageDelta'])
            for view in (a,b):
                self.assertEqual(set(view['jointPlan']['detailPct']),{'chart','metric','scene','copy'})
                boxes=list(view['jointPlan']['boxes'].values())
                for i,(x,y,w,h) in enumerate(boxes):
                    for u,v,r,d in boxes[i+1:]:
                        self.assertTrue(x+w<=u or u+r<=x or y+h<=v or v+d<=y)
            verdict=Verdict(proofId=b['proofId'],firstRead=title,hierarchy='总额与场景到图表明细',
                materialFit='几何占位只演示接触关系',tradeoff='图表与明细靠近便于核对',residualRisk='离线验证')
            result=invoke('ppt-deliver@9','ppt_publish',verdict.model_dump(),72)
            self.assertTrue(result['visualSelection']['matchesPreview'])
            self.assertEqual(read_json(t.folder/'gallery/choice.json')['jointPlan']['pairedWith'],'scene')
            with ZipFile(next(Path(td).rglob('deck.pptx'))) as z:
                xml=z.read('ppt/slides/slide1.xml')
                self.assertIn(keys[0].encode(),xml)
                self.assertIn('36万元'.encode(),xml)
                self.assertEqual(xml.count(b'<p:pic>'),3)
                self.assertIn(b'prst="ellipse"',xml)
                charts=[n for n in z.namelist() if n.startswith('ppt/charts/chart') and n.endswith('.xml')]
                self.assertEqual(len(charts),1)
                self.assertIn('系统适配'.encode(),z.read(charts[0]))

    @unittest.skipUnless(os.environ.get('PPTFLOW_OFFICE_CASES')=='1','Opt in to reference case export')
    def test_curated_direction(self):
        from zipfile import ZipFile
        from pptflow.agent.page_gallery import Verdict
        from pptflow.agent.codex_tools import ContextInput
        with tempfile.TemporaryDirectory() as td:
            t,sid,invoke,show,keys,title=self.curated_page(td,60)
            guide=t.context(ContextInput(slideId=sid))['designGuide']
            self.assertIn('b1',guide['componentFit'][0]['fit'])
            self.assertTrue(guide['organization']['fullAndHalfLines'])
            first=dict(caseId='9',structure='asymmetric',language='8',emphasis='b3',
                       harmonize=True,clusters={'b1':keys[0]})
            groups=[['b3'],['b1','b2'],['b4','b5']]
            grouped=dict(first,structure='grid',bands=groups,imageLinks={'b2':'fixture-image'})
            views=show(dict(concept=first,contrast=grouped),2)
            pair=views[1]['imagePairs'][0]
            self.assertEqual(pair['contentId'],'b2')
            x,y,w,h=pair['localBox']
            u,v,c,d=pair['cell']
            self.assertTrue(u<=x<x+w<u+c and v<=y<y+h<=v+d)
            self.assertLessEqual(abs(w*2-h*3),3)
            plan=views[1]['bandPlan']
            self.assertEqual([r['ids'] for r in plan],groups)
            self.assertEqual(plan[1]['widths'],plan[2]['widths'])
            self.assertTrue(all(r['height']<=r['allocated'] for r in plan))
            self.assertTrue(views[0]['artDirection'])
            self.assertIn('quiet',views[0]['layoutDelta'])
            edited,prior=show(dict(reviseFrom=views[0]['proofId'],issue='突出总额并保留审批限定',
                                   concept=dict(first,focusPhrase='36万元')),3)
            self.assertIn(40,edited['visualEvidence']['typePt'])
            self.assertEqual(prior['proofId'],views[0]['proofId'])
            self.assertEqual(edited['recipe']['clusters'],{'b1':keys[0]})
            paired,shared=show(dict(concept=grouped),4)
            self.assertEqual(paired['proofId'],views[1]['proofId'])
            self.assertFalse(shared['recipe']['imageLinks'])
            layered=dict(first,structure='grid',bands=groups,share=33,sceneAnchor='auto',freeScene=True,photoFinish='both',
                         parts=[dict(kind='image',ref=k+'-image') for k in ('fixture','cutout')])
            layered['middleImage']='middle-image'
            narrative=dict(layered,structure='stack',bands=[],clusters={},harmonize=False,
                           sceneAnchor='right',share=45,wrapContour=True)
            wrapped,straight=show(dict(concept=narrative),50)
            plan=wrapped['contourPlan']
            self.assertGreater(len({line['rightLimit'] for line in plan['lines']}),1)
            self.assertTrue(all(line['estimatedEnd']<=line['rightLimit'] for line in plan['lines']))
            self.assertEqual(wrapped['assets'],straight['assets'])
            self.assertFalse(straight['recipe']['wrapContour'])
            self.assertEqual(wrapped['sceneReview']['against'],straight['proofId'])
            self.assertTrue(all(line['clearanceRemaining']>=0 for line in plan['lines']))
            self.assertGreater(plan['renderedBorrowedLines'],0,plan)
            centered=dict(narrative,sceneSide='center',share=30,freeScene=False,sceneAnchor='center',
                          groundPct=14,lightFrom='left')
            left=dict(centered,sceneSide='left',share=41)
            pair=show(dict(concept=centered,contrast=left),51)
            for proof in pair:
                contour=proof['contourPlan']
                self.assertTrue(all(row['clearanceRemaining']>=0 for row in contour['lines']))
                self.assertTrue(proof['sceneReview']['pageDelta']['sameMaterials'])
                self.assertGreater(proof['scenePlan']['edgeSamples'],0)
            self.assertEqual({r['after'] for r in pair[0]['contourPlan']['lines']},{False,True})
            self.assertTrue(all(r['after'] for r in pair[1]['contourPlan']['lines']))
            center_plan=pair[0]['contourPlan']
            self.assertIn('quietDelta',pair[0]['sceneReview']['pageDelta'])
            for view in pair:
                by_id={}
                for line in view['contourPlan']['lines']:
                    by_id.setdefault(line['id'],set()).add((line['after'],line['leftLimit']))
                self.assertEqual(len(by_id),5)
                self.assertTrue(all(len(v)==1 for v in by_id.values()))
            controlled=dict(centered,splitAfter=center_plan['splitAfter'])
            contour,rect=show(dict(concept=controlled),52)
            self.assertFalse(rect['recipe']['wrapContour'])
            self.assertEqual(rect['contourPlan']['splitAfter'],center_plan['splitAfter'])
            self.assertEqual(contour['scenePlan']['frontBox'],rect['scenePlan']['frontBox'])
            layered.update(lightFrom='left',groundPct=12)
            fused,apart=show(dict(concept=layered),5)
            self.assertEqual(fused['assets'],apart['assets'])
            self.assertFalse(apart['recipe']['freeScene'])
            self.assertTrue(fused['scenePlan']['extension']['crossed'])
            self.assertEqual(fused['sceneReview']['against'],apart['proofId'])
            self.assertGreater(fused['scenePlan']['overlapDepth'],0)
            self.assertIn('color',fused['balance']['leftTopPct'])
            self.assertNotEqual(*(sha256(t.folder/'gallery'/v['proofId']/'page.png') for v in (fused,apart)))
            clean,prior=show(dict(reviseFrom=fused['proofId'],issue='去掉投影与柔边对照轮廓',adjust='cleanEdges'),6)
            self.assertEqual(clean['scenePlan']['finish'],'clean')
            self.assertEqual(fused['proofId'],prior['proofId'])
            verdict=Verdict(proofId=fused['proofId'],firstRead=title,hierarchy='标题到上限再到明细',
                materialFit='电脑对应系统适配',tradeoff='前景和背景保持独立，可继续调整',residualRisk='离线验证')
            published=invoke('ppt-deliver@9','ppt_publish',verdict.model_dump(),7)
            self.assertTrue(published['visualSelection']['matchesPreview'])
            choice=read_json(t.folder/'gallery/choice.json')
            self.assertEqual(choice['alternatives'][0]['proofId'],clean['proofId'])
            with ZipFile(next(Path(td).rglob('deck.pptx'))) as z:
                xml=z.read('ppt/slides/slide1.xml')
                self.assertIn(b'<a:custGeom',xml)
                self.assertIn(keys[0].encode(),xml)
                self.assertIn('36万元'.encode(),xml)
                self.assertEqual(xml.count(b'<p:pic>'),3)
                self.assertIn(b'<a:outerShdw',xml)
                self.assertIn(b'dir="2700000"',xml)
                self.assertIn(fused['scenePlan']['shadowColor'].encode(),xml)
                self.assertIn(b'<a:softEdge',xml)
                self.assertTrue(E.fromstring(xml).xpath('//*[local-name()="srcRect" and @l>0]'))
                self.assertEqual(choice['scenePlan'],fused['scenePlan'])
                self.assertNotIn('输入标题'.encode(),xml)

    @unittest.skipUnless(os.environ.get('PPTFLOW_OFFICE_CASES')=='1','Opt in to reference case export')
    def test_art_transfer(self):
        with tempfile.TemporaryDirectory() as td:
            project,folder,t,sid,invoke=offline_page(Path(td),53,slide_id='P06')
            from pptflow.agent.page_gallery import choose,Verdict
            from pptflow.agent.codex_tools import ContextInput
            self.assertTrue(t.context(ContextInput(slideId=sid))['designGuide']['examples'])
            title=t.pages[0]['title']
            one=dict(visualBlueprint='按预算分项核对',designChoice=dict(layout='custom',relation='allocation',reason='分项核对'),layoutPlan=dict(flow=[dict(role='标题',priority='primary',newIds=['subject'],box=[64,48,1152,88],contentIds=['title'])],compositionReason='标题先读'))
            bp=dict(readerQuestion='如何分配？',takeaway=title,dominantVisual='分项',evidencePlacement='原文',adjacentContrast='单页',pageMode='svg-native',headline=title,evidenceGrouping='金额紧邻用途',visualChoice='可编辑文字',assetPlan=dict(mainSource='editable',purpose='核算'),layoutPlan=one['layoutPlan'],designChoice=one['designChoice'])
            design=dict(rationale='逐项对照',visualStyle='editorial',palette={'background':'#FFFFFF','body':'#16354A','secondary':'#365568','accent':'#226890','risk':'#783333'},typography={'body':'Microsoft YaHei','heading':'Microsoft YaHei'},motif='留白',pages=[dict(slideId=sid,relationship='分项',visualBlueprint=one['visualBlueprint'],blueprint=bp)])
            invoke('ppt-art-director@38','ppt_save_design',design,1)
            from zipfile import ZipFile
            from pptflow.runtime import read_json
            library=t.knowledge['clusters']
            keys=list(library)
            if len(keys)<2:
                self.skipTest('Optional donor pack unavailable')
            def show(args,i):
                response=t.call('ppt_invoke_skill',dict(skillRef='ppt-art-director@38',tool='ppt_compose',arguments=args),str(i))
                self.assertEqual(sum(x['type']=='image' for x in response['content']),2,response['content'][0].get('text'))
                views=[json.loads(x['text']) for x in response['content'][1:] if x['type']=='text']
                self.assertEqual(views[0]['boundCopy'],views[1]['boundCopy'])
                self.assertFalse([v['overflow'] for v in views if v['overflow']])
                self.assertEqual(len(views[0]['visualEvidence']['edgeSharePct']),9)
                return views
            views=show(dict(concept=dict(caseId='9',structure='asymmetric',language='6',emphasis='b3',
                                         clusters={'b1':keys[0],'b3':keys[1]}),
                            contrast=dict(caseId='9',structure='grid',language='8',clusters={'b1':keys[1]})),2)
            edited,prior=show(dict(reviseFrom=views[0]['proofId'],issue='协调底色并去掉预算项的重复图标',
                                   adjust='harmonize',removeClusters=['b3']),3)
            self.assertEqual(prior['proofId'],views[0]['proofId'])
            self.assertEqual(edited['recipe']['clusters'],{'b1':keys[0]})
            verdict=Verdict(proofId=edited['proofId'],firstRead=title,hierarchy='标题到上限再到明细',
                materialFit='电脑对应系统适配',tradeoff='移除预算项重复图标',residualRisk='离线验证')
            published=invoke('ppt-deliver@9','ppt_publish',verdict.model_dump(),4)
            self.assertTrue(published['visualSelection']['matchesPreview'])
            choice=read_json(t.folder/'gallery/choice.json')
            self.assertEqual(choice['alternatives'][0]['proofId'],prior['proofId'])
            with ZipFile(next(Path(td).rglob('deck.pptx'))) as z:
                xml=z.read('ppt/slides/slide1.xml')
                self.assertIn(b'<a:custGeom',xml)
                self.assertIn(keys[0].encode(),xml)
                self.assertNotIn(keys[1].encode(),xml)
                self.assertNotIn('输入标题'.encode(),xml)

    @unittest.skipUnless(os.environ.get('PPTFLOW_OFFICE_CASES')=='1','Opt in to reference case export')
    def test_studio_surfaces(self):
        with tempfile.TemporaryDirectory() as td:
            project,folder,t,sid,invoke=offline_page(Path(td),52,slide_id='P06')
            from pptflow.agent.page_gallery import choose,Verdict
            from pptflow.agent.codex_tools import ContextInput
            self.assertTrue(t.context(ContextInput(slideId=sid))['designGuide']['examples'])
            title=t.pages[0]['title']
            one=dict(visualBlueprint='按预算分项核对',designChoice=dict(layout='custom',relation='allocation',reason='分项核对'),layoutPlan=dict(flow=[dict(role='标题',priority='primary',newIds=['subject'],box=[64,48,1152,88],contentIds=['title'])],compositionReason='标题先读'))
            bp=dict(readerQuestion='如何分配？',takeaway=title,dominantVisual='分项',evidencePlacement='原文',adjacentContrast='单页',pageMode='svg-native',headline=title,evidenceGrouping='金额紧邻用途',visualChoice='可编辑文字',assetPlan=dict(mainSource='editable',purpose='核算'),layoutPlan=one['layoutPlan'],designChoice=one['designChoice'])
            design=dict(rationale='逐项对照',visualStyle='editorial',palette={'background':'#FFFFFF','body':'#16354A','secondary':'#365568','accent':'#226890','risk':'#783333'},typography={'body':'Microsoft YaHei','heading':'Microsoft YaHei'},motif='留白',pages=[dict(slideId=sid,relationship='分项',visualBlueprint=one['visualBlueprint'],blueprint=bp)])
            invoke('ppt-art-director@37','ppt_save_design',design,1)
            from zipfile import ZipFile
            library=t.knowledge['surfaces']
            plates=[k for k,v in library.items() if k.startswith('plate') and len(v['stops'])>1]
            badges=[k for k in library if k.startswith('badge')]
            if not plates or not badges:
                self.skipTest('Optional donor pack unavailable')
            args=dict(concept=dict(caseId='9',structure='asymmetric',style='journal',emphasis='b3',plate=plates[0]),
                      contrast=dict(caseId='9',structure='stack',style='jade',badge=badges[0]))
            response=t.call('ppt_invoke_skill',dict(skillRef='ppt-art-director@37',tool='ppt_compose',arguments=args),'2')
            self.assertEqual(sum(x['type']=='image' for x in response['content']),2,response['content'][0].get('text'))
            views=[json.loads(x['text']) for x in response['content'][1:] if x['type']=='text']
            self.assertEqual(views[0]['boundCopy'],views[1]['boundCopy'])
            self.assertFalse([v['overflow'] for v in views if v['overflow']])
            verdict=Verdict(proofId=views[1]['proofId'],firstRead=title,hierarchy='标题先读',materialFit='原生编号',tradeoff='逐行保留原文',residualRisk='离线验证')
            published=invoke('ppt-deliver@9','ppt_publish',verdict.model_dump(),3)
            self.assertTrue(published['visualSelection']['matchesPreview'])
            deck=next(Path(td).rglob('deck.pptx'))
            with ZipFile(deck) as z:
                xml=z.read('ppt/slides/slide1.xml')
                self.assertGreaterEqual(xml.count(b'<a:gradFill'),5)
                self.assertIn(b'426F63',xml.upper())

    @unittest.skipUnless(os.environ.get('PPTFLOW_OFFICE_CASES')=='1','Opt in to reference case export')
    def test_reference_revision(self):
        with tempfile.TemporaryDirectory() as td:
            project,folder,t,sid,invoke=offline_page(Path(td),51,slide_id='P06')
            from pptflow.agent.page_gallery import choose,Verdict
            from pptflow.agent.codex_tools import ContextInput
            self.assertTrue(t.context(ContextInput(slideId=sid))['designGuide']['examples'])
            title=t.pages[0]['title']
            one=dict(visualBlueprint='按预算分项核对',designChoice=dict(layout='custom',relation='allocation',reason='分项核对'),layoutPlan=dict(flow=[dict(role='标题',priority='primary',newIds=['subject'],box=[64,48,1152,88],contentIds=['title'])],compositionReason='标题先读'))
            bp=dict(readerQuestion='如何分配？',takeaway=title,dominantVisual='分项',evidencePlacement='原文',adjacentContrast='单页',pageMode='svg-native',headline=title,evidenceGrouping='金额紧邻用途',visualChoice='可编辑文字',assetPlan=dict(mainSource='editable',purpose='核算'),layoutPlan=one['layoutPlan'],designChoice=one['designChoice'])
            design=dict(rationale='逐项对照',visualStyle='editorial',palette={'background':'#FFFFFF','body':'#16354A','secondary':'#365568','accent':'#226890','risk':'#783333'},typography={'body':'Microsoft YaHei','heading':'Microsoft YaHei'},motif='留白',pages=[dict(slideId=sid,relationship='分项',visualBlueprint=one['visualBlueprint'],blueprint=bp)])
            invoke('ppt-art-director@36','ppt_save_design',design,1)
            from PIL import Image
            from pptflow.runtime import write_json,read_json
            image=t.folder/'images'/'local-demo'/'demo.png'
            image.parent.mkdir(parents=True,exist_ok=True)
            Image.new('RGB',(180,100),'#226890').save(image)
            write_json(image.parent/'asset.json',dict(assetId='local-demo',path=str(image),mime='image/png'))
            parts=[dict(kind='image',ref='local-demo',weight=2),dict(kind='icon',ref='tabler-outline/chart-bar')]
            def show(args,i):
             response=t.call('ppt_invoke_skill',dict(skillRef='ppt-art-director@36',tool='ppt_compose',arguments=args),str(i))
             self.assertEqual(sum(x['type']=='image' for x in response['content']),2)
             return [json.loads(x['text']) for x in response['content'][1:] if x['type']=='text']
            first=show(dict(concept=dict(caseId='6',parts=parts),contrast=dict(caseId='3',parts=parts,share=30)),2)
            self.assertEqual(len(first),2)
            self.assertEqual(first[0]['boundCopy'],first[1]['boundCopy'])
            self.assertEqual(first[0]['assets'],['local-demo'])
            self.assertNotEqual(first[0]['frames'],first[1]['frames'])
            next_views=show(dict(reviseFrom=first[0]['proofId'],issue='插图占地偏多，给长责任句让空间',adjust='space'),3)
            self.assertEqual(next_views[1]['proofId'],first[0]['proofId'])
            self.assertGreater(next_views[0]['frames']['evidence'][2],first[0]['frames']['evidence'][2])
            self.assertFalse(next_views[0]['revision']['newOverflow'])
            verdict=Verdict(proofId=next_views[0]['proofId'],firstRead=title,hierarchy='标题先读',materialFit='对照插图占地',tradeoff='给原文让出空间',residualRisk='离线验证')
            published=invoke('ppt-deliver@9','ppt_publish',verdict.model_dump(),4)
            self.assertTrue(published['visualSelection']['matchesPreview'])

    def test_reader_contract(self):
        from pptflow.agent.codex_tools import ContextInput
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),49,hybrid=True,slide_id='P01')
            self.assertEqual(tools.knowledge['revision'],2)
            compact=tools.context(ContextInput(slideId=sid))['designGuide']
            self.assertIn('cover',compact['adapterKeys'])
            self.assertNotIn('adapters',compact)
            full=tools.context(ContextInput(method='designGuide',slideId=sid))
            self.assertIn('cover',full['adapters'])
            self.assertIn('contentIds',json.dumps(tools.catalog()))

    def test_reader_relationships_and_capacity(self):
        from pptflow.agent.design_decision import guide,feedback,ContentPlan
        from pptflow.agent.reader_tasks import freeze
        book=freeze(dict(audience='采购组',purpose='会前阅读'))
        old=dict(title='不属于待决事项的历史预算分配',objective='回顾费用明细',visualSuggestion='待确认')
        self.assertEqual(guide(book,old,{})['relation'],'allocation')
        page=dict(title='方案比较',objective='比较成本并核对预算分配',
                  bullets=['甲：成本=上限12万元；周期=3周','乙：周期=4周；成本=10万元'])
        g=guide(book,page,{},detail=True)
        self.assertEqual(g['reader']['mode'],'reading')
        self.assertEqual(g['reader']['secondary'],'allocation')
        self.assertEqual(g['preserve'],['b1'])
        matrix=g['options'][0]
        self.assertEqual(matrix['layout'],'matrix')
        cells=matrix['fit']['slots']
        self.assertEqual([r['lines'] for r in cells if r['field']=='成本'][1:],[['上限12万元'],['10万元']])
        plan=ContentPlan(flow=[dict(role='数字',newIds=['n'],contentIds=['b1'],box=[70,70,60,40],
                                    priority='primary',typeRole='number')],compositionReason='先读上限')
        saved=feedback(book,page,{},dict(layoutPlan=plan.model_dump()))
        self.assertEqual(saved['capacity']['bindings'][0]['newIds'],['n'])
        self.assertTrue(saved['capacity']['warnings'])
        page['bullets'][1]='乙：周期=4周'
        self.assertNotIn('matrix',[o['layout'] for o in guide(book,page,{})['options']])
        from pptflow.agent.type_scale import inspect_svg
        svg='<svg><g id="n"><text font-size="17pt" font-family="Microsoft YaHei">可读</text></g></svg>'
        flow=dict(flow=[dict(newIds=['n'],box=[70,70,200,50],priority='support')])
        self.assertFalse(inspect_svg(svg,flow,book))
        self.assertTrue(inspect_svg(svg,flow,freeze({})))
        book['family']='Unavailable Designer Font'
        self.assertEqual(guide(book,page,{})['options'][0]['fit']['status'],'unknown')

    def test_frozen_design_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),48,hybrid=True,slide_id='P01')
            from pptflow.agent.codex_tools import ContextInput
            page=tools.context(ContextInput(slideId=sid))
            self.assertEqual(page['designGuide']['relation'],'cover')
            self.assertNotIn('cases',page['designGuide'])
            tools.knowledge['cases']['9']='frozen example'
            guide=tools.context(ContextInput(method='designGuide',slideId=sid,role='decision'))
            self.assertEqual(guide['cases']['9'],'frozen example')
            self.assertEqual({o['layout'] for o in guide['options']},{'columns','agenda'})
            self.assertIn('designChoice',json.dumps(tools.catalog()))

    def test_native_limits_and_wording(self):
        from pptflow.agent.design_decision import guide
        from pptflow.agent.design_knowledge import snapshot
        from pptflow.agent.type_scale import inspect_svg
        report=guide(snapshot(),dict(title='年度资金预算分配'),{'sourceSlide':6},detail=True)
        self.assertEqual(report['relation'],'allocation')
        self.assertFalse(any('zonesPercent' in r or 'fit' in r for r in report['options']))
        plan={'flow':[dict(newIds=['agenda'],box=[0,0,100,50])]}
        svg='<svg><g id="agenda"><text font-size="20" font-family="Microsoft YaHei">与启动安排</text></g></svg>'
        warnings=inspect_svg(svg,plan)[0]
        self.assertEqual(warnings['pt'],15)
        self.assertIn('短续行，按语义重组',warnings['risks'])


class VisualLayerTests(unittest.TestCase):
    def test_rule_stroke_at_region_boundary(self):
        from pptflow.agent.cover_preview import inset_rules
        svg='<svg><g data-pptx-bounds="76 94 690 116"><path d="M0 100 H88" stroke-width="4"/></g></svg>'
        fixed=inset_rules(svg)
        self.assertIn('M2 100 H88',fixed)
        self.assertEqual(fixed,inset_rules(fixed))

    def test_cover_brief_and_shared_anchor(self):
        from pptflow.agent.cover_preview import quieter,white_contrast
        from PIL import Image
        self.assertGreater(white_contrast(Image.new('RGB',(80,40),'navy')),4.5)
        self.assertLess(white_contrast(Image.new('RGB',(80,40),'ivory')),2)
        pair='<svg><g><image x="0" y="0" width="100" height="100"/><image x="25" y="50" width="50" height="50"/></g></svg>'
        hero,detail=E.fromstring(quieter(pair).encode())[0]
        self.assertEqual(float(hero.get('width')),80)
        self.assertEqual(*[float(node.get('y'))+float(node.get('height')) for node in (hero,detail)])
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,_,_=offline_page(Path(tmp),47,hybrid=True,slide_id='P01')
            self.assertTrue(tools.cover)
            self.assertNotIn('ppt_fill_template_page',tools.calls)
            self.assertIn('coverChoice',json.dumps(tools.catalog()))

    def test_cutout_and_cover(self):
        from PIL import Image,ImageDraw
        from pptflow.agent.visual_layers import isolate
        from pptflow.agent.template_adaptation import hybrid_background
        from pptflow.template_library import snapshot
        pack=snapshot('blue-gold-sail',selected_numbers={1})[0]
        self.assertEqual(hybrid_background(pack,cover=True)['sourceSlide'],1)
        image=Image.new('RGB',(128,128),'#00ff00')
        ImageDraw.Draw(image).rectangle([20,20,90,90],fill='gold')
        layer,method=isolate(image)
        self.assertEqual((method,layer.size,layer.getpixel((0,0))[3]),('green-key',(79,79),0))
        self.assertEqual(isolate(layer)[1],'native-alpha')
        self.assertEqual(isolate(Image.new('RGB',(80,80),'white'))[1],'opaque-review')


class ReachedImport(Exception):pass

def offline_page(base,revision,*,budget=False,hybrid=False,title_policy="verbatim",slide_id=None,picture=False,source_budget=False):
    project=base/'project';start_project(project);m=ROOT/'workflow/fixtures/appointments-demo'
    ingest_project(project,m/'青岚试点方案.txt','brief','明确标注的合成业务案例')
    if picture:
        from PIL import Image
        source=base/'fixture.png'
        Image.new('RGB',(300,200),'#467B94').save(source)
        ingest_project(project,source,'fixture','离线图文占位测试')
        from PIL import ImageDraw
        cutout=Image.new('RGBA',(156,340))
        ImageDraw.Draw(cutout).ellipse((22,10,142,328),fill='#D49B54')
        cutout.save(base/'cutout.png')
        middle=Image.new('RGBA',(256,144))
        ImageDraw.Draw(middle).polygon([(0,143),(148,5),(255,143)],fill='#487487')
        middle.save(base/'middle.png')
        ingest_project(project,base/'middle.png','middle','离线中景测试')
        ingest_project(project,base/'cutout.png','cutout','离线透明图层测试')
    case=read_json(m/'case.json');outline=case['outline'].copy()
    if budget or source_budget:ingest_project(project,m/'预算计划.csv','budget','拟议预算')
    pg=next(p for p in outline['pages'] if p['slideId']==slide_id) if slide_id else next(p for p in outline['pages'] if p['sourceIds']==(['budget','brief'] if budget else ['brief']))
    outline['pages']=[pg];sid=pg['slideId']
    write_json(project/'outlines/current.json',dict(revision=1,sourceFingerprint=source_fingerprint(read_json(project/'project.json')),outline=outline,updatedAt=datetime.now(timezone.utc).isoformat(),runId='offline',skills=['ppt-content-plan@2']))
    cfg=read_json(APP/'config/runtime.example.json');cfg.update(agentStateDir=str(base/'state'),python=sys.executable,node=shutil.which('node'),powershell=shutil.which('pwsh') or 'pwsh',fontFiles=['msyh.ttc'])
    no_model=ModelSession(dict(model='never-called',protocol='chat-completions',endpoint='https://fixture.invalid/v1/chat/completions',apiKeyEnv=''))
    bench=Workbench(project,cfg,None,no_model)
    req=GoalRequest(titlePolicy=title_policy,goal='制作封面' if hybrid and slide_id=='P01' else '展示待批预算和责任分工。' if budget else '将已冻结资料表达为一页可编辑的独立自由画布。',mode='create',route='hybrid' if hybrid else 'template-fill' if budget else 'svg-native',driver='codex',workflowRef='presentation@'+str(revision),outlineRevision=1,templateId='blue-gold-sail' if budget else 'auto',firstDraftOnly=True)
    with patch.object(bench,'_launch',side_effect=lambda job,lease:lease.close()):
        job=bench.submit('agent',sha256(project/'project.json'),req.model_dump_json().encode(),'','','','offline-region-test')
    meta,raw=bench.store.request(project,job['id']);folder=project/'ai-runs'/job['id']/'codex';spec=read_json(project/'project.json')
    tools=PptTools(ToolContext(bench,job,'codex',folder,GoalRequest.model_validate_json(raw),spec['brief'],spec,meta,None,lambda _:None))
    def invoke(ref,tool,arguments,i):
        x=tools.call('ppt_invoke_skill',dict(skillRef=ref,tool=tool,arguments=arguments),str(i))
        return json.loads(x['content'][0]['text'])['result']
    return project,folder,tools,sid,invoke

def exercise_space(base,revision,escaped,*,stop_at_import=True):
    project,folder,tools,sid,invoke=offline_page(base,revision)
    bp=dict(readerQuestion='这次试点需要决定什么？',takeaway='仍是拟议方案。',dominantVisual='核心条件和行动。',evidencePlacement='原大纲讲稿。',adjacentContrast='单页。',pageMode='svg-native',layoutRef=None)
    if revision==26:bp['layoutPlan']={'flow':[dict(role='待决事项',newIds=['story'],box=[40,70,350,130]),dict(role='行动',newIds=['action'],box=[675,400,340,155])]}
    design=dict(rationale='按待决事项与行动分开表达。',visualStyle='editorial',palette={'background':'#FFFFFF','body':'#16354A','secondary':'#365568','accent':'#226890','risk':'#783333'},typography={'body':'Microsoft YaHei','heading':'Microsoft YaHei'},motif='留白',pages=[dict(slideId=sid,relationship='待决事项和行动',visualBlueprint='两组对齐。',blueprint=bp)])
    dv='13' if revision==26 else '12';invoke('ppt-art-director@'+dv,'ppt_save_design',design,1)
    _,h=tools.blueprint(sid);x,y=(700,420) if escaped else (12,56)
    # Exact planned border; its visible stroke extends 0.6 logical px and is intentionally legal.
    border='' if escaped else '<rect x="0" y="0" width="350" height="130" fill="none" stroke="#7494A5" stroke-width="1.2"/>'
    svg=(f'<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720" lang="zh-CN"><rect width="1280" height="720" fill="#FFFFFF"/>'
        f'<g id="story" transform="translate(40 70)">{border}<text x="{x}" y="{y}" font-family="Microsoft YaHei" font-size="32" fill="#16354A">待决事项</text></g>'
        '<g id="action" transform="translate(675 400)"><g transform="translate(18 13)"><rect x="0" y="0" width="198" height="71" rx="4" fill="#C7D9E2"/>'
        '<text x="12" y="44" font-family="Microsoft YaHei" font-size="22" fill="#16354A">核验现有资料</text></g></g></svg>')
    invoke('ppt-upstream-author@'+dv,'ppt_write_page',dict(slideId=sid,blueprintRevision=h,designExplanation='原生可编辑的两组业务内容',svg=svg,nativeObjects=[]),2)
    out={'revision':revision,'escaped':escaped,'modelCalls':0,'folder':str(folder)}
    if stop_at_import:
        with patch.object(tools,'import_authored_output',side_effect=ReachedImport) as imported:
            try:invoke('ppt-deliver@6','ppt_publish',{},3)
            except ReachedImport:out.update(status='verified-before-real-import')
            except ValueError as err:out.update(status='blocked',error=str(err))
            out['importCalled']=imported.called
    else:
        try:out['published']=invoke('ppt-deliver@6','ppt_publish',{},3);out['status']='published'
        except ValueError as err:out.update(status='blocked',error=str(err))
    proof=folder/'authoring/validation/layout-flow-bounds.json'
    if proof.is_file():out['geometry']=read_json(proof)
    out['storedPublication']=(folder/'published.json').is_file();out['project']=str(project)
    return out

class NativeHierarchyTests(unittest.TestCase):
    def prepare_budget(self,temp):
        project,folder,tools,sid,invoke=offline_page(Path(temp),31,budget=True)
        sel=tools.ctx.metadata['layoutSelections'][sid]
        frame=sel['nativeContentBinding']
        self.assertEqual(sel['hierarchyVersion'],1)
        flow=[dict(role='待决预算',priority='primary',sourceIds=[7]),
              dict(role='分配',priority='support',sourceIds=[frame['shapeId']]),
              dict(role='范围',priority='qualification',sourceIds=[85,86])]
        copy=[('中心负责人','批准预算上限'),('信息化负责人','负责系统适配'),
              ('运营主管与信息化负责人','试点第1至2周统一字段、\n明确交接责任并完成培训')]
        from pptflow.agent.layout_plan import text_pairs
        pairs=text_pairs(sel)
        self.assertEqual(len(pairs),len(copy))
        for pair,(who,what) in zip(pairs,copy):
            ids=[pair['heading'],pair['detail']]
            flow.append(dict(role=who,priority='support',sourceIds=ids,arrange='auto',
                             wording=[dict(shapeId=i,text=t) for i,t in zip(ids,(who,what))]))
        bp=dict(readerQuestion='需要批准什么，谁来落实？',takeaway='提请批准试点预算上限36万元',dominantVisual='预算决策',
                evidencePlacement='预算计划',adjacentContrast='单页',pageMode='template',layoutRef=sel['sourceSlide'],
                layoutPlan=dict(flow=flow,compositionReason='用原生表核对分配，按责任主体查找动作。'))
        design=dict(rationale='按决定、分配与责任组织。',visualStyle='business',
                    palette={'background':'#FFFFFF','body':'#16354A','secondary':'#365568','accent':'#226890','risk':'#783333'},
                    typography={'body':'Microsoft YaHei','heading':'Microsoft YaHei'},motif='蓝金',
                    pages=[dict(slideId=sid,relationship='分配与分工',visualBlueprint='表格下按人分组',blueprint=bp)])
        self.assertEqual(sel['titleFrame']['shapeId'],7)
        self.assertEqual(sel['regionPairs'],pairs)
        for role,dest in zip(flow[-3:],pairs[1:]+pairs[:1]):
            role['destinationGroup']=dest['groupId']
        pairs=pairs[1:]+pairs[:1]
        flow[0]['wording']=[dict(shapeId=7,text='提请批准试点预算上限36万元')]
        flow[2]['wording']=[dict(shapeId=85,text='非报价或实际支出\n材料未提供分项测算依据'),dict(shapeId=86,text='拟议分配')]
        flow[2]['sourceIds'].append(84)
        flow[2]['wording'].append(dict(shapeId=84,text=''))
        estimate=invoke('ppt-art-director@18','ppt_save_design',design,1)
        self.assertEqual(len(estimate['fontEstimates'][sid]),len(copy))
        saved,rev=tools.blueprint(sid)
        moves=saved['blueprint']['layoutPlan']['moves']
        self.assertEqual(len(moves),6)
        from pptflow.agent.layout_plan import merge_wording
        from pptflow.agent.codex_tools import MatchedTemplatePage
        conflict=MatchedTemplatePage(slideId=sid,sourceSlide=sel['sourceSlide'],explanation='冲突输入',
                                     texts=[dict(shapeId=pairs[0]['heading'],text='改回泛化标题')])
        with self.assertRaisesRegex(ValueError,'与设计定稿不符'):
            merge_wording(saved['blueprint']['layoutPlan'],sel,conflict)
        author='ppt-upstream-author@18'
        data=invoke(author,'ppt_map_data',dict(datasets=[dict(sourceId='budget',unit='预算万元',firstDataRow=2,lastDataRow=5,categoryColumn=1,valueColumns=[2])]),2)
        self.assertEqual(data['datasets'][0]['unit'],'万元')
        x,y,w,h=frame['frameBox']
        table=dict(id='budgetTable',kind='table',box=dict(x=x,y=y,w=w,h=h),dataRef=data['datasets'][0]['datasetId'],
                   tableHeaders=['预算项目','拟议金额（万元）'],tableTotal=True,fill='#0B5CA2')
        svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720" lang="zh-CN" font-family="Microsoft YaHei"><g data-workbench-object="budgetTable" data-pptx-bounds="{x} {y} {w} {h}"/></svg>'
        labels={7:'提请批准试点预算上限36万元',85:'非报价或实际支出\n材料未提供分项测算依据',86:'拟议分配'}
        texts=[dict(shapeId=r['shapeId'],text=labels.get(r['shapeId'],'')) for r in sel['foregroundText'] if r['role'] not in ('support-heading','support-copy')]
        args=dict(slideId=sid,blueprintRevision=rev,sourceSlide=sel['sourceSlide'],texts=texts,explanation='按责任人分组',nativeObjects=[table],svg=svg)
        invoke(author,'ppt_fill_template_page',args,3)
        return tools,invoke,pairs,copy

    def test_budget_handoff_and_native_layout(self):
        from pptx import Presentation
        from pptx.enum.text import MSO_ANCHOR
        with tempfile.TemporaryDirectory(dir=ROOT/'tmp') as temp:
            tools,invoke,pairs,copy=self.prepare_budget(Path(temp))
            with patch.object(tools,'import_authored_output',side_effect=ReachedImport):
                with self.assertRaises(ReachedImport):invoke('ppt-deliver@8','ppt_publish',{},4)
            slide=Presentation(tools.folder/'original-adaptation/adapted.pptx').slides[0]
            title=next(s for g in slide.shapes if g.shape_id==10 for s in g.shapes if s.shape_id==7)
            self.assertAlmostEqual(title.height.pt,60,places=2)
            self.assertEqual(len([s for s in slide.shapes if s.has_table]),1)
            starts=set()
            heights=set()
            for pair,(who,what) in zip(pairs,copy):
                group=next(s for s in slide.shapes if s.shape_id==pair['groupId'])
                shapes={s.shape_id:s for s in group.shapes}
                head,detail=shapes[pair['heading']],shapes[pair['detail']]
                self.assertEqual((head.text,detail.text),(who,what))
                self.assertEqual(head.width,detail.width)
                self.assertEqual(head.text_frame.paragraphs[0].runs[0].font.size.pt,17)
                starts.add((head.top,detail.top))
                heights.add(detail.height)
                self.assertEqual(detail.text_frame.vertical_anchor,MSO_ANCHOR.TOP)
                self.assertEqual(str(detail.text_frame.paragraphs[0].runs[0].font.color.rgb),'293F55')
                self.assertLess(head.top+head.height,detail.top)
                self.assertLess(detail.top-head.top-head.height,head.height)

            self.assertEqual(len(starts),1)
            self.assertGreater(len(heights),1)

class ConvertedFreeLayoutTests(unittest.TestCase):
    def test_single_page_briefing_preserves_source_blocks(self):
        from pptflow.agent.codex_tools import ContextInput
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),41,budget=True,title_policy='semantic',slide_id='P08')
            if not tools.ctx.metadata.get('componentLibrary'):self.skipTest('Private donor not installed')
            brief=tools.context(ContextInput(method='briefing'))
            self.assertEqual(brief['deferred'],[])
            self.assertEqual(brief['page'],tools.context(ContextInput(slideId=sid,includeNotes=True)))
            self.assertEqual({x['sourceId'] for x in brief['sources']},{'brief','budget'})
            for x in brief['sources']:
                self.assertEqual(x,tools.context(ContextInput(sourceId=x['sourceId'])))
            self.assertFalse(tools.context(ContextInput(method='savedDesign'))['savedDesign'])

    def test_mixed_donors_and_budget_evidence(self):
        import zipfile
        from pptflow.agent.component_preview import sample
        from pptflow.agent.proof_review import PanelView
        from pptflow.agent.native_template import NS
        from pptflow.agent.evidence_panel import allocation
        self.assertIsNone(allocation(dict(rows=[['项目','预算万元'],['甲','2'],['乙','3'],['丙','1'],['合计','6']])))
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),45,budget=True,title_policy='semantic',slide_id='P08')
            lib=tools.ctx.metadata.get('componentLibrary')
            if not lib:self.skipTest('Private donor not installed')
            sel=tools.ctx.metadata['layoutSelections'][sid]
            panel=sel['budgetPanel']
            self.assertEqual((panel['sourceId'],panel['total']),('budget','36'))
            draft=dict(headline='申请试点',status='尚待批准',labels=['范围','总额','启动'],
                       bodies=['仅两站','总计36万元','拟于3月1日启动'],risk='风险：严重隐私事件暂停',
                       evaluation='评估：拟议目标≥90%；第11至12周出具报告')
            view=PanelView(sourceSlide=6,slideId=sid,componentId='green-rows',draft=draft,compare='layouts')
            def actual(t,v):
                path=Path(tmp)/(v.layout+'.pptx')
                plan=sample(t.pack,sel,lib,v,path)
                with zipfile.ZipFile(path) as z:
                    doc=E.fromstring(z.read('ppt/slides/slide6.xml'))
                if v.layout!='bands':
                    self.assertEqual(plan['evidence'],panel)
                    self.assertEqual(plan['plateSource']['slide'],4)
                    text=''.join(doc.xpath('//a:t/text()',namespaces=NS))
                    for item in panel['items']:
                        self.assertIn(item['label'],text)
                        self.assertIn(item['amount'],text)
                    ids=doc.xpath('//p:cNvPr/@id',namespaces=NS)
                    self.assertEqual(len(set(ids)),len(ids))
                return dict(layout=v.layout)
            with patch('pptflow.agent.component_preview.render',side_effect=actual):
                result=tools.template_view(view)
                self.assertEqual(result['failures'],[])
                self.assertEqual([v['layout'] for v in result['views']],['ledger','ribbon','bands'])
                view.draft.bodies[1]='总计35万元'
                result=tools.template_view(view)
                self.assertEqual(result['views'],[dict(layout='bands')])
                self.assertEqual(len(result['failures']),2)

    def test_regroup_decision_proofs(self):
        from pptflow.agent.component_preview import sample
        from pptflow.agent.proof_review import DirectionView, FlexiblePlan
        from pptflow.agent.native_template import NS
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),44,budget=True,title_policy='semantic',slide_id='P08')
            lib=tools.ctx.metadata.get('componentLibrary')
            if not lib:self.skipTest('Private donor not installed')
            sel=tools.ctx.metadata['layoutSelections'][sid]
            draft=dict(headline='请批准试点',status='尚未批准',labels=['范围','预算','启动'],
                       bodies=['仅两站试行12周','总额不超过36万元','拟于2027年3月1日启动；由运营主管与信息化负责人共同准备'],
                       risk='暂停：严重隐私事件暂停并人工复核；未达目标不直接扩点',
                       evaluation='期末评估：9月履约率约87%，拟议目标≥90%；处理时长中位数≤24小时')
            view=DirectionView(sourceSlide=6,slideId=sid,componentId='green-rows',draft=draft,compare='layouts')
            def actual(t,v):
                path=Path(tmp)/(v.layout+'.pptx')
                plan=sample(t.pack,sel,lib,v,path)
                with zipfile.ZipFile(path) as z:
                    doc=E.fromstring(z.read('ppt/slides/slide6.xml'))
                text=''.join(doc.xpath('//a:t/text()',namespaces=NS))
                self.assertIn(draft['evaluation'],text)
                return dict(layout=v.layout,plan=plan)
            with patch('pptflow.agent.component_preview.render',side_effect=actual):
                result=tools.template_view(view)
            self.assertEqual(result['failures'],[])
            self.assertEqual([v['layout'] for v in result['views']],['bands','focus','evidence'])
            _,focus,evidence=[v['plan'] for v in result['views']]
            a,b,c=focus['items']
            self.assertEqual(a['alignPt'],b['alignPt'])
            self.assertLess(a['xPt']+a['spanPt'],b['xPt'])
            self.assertTrue(c['inline'])
            x,_,w,_=evidence['conditionFramePt']
            self.assertTrue(all(i['xPt']>x+w for i in evidence['items']))
            self.assertIn('focus',str(FlexiblePlan.model_json_schema()))

    def test_first_proof_budget_and_incremental_brief(self):
        from pptflow.agent.component_preview import sample
        from pptflow.agent.proof_review import CompareView
        from pptflow.agent.codex_tools import IncrementalContext
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),43,budget=True,title_policy='semantic',slide_id='P08')
            lib=tools.ctx.metadata.get('componentLibrary')
            if not lib:self.skipTest('Private donor not installed')
            sel=tools.ctx.metadata['layoutSelections'][sid]
            self.assertTrue(sel['spaceBudget'])
            initial=IncrementalContext(method='briefing',slideId=sid)
            import json
            response=tools.call('ppt_context',initial.model_dump(exclude_defaults=True),'brief')
            self.assertEqual(sum(e['type']=='image' for e in response['content']),1+len(sel['componentCandidates']))
            brief=json.loads(response['content'][0]['text'])
            page=brief['page']
            query=IncrementalContext(slideId=sid)
            self.assertEqual(tools.context_delta(query,page)['delta'],{})
            new=dict(page,blueprintRevision='changed')
            self.assertEqual(tools.context_delta(query,new)['delta'],{'blueprintRevision':'changed'})
            self.assertEqual(tools.context_delta(query,page)['removed'],['blueprintRevision'])
            self.assertEqual(tools.context_delta(IncrementalContext(slideId=sid,full=True),page),page)
            draft=dict(headline='提请批准两站试点',status='尚未批准',labels=['范围','预算','启动'],
                       bodies=['仅两站','总额不超过36万元','拟于2027年3月1日启动'],
                       risk='风险：严重隐私事件立即暂停并人工复核；不直接扩点',
                       evaluation='评估：拟议履约率≥90%；处理时长中位数≤24小时')
            def proof():
                view=CompareView(slideId=sid,sourceSlide=6,layout='bands',componentId='green-rows',draft=draft)
                return sample(tools.pack,sel,lib,view,Path(tmp)/'initial.pptx')
            plan=proof()
            self.assertGreater(plan['spaceBudget']['extraPt'],0)
            self.assertEqual(plan['items'][1]['emphasis'],['不超过36万元'])
            self.assertIn('立即暂停',plan['boundary'][1]['emphasis'])
            self.assertIn('≥90%',plan['boundary'][2]['emphasis'])
            draft['headline']='两站合计上限36万元'
            self.assertEqual(proof()['items'][1]['emphasis'],[])

    def test_density_and_batch_views(self):
        import zipfile
        from pptflow.agent.component_preview import sample
        from pptflow.agent.proof_review import CompareView
        from pptflow.agent.native_template import NS
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),42,budget=True,title_policy='semantic',slide_id='P08')
            lib=tools.ctx.metadata.get('componentLibrary')
            if not lib:self.skipTest('Private donor not installed')
            sel=tools.ctx.metadata['layoutSelections'][sid]
            view=CompareView(slideId=sid,sourceSlide=6,compare='gallery')
            gallery=tools.template_view(view)['views']
            self.assertEqual(len(gallery),1+len(sel['componentCandidates']))
            draft=dict(headline='提请批准两站试点',status='尚未批准',labels=['预算','范围','启动'],
                       bodies=['总额不超过36万元','两站试行12周','拟于2027年3月1日启动'],
                       risk='暂停：严重隐私事件暂停',
                       evaluation='评估：第11至12周形成报告；拟议目标为预约履约率≥90%、处理时长中位数≤24小时，再决定调整、扩展或停止。')
            args=dict(sourceSlide=6,slideId=sid,componentId='green-rows',draft=draft)
            with patch('pptflow.agent.component_preview.render',side_effect=lambda t,v:dict(layout=v.layout)):
                views=tools.template_view(CompareView(**args,compare='layouts'))['views']
                self.assertEqual([v['layout'] for v in views],['rail','bands'])
            path=Path(tmp)/'density.pptx'
            revised=CompareView(**args,layout='bands',reviseFrom='0123456789ab',issue='拉开主次')
            plan=sample(tools.pack,sel,lib,revised,path)
            left,right=plan['boundary'][1:]
            self.assertGreater(right['boxPt'][2],left['boxPt'][2])
            self.assertEqual(''.join(right['lines']),draft['evaluation'])
            with zipfile.ZipFile(path) as z:
                doc=E.fromstring(z.read('ppt/slides/slide6.xml'))
            for key,bold in [('不超过36万元','1'),('≥90%','0')]:
                self.assertEqual(doc.xpath('//a:r[a:t=$key]/a:rPr/@b',key=key,namespaces=NS),[bold])

    def test_review_link_and_revised_native_runs(self):
        import zipfile
        from hashlib import sha256
        from pptflow.agent.proof_review import ReviewView, revision, selected, KEY
        from pptflow.agent.component_preview import sample
        from pptflow.agent.native_template import NS
        self.assertEqual(KEY.search('第1至2周').group(),'第1至2周')
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),40,budget=True,title_policy='semantic',slide_id='P08')
            lib=tools.ctx.metadata.get('componentLibrary')
            if not lib:self.skipTest('Private donor not installed')
            sel=tools.ctx.metadata['layoutSelections'][sid]
            self.assertEqual(sel['componentFitVersion'],4)
            choices=next(x for x in tools.catalog() if x['name']=='ppt_invoke_skill')['inputSchema']['oneOf']
            pairs={(skill,c['properties']['tool']['const']) for c in choices for skill in c['properties']['skillRef']['enum']}
            expected={(f"{s['skillId']}@{s['revision']}",t) for s in tools.ctx.metadata['skillBundle']['skills']
                      for t in s['mcpTools'] if t in tools.calls and t!='ppt_invoke_skill'}
            self.assertEqual(pairs,expected)
            draft=dict(headline='提请批准两站试点及合计预算上限',labels=['范围','预算','启动'],
                       bodies=['仅两站','总额不超过36万元','拟于2027年3月1日启动'],status='尚未批准',
                       risk='暂停：严重隐私事件暂停并人工复核',
                       evaluation='评估：第11至12周核对履约率≥90%、处理时长中位数≤24小时')
            key='0123456789ab'
            path=tools.folder/'component-proofs'/key
            (path/'render').mkdir(parents=True)
            (path/'render/slide-001.png').write_bytes(b'stub')
            args=dict(sourceSlide=6,slideId=sid,componentId='green-rows',layout='bands',spacing='balanced')
            write_json(path/'proof.json',dict(**args,draft=draft,proofId=key,sha256=sha256(b'stub').hexdigest()))
            view=ReviewView(**args,reviseFrom=key,issue='突出评估数字')
            revised,prior=revision(tools.folder,view)
            self.assertEqual(revised.draft.model_dump(),draft)
            with self.assertRaises(ValueError):
                selected(tools.folder,sid,dict(args,proofId=key,layout='rail'))
            plan=sample(tools.pack,sel,lib,revised,path/'check.pptx')
            self.assertIn('≤24小时',plan['boundary'][2]['emphasis'])
            with zipfile.ZipFile(path/'check.pptx') as z:
                doc=E.fromstring(z.read('ppt/slides/slide6.xml'))
            self.assertEqual(doc.xpath('//a:r[a:t="≥90%"]/a:rPr/@b',namespaces=NS),['1'])
            (path/'render/slide-001.png').write_bytes(b'changed')
            with self.assertRaises(ValueError):revision(tools.folder,view)

    def test_whole_page_proofs_share_copy_and_keep_thresholds(self):
        from pptflow.agent.codex_tools import ContextInput
        from pptflow.agent.component_preview import sample, CompositionView, receipt
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),39,budget=True,title_policy='semantic',slide_id='P08')
            lib=tools.ctx.metadata.get('componentLibrary')
            if not lib:self.skipTest('Private donor not installed')
            sel=tools.ctx.metadata['layoutSelections'][sid]
            self.assertEqual(sel['componentFitVersion'],3)
            self.assertNotIn('ruleSources',tools.context(ContextInput())['executionRoute'])
            self.assertIn('layoutSelection',tools.context(ContextInput(slideId=sid,includeNotes=True)))
            draft=dict(headline='提请批准两站试点及合计预算上限',labels=['范围','预算','启动'],
                       bodies=['仅两站','总额不超过36万元','拟于2027年3月1日启动'],status='尚未批准',
                       risk='暂停：出现严重隐私事件即暂停并人工复核',
                       evaluation='评估：第11—12周核对履约率≥90%、处理时长中位数≤24小时的拟议目标')
            results=[]
            for layout in ('rail','bands'):
                view=CompositionView(sourceSlide=6,slideId=sid,componentId='green-rows',layout=layout,draft=draft)
                plan=sample(tools.pack,sel,lib,view,Path(tmp)/(layout+'.pptx'))
                lines=plan['boundary'][2]['lines']
                self.assertIn('中位数≤24小时','|'.join(lines))
                self.assertEqual(''.join(lines),draft['evaluation'])
                results.append(plan['bodyWidthPt'])
            self.assertLess(*results)
            self.assertNotEqual(receipt(Path(tmp),sid,'green-rows','balanced','bands'),
                                receipt(Path(tmp),sid,'green-rows','balanced','rail'))

    def test_component_proof_uses_actual_title_and_promotes_status(self):
        import zipfile
        from pptflow.agent.component_preview import sample, ProofView
        from pptflow.agent.native_template import NS
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),38,budget=True,title_policy='semantic',slide_id='P08')
            sel=tools.ctx.metadata['layoutSelections'][sid]
            lib=tools.ctx.metadata.get('componentLibrary')
            if not lib:self.skipTest('Private donor not installed')
            self.assertEqual(sel['componentFitVersion'],2)
            draft=dict(headline='提请批准两站试点、36万元上限及启动安排',labels=['范围','预算','启动'],
                       bodies=['仅两站','不超过36万元','拟于2027年3月1日启动'],status='尚未批准',
                       risk='暂停：人工复核',evaluation='评估：另行决定')
            path=Path(tmp)/'proof.pptx'
            view=ProofView(sourceSlide=6,slideId=sid,componentId='green-rows',spacing='compact',draft=draft)
            plan=sample(tools.pack,sel,lib,view,path)
            self.assertLess(plan['numberPt'],64)
            self.assertLess(plan['headingWidthPt'],156)
            with zipfile.ZipFile(path) as z:
                root=E.fromstring(z.read('ppt/slides/slide6.xml'))
            title=root.xpath('//p:sp[p:nvSpPr/p:cNvPr/@id="7"]/p:spPr/a:xfrm/a:ext',namespaces=NS)[0]
            self.assertEqual(int(title.get('cx')),760*12700)
            status=root.xpath('//p:spTree/p:sp[.//a:t="尚未批准"]/p:spPr/a:xfrm/a:off',namespaces=NS)[0]
            self.assertLess(int(status.get('y')),plan['items'][0]['topPt']*12700)
            self.assertEqual(len(root.xpath('//a:t[text()="暂停："]',namespaces=NS)),1)

    def test_adaptive_preflight_and_final_copy(self):
        from pptflow.agent.component_fit import fit
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),37,budget=True,title_policy='semantic',slide_id='P08')
            sel=tools.ctx.metadata['layoutSelections'][sid]
            if not sel.get('componentCandidates'):self.skipTest('Private donor not installed')
            self.assertEqual(sel['componentFitVersion'],1)
            for option in sel['componentCandidates']:
                self.assertEqual(len(option['preflight']['items']),3)
        body='拟于2027年3月1日启动；第1至2周由运营主管与信息化负责人统一字段、交接责任并完成培训'
        pairs=[('范围','两站试点'),('预算','总额上限'),('启动准备职责',body)]
        for key in ('green-rows','green-cards'):
            result=fit(key,pairs)
            first,_,last=result['items']
            self.assertEqual(''.join(last['lines']),body)
            self.assertTrue(all(any(term in line for line in last['lines']) for term in ('负责人','字段')))
            self.assertLessEqual(last['maxLinePt'],result['bodyWidthPt'])
            if key=='green-rows':
                self.assertGreater(last['heightPt'],first['heightPt'])
                self.assertTrue(last['lines'][0].endswith('；'))

    def test_component_preview_and_native_transfer(self):
        import base64,io,zipfile
        from pptflow.agent.components import CandidatePlan,validate_choice,transplant,preview
        from pptflow.agent.native_template import NS
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),36,budget=True,title_policy='semantic',slide_id='P08')
            selected=tools.ctx.metadata['layoutSelections'][sid]
            lib=tools.ctx.metadata.get('componentLibrary',{})
            if not lib:self.skipTest('Private green-gold source not installed')
            self.assertEqual([x['sourceSlide'] for x in selected['componentCandidates']],[12,4])
            with zipfile.ZipFile(io.BytesIO(base64.b64decode(tools.pack['nativePptxData']))) as z:
                xml=z.read('ppt/slides/slide6.xml')
            for key,source in lib.items():
                plan=CandidatePlan(componentId=key,mainSource='native',purpose='三项并列')
                with self.assertRaisesRegex(ValueError,'预览'):validate_choice(plan,selected,tools.folder)
                preview(tools.folder,lib,key)
                validate_choice(plan,selected,tools.folder)
                page=dict(sourceSlide=6,layoutSelection=selected,assetPlan=plan.model_dump())
                root=E.fromstring(xml)
                timing=E.tostring(root.find('p:timing',NS))
                with self.assertRaisesRegex(ValueError,'来源'):transplant(root,page,'AA==')
                record=transplant(root,page,source['xml'])
                self.assertEqual([g['targetGroup'] for g in record['groups']],[2,21,38])
                ids=root.xpath('//p:cNvPr/@id',namespaces=NS)
                self.assertEqual(len(set(ids)),len(ids))
                self.assertEqual(E.tostring(root.find('p:timing',NS)),timing)
                self.assertEqual(len(root.xpath('//p:grpSp/p:grpSp',namespaces=NS)),3)

    def test_native_text_fit_is_frozen_separately(self):
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),35,budget=True,title_policy='semantic',slide_id='P08')
            self.assertEqual(tools.ctx.metadata['layoutSelections'][sid]['decisionTextFit'],1)

    def test_native_artwork_preserves_groups_and_rejects_unlisted_keys(self):
        from pptflow.agent.native_art import apply,choices,AssetPlan
        from pptflow.agent.native_template import NS
        import base64,io,zipfile
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),34,budget=True,title_policy='semantic',slide_id='P08')
            self.assertNotIn('decisionTextFit',tools.ctx.metadata['layoutSelections'][sid])
            spec=tools.ctx.metadata['layoutSelections'][sid]['nativeArtwork']
            plan=AssetPlan(mainSource='native',purpose='保留原生组合',optionalArtwork=[
                dict(key='bulbs',action='hide',reason='避免引起误读'),
                dict(key='accents',action='keep',reason='统一栏底')])
            with zipfile.ZipFile(io.BytesIO(base64.b64decode(tools.pack['nativePptxData']))) as z:
                root=E.fromstring(z.read('ppt/slides/slide6.xml'))
            before=E.tostring(root.find('p:timing',NS))
            result=apply(root,spec,choices(plan,spec))
            self.assertEqual(len(result),12)
            self.assertEqual([e.get('id') for e in root.xpath('//p:cNvPr[@hidden="1"]',namespaces=NS)],['17','28','57'])
            self.assertEqual(E.tostring(root.find('p:timing',NS)),before)
            plan.optionalArtwork[0].key='cards'
            with self.assertRaisesRegex(ValueError,'optionalArtwork'):choices(plan,spec)

    def test_editorial_permission_and_original_notes(self):
        from types import SimpleNamespace
        from pptflow.agent.foreground import EditorialDirection
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),33,budget=True,hybrid=True)
            self.assertIs(tools.calls['ppt_save_design'][0],EditorialDirection)
            bp=SimpleNamespace(pageMode='svg-native',headline='提请批准预算上限')
            with self.assertRaisesRegex(ValueError,'已锁定标题'):
                tools.design(SimpleNamespace(pages=[SimpleNamespace(slideId=sid,blueprint=bp)]))
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),33,budget=True,hybrid=True,title_policy='semantic')
            with patch.object(tools,'blueprint',return_value=({'blueprint':{'headline':bp.headline}},'rev')):
                notes=tools.page_notes(1,SimpleNamespace(speakerNotesAppend='补充内容'))
                self.assertIn(tools.pages[0]['title'],notes)
                self.assertIn('补充内容',notes)
                title=tools.pages[0]['title']
                notes=tools.page_notes(1,SimpleNamespace(speakerNotesAppend='本页原题：'+title+'。补充内容'))
                self.assertEqual(notes.count(title),1)

    def test_converted_title_and_flat_divider_stay_on_locked_edges(self):
        from pptflow.agent.upstream_studio import export_native
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            _,_,tools,_,_=offline_page(base,32,budget=True,hybrid=True)
            (base/'svg_output').mkdir()
            (base/'notes').mkdir()
            (base/'notes/001.md').write_text('单页预算',encoding='utf-8')
            (base/'svg_output/001.svg').write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">'
                '<g id="title" transform="translate(66 16)"><text x="0" y="43" font-size="38" font-family="Microsoft YaHei" fill="#FFFFFF">拟议预算上限36万元</text></g>'
                '<g id="rule" transform="translate(770 185)"><line x1="0" x2="444" y1="48" y2="48" stroke="#C9AD69" stroke-width="3"/></g></svg>',encoding='utf-8')
            req={'001.svg':dict(slideId='P06',canvas=[1280,720],regions={'title':[66,16,1148,58],'rule':[770,185,444,414]})}
            export_native(base,tools.ctx.metadata['config'],native=True,local_font_metrics=True,anchor_text=True,layout_regions=req)
            title,rule=read_json(base/'validation/layout-flow-bounds.json')['regions']
            self.assertEqual(title['actualBox'][0],66)
            self.assertEqual(rule['actualBox'],[770,231.5,444,3])

    def test_fractional_title_frame(self):
        from pptflow.agent.upstream_studio import export_native
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            _,_,tools,_,_=offline_page(base,32,budget=True,hybrid=True)
            (base/'svg_output').mkdir()
            (base/'notes').mkdir()
            (base/'notes/001.md').write_text('单页预算',encoding='utf-8')
            (base/'svg_output/001.svg').write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720">'
                '<g id="title" transform="translate(48 14)"><text x="0" y="46" font-size="42.67" font-family="阿里巴巴普惠体 R" fill="#FFFFFF">提请批准拟议预算上限</text></g>'
                '<g id="rule" transform="translate(770 185)"><line x1="0" x2="444" y1="48" y2="48" stroke="#C9AD69" stroke-width="3"/></g></svg>',encoding='utf-8')
            req={'001.svg':dict(slideId='P06',canvas=[1280,720],regions={'title':[48,14,1184,64],'rule':[770,185,444,414]})}
            export_native(base,tools.ctx.metadata['config'],native=True,local_font_metrics=True,anchor_text=True,precise_frames=True,layout_regions=req)
            title,rule=read_json(base/'validation/layout-flow-bounds.json')['regions']
            self.assertLessEqual(sum(title['actualBox'][1::2]),78)
            self.assertEqual(rule['actualBox'],[770,231.5,444,3])

    def test_hybrid_freezes_layout_without_template_slots(self):
        from pptflow.agent.template_adaptation import validate_hybrid_foreground
        with tempfile.TemporaryDirectory() as tmp:
            _,_,tools,sid,_=offline_page(Path(tmp),32,budget=True,hybrid=True)
            selection=tools.ctx.metadata['layoutSelections'][sid]
            self.assertIsNone(selection['sourceSlide'])
            spec=selection['hybridBackground']
            self.assertEqual(spec['sourceSlide'],9)
            with self.assertRaisesRegex(ValueError,'覆盖'):
                validate_hybrid_foreground('<svg><rect width="100%" height="720" fill="white"/></svg>',spec)
            validate_hybrid_foreground('<svg><text>拟议预算</text></svg>',spec)


    def run_case(self,rev,out):
        with tempfile.TemporaryDirectory(dir=ROOT/'tmp') as temp:return exercise_space(Path(temp),rev,out)
    def test_actual_design_write_publish_rejects_escape_before_import(self):
        r=self.run_case(26,True);self.assertFalse(r['importCalled']);self.assertFalse(r['storedPublication'])
        self.assertIn('LAYOUT_REGION',r['error']);self.assertEqual(r['geometry']['status'],'blocked')
        rec=r['geometry']['regions'][0];self.assertEqual(rec['groupId'],'story');self.assertTrue(rec['outsideShapeIds']);self.assertGreater(rec['actualBox'][0],600)
    def test_valid_named_groups_full_native_and_nested_transforms_reach_import(self):
        r=self.run_case(26,False);self.assertTrue(r['importCalled'],r);self.assertEqual(r['geometry']['status'],'passed')
        self.assertEqual([row['groupId'] for row in r['geometry']['regions']],['story','action'])
        first=r['geometry']['regions'][0]
        self.assertAlmostEqual(first['actualBox'][0],40,delta=1);self.assertAlmostEqual(first['actualBox'][2],350,delta=2)
        self.assertEqual(r['geometry']['regions'][1]['visibleLeafCount'],2)
    def test_historical_explicit_svg_still_uses_frozen_contract(self):
        r=self.run_case(25,True);self.assertTrue(r['importCalled'],r);self.assertNotIn('geometry',r)
    def test_real_group_transform_handles_rotation_flip_and_different_child_scale(self):
        # DrawML positions in arbitrary EMU. +90 degrees about group centre, horizontal flip and 2x child scale.
        from pptflow.agent.native_template import NS
        root=E.fromstring(f'<p:grpSp xmlns:p="{NS["p"]}" xmlns:a="{NS["a"]}"><p:nvGrpSpPr><p:cNvPr id="20"/></p:nvGrpSpPr><p:grpSpPr><a:xfrm rot="5400000" flipH="1"><a:off x="100" y="100"/><a:ext cx="100" cy="100"/><a:chOff x="10" y="20"/><a:chExt cx="50" cy="50"/></a:xfrm></p:grpSpPr><p:sp><p:nvSpPr><p:cNvPr id="31"/></p:nvSpPr><p:spPr><a:xfrm><a:off x="10" y="20"/><a:ext cx="10" cy="20"/></a:xfrm></p:spPr></p:sp></p:grpSp>')
        ident,bounds=_native_ink(root,IDENTITY)[0];self.assertEqual(ident,31);self.assertEqual(tuple(round(v,4) for v in bounds),(160,180,200,200))
