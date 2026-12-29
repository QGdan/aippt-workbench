"""本地核对整稿归组、精确原页、可替换权限边界与封存字段同步。"""
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest


from pptflow import resource_library as api
from pptflow.resource_labels import FAMILY_FIELDS, PAGE_FIELDS, refresh

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'workflow'))
from library_database import SCHEMA
from library_assets import source_category
from library_dedup import group, choose, quality
from library_reexports import page_error, qualifies
from pptflow.resource_labels import page_flags, asset_quality


class ContentMatching(unittest.TestCase):
    def test_similar_exports_require_a_direct_match_to_the_winner(self):
        import numpy as np
        base = np.full((40,100,3),230,dtype=np.uint8)
        other = base.copy()
        other[:,0] = 0
        self.assertTrue(qualifies([page_error(base,other)]))
        self.assertFalse(qualifies([0]*50+[.2]))  # One different page cannot hide in a long deck.
        self.assertFalse(qualifies([.011]*4))
        decks = {k:dict(rid=k,count=1,pages=[(672,378,k)],visual_digest=k) for k in 'abc'}
        with tempfile.TemporaryDirectory() as empty:
            winners,meta = group(decks,2,Path(empty)/'stage.sqlite3',
                                 verified=[('a','b',99.9),('b','c',99.4)])
        self.assertEqual(set(winners),{'a','c'})
        self.assertEqual(meta['exportRemoved'],1)
        self.assertIn('99.9000%',decks['b']['basis'])

    def test_exact_full_order_including_cover_and_length(self):
        decks = {}
        for key,seq in [('a','abcd'),('b','abcd'),('c','bacd'),('d','abdc'),
                        ('e','abc'),('f','aBcd'),('g','gbcd')]:
            decks[key] = dict(rid=key,count=len(seq),pages=list(seq),visual_digest=seq)
        with tempfile.TemporaryDirectory() as empty:
            winners,meta = group(decks,2,Path(empty)/'stage.sqlite3')
        self.assertEqual(set(winners),set('acdefg'))
        self.assertEqual(decks['b']['winner'],'a')
        self.assertEqual(meta['sameLengthCover'],1)
        self.assertEqual([r['different'] for r in decks['a']['conflicts']],[[3,4],[],[2]])

    def test_completed_and_better_supported_labels_win_without_transferring_packs(self):
        labels = dict(role=dict(reason='柱状对比'),objects=dict(reason='两组柱形'))
        def evidence(keys):
            return quality([(1,'',b'',dict(labels=labels),keys)])
        pending = dict(quality=quality(()),packs=['earlier'],rid='a')
        incomplete = dict(quality=evidence(dict(role=['comparison'])),rid='b')
        complete = dict(quality=evidence(dict(role=['comparison'],objects=['chart-like'])),rid='c')
        self.assertIs(choose([pending,incomplete,complete])[0],complete)
        self.assertNotIn('packs',complete)

    def test_material_only_pages_and_cautions(self):
        self.assertEqual(source_category(dict(path='',filename='People_Pattern_Infographics.pptx'))[0],'collection')
        self.assertEqual(source_category(dict(path='',filename='Infographics 年度分析汇报.pptx'))[0],'template')
        def flags(reason):
            return page_flags(dict(labels=dict(role=dict(reason=reason))))
        self.assertEqual(flags('纯图标 NON-CANDIDATE：图标素材库'),(True,False,True))
        self.assertEqual(flags('NON-CANDIDATE: 模型使用说明与下载素材'),(True,False,False))
        self.assertEqual(flags('数值NUMERIC-CHECK：示例矛盾'),(False,True,False))
        self.assertEqual(flags('XNON-CANDIDATE'),(False,False,False))


class NativeTextFit(unittest.TestCase):
    def test_only_changed_runtime_frames_reflow_and_center_is_preserved(self):
        from lxml import etree as ET
        from pptx import Presentation
        from pptx.util import Pt
        from pptx.enum.text import PP_ALIGN
        from pptflow.agent.native_template import NS, fill_slide
        from pptflow.agent.native_text_fit import profile
        ppt=Presentation()
        slide=ppt.slides.add_slide(ppt.slide_layouts[6])
        def make(x,text,size):
            shape=slide.shapes.add_textbox(Pt(x),Pt(10),Pt(40),Pt(90))
            shape.text=text
            para=shape.text_frame.paragraphs[0]
            para.runs[0].font.size=Pt(size)
            para.alignment=PP_ALIGN.CENTER
            shape.text_frame.word_wrap=False
            return shape
        title=make(100,'旧',60)
        keep=make(240,'留',60)
        body=make(380,'标题\n原文',18)
        row=dict(canvasPt=[720,540],texts=[dict(shapeId=s.shape_id,box=[s.left.pt,10,40,90]) for s in (title,keep,body)])
        rules=profile(row,slide._element)
        xml=ET.tostring(slide._element)
        changes=[dict(shapeId=s.shape_id,text=t) for s,t in [(title,'新'),(keep,'留'),(body,'标题\n更换正文，自动换行。')]]
        def frames(data):
            return ET.fromstring(data).findall('.//p:sp',NS)
        def horizontal(frame):
            xf=frame.find('p:spPr/a:xfrm',NS)
            return int(xf.find('a:off',NS).get('x')),int(xf.find('a:ext',NS).get('cx'))
        legacy=frames(fill_slide(xml,changes))
        updated=frames(fill_slide(xml,changes,fit=rules))
        self.assertEqual(horizontal(legacy[0]),(Pt(100),Pt(40)))
        x,w=horizontal(updated[0])
        self.assertGreater(w,Pt(40))
        self.assertAlmostEqual(2*x+w,Pt(240),delta=1)
        self.assertEqual(ET.tostring(updated[1]),ET.tostring(legacy[1]))
        self.assertEqual(legacy[2].find('p:txBody/a:bodyPr',NS).get('wrap'),'none')
        self.assertEqual(updated[2].find('p:txBody/a:bodyPr',NS).get('wrap'),'square')
        self.assertEqual(updated[2].find('p:txBody/a:p/a:pPr',NS).get('hangingPunct'),'0')

    def test_vertical_caption_preserves_reading_direction_and_neighbour(self):
        from lxml import etree as ET
        from pptx import Presentation
        from pptx.util import Pt
        from pptflow.agent.native_template import NS, fill_slide, slide_catalog
        from pptflow.agent.native_text_fit import profile, writing_frames
        from io import BytesIO
        deck=Presentation()
        slide=deck.slides.add_slide(deck.slide_layouts[6])
        for y,text in [(12,'标题'),(84,'正文')]:
            shape=slide.shapes.add_textbox(Pt(24),Pt(y),Pt(48),Pt(64))
            shape.text=text
            shape.text_frame.paragraphs[0].runs[0].font.size=Pt(28)
            shape.text_frame.word_wrap=False
            shape._element.find('p:txBody/a:bodyPr',NS).set('vert','eaVert')
        buf=BytesIO()
        deck.save(buf)
        row=slide_catalog(buf.getvalue())[0]
        fit=profile(row,slide._element)
        hint=writing_frames(row['texts'],fit)[0]
        self.assertEqual((hint['direction'],hint['charsPerLine']),('竖排',[2]))
        xml=fill_slide(ET.tostring(slide._element),[dict(shapeId=hint['shapeId'],text='远岸')],complete=False,fit=fit)
        first=ET.fromstring(xml).find('.//p:sp',NS)
        self.assertEqual(first.find('p:txBody/a:bodyPr',NS).get('vert'),'eaVert')
        self.assertTrue(Pt(64)<int(first.find('p:spPr/a:xfrm/a:ext',NS).get('cy'))<=Pt(70))

    def test_run_comparison_only_serves_assigned_intact_previews(self):
        from base64 import b64encode
        from pptflow.agent.library_tools import bound_preview
        data=b'frozen preview'
        image=dict(data=b64encode(data).decode(),sha256=sha256(data).hexdigest())
        pack=dict(id='sample',adaptation=dict(sourceSha256='original'),frozenPreviewPages={'4':image,'5':image})
        metadata=dict(templatePackages=[pack],resourcePlan=dict(kind='resource-bound',templateId='sample',
            reference='QAAAAAAAAAA',sourceSha256='original',pages={'P02':'QAAAAAAAAAA#P4'}))
        self.assertEqual(bound_preview(metadata,4),data)
        with self.assertRaises(ValueError):
            bound_preview(metadata,5)
        image['data']=b64encode(b'unrelated').decode()
        with self.assertRaisesRegex(ValueError,'哈希'):
            bound_preview(metadata,4)

    def test_single_break_at_styled_run_boundary(self):
        from unittest.mock import patch
        from lxml import etree as ET
        from pptflow.agent.native_text_fit import A, _soft_breaks
        from pptflow.agent.native_template import paragraph_text
        p=ET.Element(A+'p')
        for value,bold in [('靠近岸边','0'),('画一叶舟','1')]:
            run=ET.SubElement(p,A+'r')
            ET.SubElement(run,A+'rPr',sz='1800',b=bold)
            ET.SubElement(run,A+'t').text=value
        with patch('pptflow.agent.native_text_fit.wrap',return_value=['靠近岸边','画一叶舟']):
            _soft_breaks(p,80)
        self.assertEqual(paragraph_text(p),'靠近岸边\v画一叶舟')
        self.assertEqual([r.find(A+'rPr').get('b') for r in p.findall(A+'r')],['0','1'])


class ResourceProjection(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory()
        self.addCleanup(area.cleanup)
        self.config = dict(agentStateDir=area.name)
        path = api.location(self.config)
        path.parent.mkdir()
        db = self.db = sqlite3.connect(path)
        self.addCleanup(db.close)
        db.executescript(SCHEMA)
        db.executemany('INSERT INTO metadata VALUES(?,?)',[('schema','4'),('snapshot','2'),('algorithm','"test"')])
        for name,primary,state in [('a','a','published'),('b','b','duplicate'),('c','b','alias')]:
            db.execute("""INSERT INTO sources(rid,code,primary_rid,filename,source_hash,state,winner_rid)
                VALUES(?,?,?,?,?,?,?)""",(name,'Q'+name.upper(),primary,'=sample.pptx',primary*64,state,'a'))
        db.execute("""INSERT INTO decks(rid,source_hash,visual_digest,page_count,palette,keywords,
            versions,adaptable) VALUES('a',?,'pixels',1,'[]','qa qb qc',2,0)""",('a'*64,))
        db.execute("INSERT INTO sheets VALUES('a',1,1,'hash','unused',640,360)")
        db.execute("""INSERT INTO pages(rid,page,slide_id,segment,box,pixel_hash,view_key)
                      VALUES('a',1,259,1,'[0,0,640,360]','pixels',1)""")
        db.commit()

    def test_pinned_page_search_uses_focus_without_lifting_material_exclusions(self):
        from pptflow.agent.library_tools import search_in_plan
        self.db.execute("UPDATE sources SET code='Q1234567890' WHERE rid='a'")
        self.db.execute("UPDATE decks SET sealed=1,page_count=2")
        self.db.execute("UPDATE pages SET marked=1,summary='三段文字与序号'")
        self.db.execute("""INSERT INTO pages(rid,page,slide_id,segment,box,pixel_hash,view_key,summary,marked,asset_issue)
                           VALUES('a',2,260,1,'[0,0,640,360]','another',2,'古桥与屋舍',1,'low quality')""")
        self.db.commit()
        plan=dict(fixedReference='Q1234567890',pending=True)
        page=dict(slideId='P02',title='桥下的水',visualSuggestion='小桥与水路',bullets=['甲','乙','丙'])
        hit=search_in_plan(self.config,plan,'pages',None,0,focus=page)
        self.assertEqual(hit['items'][0]['reference'],'Q1234567890#P2')
        self.assertIn('桥',hit['items'][0]['focusEvidence'])
        assets=search_in_plan(self.config,plan,'assets',None,0,focus=page)
        self.assertEqual([x['page'] for x in assets['items']],[1])

    def test_pinned_family_search_and_bind_check_the_exact_runtime_source(self):
        from types import SimpleNamespace
        from pptflow.quark_runtime import selected_plan
        from pptflow.agent.library_tools import prepare, PrepareResourceV2, search_in_plan
        self.db.execute("UPDATE sources SET code='Q1234567890' WHERE rid='a'")
        self.db.execute("UPDATE decks SET pack_id='quark-a'")
        self.db.commit()
        provenance=dict(runtime=True,sourceResourceId='a',sourceSha256='a'*64)
        pack=dict(id='quark-a',provenance=provenance,adaptation=dict(pages=[dict(sourceSlide=1)]))
        plan=selected_plan(pack,self.config)
        self.assertEqual(plan['fixedReference'],'Q1234567890')
        result=search_in_plan(self.config,plan,'pages','',0)
        self.assertEqual(result['items'][0]['reference'],'Q1234567890#P1')
        self.assertEqual(result['query'],'Q1234567890')
        provenance['sourceSha256']='f'*64
        self.assertIsNone(selected_plan(pack,self.config))
        ctx=SimpleNamespace(folder=api.location(self.config).parent,metadata=dict(resourcePlan=plan,config=self.config,
            outlineSnapshot=dict(outline=dict(pages=[dict(slideId='P01')]))),
            request=SimpleNamespace(templateId='quark-new',layoutFamily=None,route='auto'))
        value=PrepareResourceV2(action='bind',reference=plan['fixedReference'],pages={'P01':1})
        with self.assertRaisesRegex(ValueError,'用户已选定'):
            prepare(ctx,value)

    def test_deleted_versions_are_only_aliases_in_the_project(self):
        self.assertEqual(api.search(self.config,{'collapse':0})['total'],1)
        self.assertEqual(api.search(self.config,{'view':'pages','code':'qc'})['items'][0]['code'],'QA')
        self.assertEqual(api.detail(self.config,{'code':'QB'})['code'],'QA')
        self.assertEqual(api.search(self.config,{'view':'pages','mode':'ready'})['total'],0)
        rows = list(csv.reader(StringIO(api.dedup_report(self.config).decode('utf-8-sig'))))
        self.assertEqual(len(rows),4)
        self.assertEqual(rows[-1][4:6],['QB','QA'])
        self.assertTrue(rows[-1][2].startswith("'="))

    def test_separate_material_sources_no_pictures_required(self):
        self.db.execute("UPDATE decks SET keywords='销售 甘特图'")
        self.db.commit()
        self.assertEqual(api.search(self.config,dict(view='templates',q='甘特图'))['total'],1)
        self.assertEqual(api.search(self.config,dict(view='pages',q='甘特图'))['total'],0)
        self.db.execute("UPDATE decks SET kind='collection'")
        self.db.commit()
        self.assertFalse(api.search(self.config,{})['total'])
        self.assertFalse(api.search(self.config,dict(view='pages'))['total'])
        self.assertEqual(api.lookup(self.config,'collection','')['items'][0]['reference'],'QA#P1')
        whole = api.lookup(self.config,'collections','')['items'][0]
        self.assertEqual(whole['reference'],'QA')
        self.assertNotIn('page',whole)
        self.assertNotIn('onDemand',whole)
        self.db.execute("UPDATE decks SET kind='template',sealed=1")
        self.db.execute("UPDATE pages SET marked=1,visual_text='甘特图',excluded=1,numeric_check=1")
        self.db.commit()
        self.assertFalse(api.search(self.config,dict(view='assets'))['total'])
        self.db.execute('UPDATE pages SET asset_only=1')
        self.db.commit()
        item = api.lookup(self.config,'replacement','甘特图')['items'][0]
        self.assertTrue(item['numericCheck'] and item['materialOnly'])
        self.assertNotIn('assetId',item)
        self.db.execute("UPDATE pages SET element_note='三个灯泡与蓝牌',element_status='observed',visual_text='三个灯泡与蓝牌 图标'")
        self.db.execute("INSERT INTO facets VALUES('objects','icon-like',1)")
        self.db.commit()
        item = api.lookup(self.config,'replacement','灯泡图标')['items'][0]
        self.assertEqual(item['elements'],['icon-like'])
        self.assertEqual(item['elementEvidence'],'三个灯泡与蓝牌')
        self.assertEqual(self.db.execute('SELECT element,origin FROM elements').fetchall(),[('icon-like','replacement')])
        self.assertFalse(asset_quality(['readable-for-role','tiny-text'],True,'observed','无水印')[0])
        self.assertFalse(asset_quality(['clean'],True,'observed','','底部淡金盾币水印')[0])
        self.assertTrue(asset_quality(['clean'],True,'observed','','照片角落可见来源水印')[0])
        issue,grade = asset_quality(['readable-for-role','blur'],True,'observed','照片模糊')
        self.assertTrue(issue)
        self.db.execute('UPDATE pages SET asset_issue=?,asset_grade=?',(issue,grade))
        self.db.commit()
        self.assertFalse(api.lookup(self.config,'assets','灯泡图标')['total'])
        self.assertFalse(self.db.execute('SELECT * FROM elements').fetchall())
        self.assertEqual(api.detail(self.config,dict(code='QA'))['selected']['assetIssue'],issue)

    def test_material_links_skip_unusable_cover_and_unmarked_pages(self):
        self.db.execute("UPDATE decks SET page_count=3,kind='template',sealed=1")
        self.db.execute("UPDATE pages SET marked=1,asset_issue='blur'")
        for n in [2,3]:
            self.db.execute("""INSERT INTO pages(rid,page,slide_id,segment,box,pixel_hash,view_key,marked)
                              VALUES('a',?,?,1,'[0,0,640,360]',?,?,?)""",(n,n+259,str(n),n,int(n==3)))
        self.db.commit()
        material=api.detail(self.config,dict(code='QB',view='assets'))
        self.assertEqual(material['assetPages'],[3])
        self.assertEqual(material['selected']['page'],3)
        for page in (1,2):
            with self.assertRaisesRegex(ValueError,'筛选'):
                api.detail(self.config,dict(code='QB',view='assets',page=page))
            self.assertEqual(api.detail(self.config,dict(code='QB',page=page))['selected']['page'],page)

    def test_original_view_follows_alias_and_material_filter(self):
        from pptflow.agent.library_tools import resource_view,PrepareResource,prepare
        from types import SimpleNamespace
        from unittest.mock import patch
        self.db.execute("UPDATE sources SET code='QAAAAAAAAAA' WHERE rid='a'")
        self.db.execute("UPDATE sources SET code='QBBBBBBBBBB' WHERE rid='b'")
        self.db.execute("UPDATE pages SET marked=1,asset_issue=''")
        self.db.execute("UPDATE decks SET sealed=1,kind='template'")
        self.db.commit()
        ref='QBBBBBBBBBB#P1'
        for role in ('assets','pages'):
            view=resource_view(self.config,role,ref)
            self.assertEqual(view['reference'],'QAAAAAAAAAA#P1')
            self.assertEqual(view['sourceSha256'],'a'*64)
        self.db.execute("UPDATE pages SET asset_issue='quality'")
        self.db.commit()
        with self.assertRaises(ValueError):
            resource_view(self.config,'assets',ref)
        with patch('pptflow.quark_runtime.read_component_source') as download:
            with self.assertRaisesRegex(ValueError,'筛选'):
                prepare(SimpleNamespace(metadata=dict(config=self.config)),PrepareResource(action='inspect',reference=ref))
            download.assert_not_called()
        self.assertEqual(resource_view(self.config,'pages',ref)['page'],1)

    def test_one_page_inspection_and_declared_pack_have_different_permissions(self):
        from io import BytesIO
        from unittest.mock import patch
        from pptx import Presentation
        from pptx.util import Pt
        from pptflow.resource_native import inspect_page,attach_pack
        ppt = Presentation()
        slide = ppt.slides.add_slide(ppt.slide_layouts[6])
        shape = slide.shapes.add_textbox(Pt(22),Pt(22),Pt(110),Pt(28))
        shape.text = '示例'
        buf = BytesIO()
        ppt.save(buf)
        raw = buf.getvalue()
        digest = sha256(raw).hexdigest()
        path = Path(self.config['agentStateDir'])/'one.pptx'
        path.write_bytes(raw)
        self.db.execute("UPDATE sources SET source_hash=? WHERE rid='a'",(digest,))
        self.db.execute("UPDATE decks SET source_hash=?,adaptable=1,kind='collection'",(digest,))
        self.db.execute("UPDATE pages SET slide_id=?",(slide.slide_id,))
        self.db.commit()
        with patch('pptflow.quark_runtime.read_component_source',return_value=(raw,'')) as read:
            with self.assertRaises(ValueError):
                inspect_page(self.config,'QA',1,'other')
            read.assert_not_called()
            from pptflow.production_scope import production_scope
            with production_scope(path.parent/'local','run'):
                self.assertEqual(inspect_page(self.config,'QA',1,digest)['objects'],1)
                self.assertTrue(inspect_page(self.config,'QA',1,digest)['reused'])
                detail=api.detail(self.config,dict(code='QA'))['selected']
                self.assertTrue(detail['native']);self.assertNotIn('text',detail['structure']['objects'][0])
            read.assert_called_once();read.reset_mock()
            self.assertFalse(api.detail(self.config,dict(code='QA'))['selected']['native'])
            self.assertEqual(self.db.execute('select count(*) from native_pages').fetchone()[0],0)
            self.assertEqual(inspect_page(self.config,'QA',1,digest)['objects'],1)
            self.assertTrue(inspect_page(self.config,'QA',1,digest)['reused'])
            read.assert_called_once()
        self.assertFalse(api.detail(self.config,dict(code='QA'))['selected']['modules'])
        from pptflow.agent.library_tools import PrepareResource,prepare
        from types import SimpleNamespace
        self.db.execute("UPDATE sources SET code='QAAAAAAAAAA' WHERE rid='a'")
        self.db.commit()
        check=prepare(SimpleNamespace(metadata=dict(config=self.config)),
                      PrepareResource(action='inspect',reference='QAAAAAAAAAA#P1'))
        self.assertTrue(check['reused'])
        self.assertEqual(check['objects'][0]['shapeId'],shape.shape_id)
        self.assertNotIn('text',check['objects'][0])
        self.db.execute("UPDATE sources SET code='QA' WHERE rid='a'")
        self.db.execute("UPDATE decks SET kind='template'")
        self.db.commit()
        pack = dict(id='quark-a',title='单页',revision=1,
                    provenance=dict(originalUnmodified=True,sourceResourceId='a',sourceSha256=digest),
                    adaptation=dict(sourceSha256=digest,pages=[dict(sourceSlide=1,role='标题',
                                    textRoles={str(shape.shape_id):'short-title'})]))
        self.assertTrue(attach_pack('a',digest,path,pack,self.config))
        page = api.detail(self.config,dict(code='QA'))['selected']
        self.assertTrue(page['ready'])
        self.assertEqual(page['modules'][0]['slots'][0]['shapeId'],shape.shape_id)

    def test_only_complete_and_matching_records_are_published(self):
        self.db.execute("DELETE FROM sources WHERE rid IN ('b','c')")
        self.db.commit()
        stage = self.stage = Path(self.config['agentStateDir'])/'stage.sqlite3'
        reader = sqlite3.connect(stage)
        self.addCleanup(reader.close)
        reader.executescript("""
            CREATE TABLE meta(k,v);
            INSERT INTO meta VALUES ('snapshot','2'),('manifest_id','edition'),('byte_hash','1');
            CREATE TABLE jobs(source,done);
            CREATE TABLE history(seq,source);
            CREATE TABLE staged(source,p,row_hash,payload);
        """)
        src = 'a'*64
        reader.execute('INSERT INTO jobs VALUES(?,0)',(src,))
        reader.execute('INSERT INTO history VALUES(1,?)',(src,))
        for p,fields in [(0,FAMILY_FIELDS),(1,PAGE_FIELDS)]:
            data = dict(schema_version='overview-visual/1',resource_id='a',source_sha256=src,
                        snapshot=2,manifest_id='edition',kind='page' if p else 'family',source_page=p or None,
                        labels={k:dict(status='unknown',values=[]) for k in fields},
                        evidence=[dict(source_page=1,sheet_position=1,sheet_sha256='hash',bbox_xywh_px=[0,0,640,360])])
            if p:
                data['labels']['role'] = dict(status='inferred',values=['comparison'])
            raw = json.dumps(data)
            reader.execute('INSERT INTO staged VALUES(?,?,?,?)',(src,p,sha256(raw.encode()).hexdigest(),raw))
        reader.commit()
        self.assertEqual(refresh(self.db,stage)['updated'],0)
        reader.execute('UPDATE jobs SET done=1')
        reader.commit()
        before = sha256(stage.read_bytes()).hexdigest()
        self.assertEqual(refresh(self.db,stage,recount=api.counts)['counts']['resolvedRoles'],1)
        self.assertEqual(refresh(self.db,stage)['updated'],0)
        self.assertEqual(before,sha256(stage.read_bytes()).hexdigest())
        self.assertEqual(api.search(self.config,{'view':'pages','role':'comparison'})['total'],1)
        self.assertFalse(api.search(self.config,{'view':'pages','mode':'ready'})['total'])
        reader.execute('INSERT INTO history VALUES(2,?)',(src,))
        data['evidence'][0]['sheet_position'] = 2
        raw = json.dumps(data)
        reader.execute('UPDATE staged SET payload=?,row_hash=? WHERE p=1',(raw,sha256(raw.encode()).hexdigest()))
        reader.commit()
        with self.assertRaisesRegex(ValueError,'页框'):
            refresh(self.db,stage)
        reader.execute("UPDATE staged SET row_hash='wrong' WHERE p=1")
        reader.commit()
        with self.assertRaisesRegex(ValueError,'哈希'):
            refresh(self.db,stage)
        self.assertEqual(api.search(self.config,{'view':'pages','role':'comparison'})['total'],1)
        reader.execute('UPDATE jobs SET done=0')
        reader.commit()
        self.assertEqual(refresh(self.db,stage,recount=api.counts)['withdrawn'],1)
        self.assertFalse(api.search(self.config,{'view':'pages','role':'comparison'})['total'])
