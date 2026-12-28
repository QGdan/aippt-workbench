"""Focused regression cases for the new production boundary. No provider, account or cloud access."""
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path

from pptflow.agent.codex_driver import frozen_methods
from pptflow.agent.marked_materials import material_bytes, _key
from pptflow.agent.production_agent import attach_agent, freeze_agent, freeze_route, handoff, read_handoff
from pptflow.agent.stage_methods import production_bundle
from pptflow.runtime import write_json


class ProductionAgent(unittest.TestCase):
    def test_frozen_profile_does_not_promote_user_text_or_repeat_developer_messages(self):
        meta=dict(skillBundle=production_bundle('presentation@71'),resourcePlan=dict(fixedReference='QABCDE12345'),
                  executionRoute=dict(id='template-fill'))
        freeze_route(meta)
        with tempfile.TemporaryDirectory() as f:
            proof=freeze_agent(meta,Path(f))
            text=(Path(f)/proof['source']).read_text(encoding='utf-8')
            self.assertEqual(proof['sha256'],sha256(text.encode()).hexdigest())
        for protocol,key in [('chat-completions','messages'),('responses','input')]:
            user=dict(role='user',content='AGENTS.md in a sample is task material')
            payload={key:[dict(role='system',content='system'),user]}
            for _ in range(2):self.assertEqual(attach_agent(payload,protocol,meta)['profileCount'],1)
            self.assertEqual(payload[key][1],dict(role='developer',content=text))
            self.assertEqual(payload[key][-1],user)
        self.assertEqual([i['ref'] for i in frozen_methods(meta)[1]],
                         ['ppt-resources@4','ppt-art-director@52','ppt-upstream-author@20','ppt-deliver@9'])
        original=dict(skillBundle=production_bundle('presentation@70'))
        self.assertIsNone(attach_agent({},'chat-completions',original))

    def test_pair_is_a_new_capability_on_the_declared_original_only(self):
        from pptflow.agent.library_tools import PrepareResourceV3, PrepareResourceV4
        from pptflow.agent.native_illustration import variants, INK, check_panorama
        meta=dict(skillBundle=production_bundle('presentation@72'),resourcePlan=dict(fixedReference='QABCDE12345'),
                  executionRoute=dict(id='template-fill'))
        freeze_route(meta)
        self.assertEqual([i['ref'] for i in frozen_methods(meta)[1]],
                         ['ppt-resources@5','ppt-art-director@53','ppt-upstream-author@21','ppt-deliver@10'])
        args=dict(action='bind',reference='QABCDE12345',transfers=dict(P04=dict(mode='pair',objectKey='m'+'a'*24)))
        self.assertEqual(PrepareResourceV4(**args).transfers['P04'].mode,'pair')
        with self.assertRaises(ValueError):PrepareResourceV3(**args)
        self.assertNotIn('pair',variants(INK,4,1))
        self.assertNotIn('pair',variants('d'*64,4,2))
        self.assertIn('pair',variants(INK,4,2))
        item=dict(boxPt=[0,0,800,240],reference='QABCDE12345#P17',pixels=[1023,303],sourceCrop=[0]*4)
        check_panorama(item,4)
        with self.assertRaises(ValueError):check_panorama(item,17)
        with self.assertRaises(ValueError):check_panorama(dict(item,pixels=[150,45]),4)

    def test_handoff_links_the_selected_source_and_requires_the_saved_revision(self):
        meta=dict(layoutSelections=dict(P01=dict(sourceSlide=8,resourceReference='QABCDE12345#P8',
                  textRoles={'4':'title'},materialPlacement=dict(reference='Q1111111111#P1',objectKey='m1',
                  shapeId=90,mode='spot',boxPt=[12,22,32,42]))))
        design=dict(pages=[dict(slideId='P01',blueprint=dict(headline='看水面',takeaway='船下留白',dominantVisual='船'))])
        with tempfile.TemporaryDirectory() as f:
            folder=Path(f)
            handoff(meta,folder,design,dict(P01='v3'),{})
            file=folder/'pages/P01/template.json'
            file.parent.mkdir(parents=True)
            for revision,expected in [('v2',False),('v3',True)]:
                write_json(file,dict(blueprintRevision=revision))
                row=read_handoff(folder,'P01')['pages'][0]
                self.assertEqual(row['filled'],expected)
                self.assertEqual(row['materialPlacement']['shapeId'],90)
                self.assertEqual(row['textIds'],[4])

    def test_profile_trace_counts_only_a_single_matching_message_and_matching_page_fill(self):
        from pptflow.agent.trace_flow import production_trace
        with tempfile.TemporaryDirectory() as f:
            folder=Path(f)
            self.assertIsNone(production_trace(folder,{}))
            meta=dict(skillBundle=production_bundle('presentation@72'))
            profile=freeze_agent(meta,folder)
            write_json(folder/'driver-input.json',dict(productionAgent=profile))
            for index,count in enumerate((1,2)):
                write_json(folder/f'provider/{index:04}/production-context.json',
                           dict(role='developer',sha256=profile['sha256'],profileCount=count))
            slide=dict(slideId='P09',sourceSlide=10,blueprintRevision='v2')
            page=dict(slide,source='QABCDE12345#P10',textIds=[5,9],materialPlacement={'objectKey':'m1'})
            write_json(folder/'authoring/handoff.json',dict(workflow='presentation@72',pages=[page]))
            for key,verified in [('m1',True),('m2',False)]:
                selection=dict(sourceSlide=10,resourceReference=page['source'],materialPlacement=dict(objectKey=key))
                write_json(folder/'authoring/pages/P09/template.json',dict(slide,layoutSelection=selection,
                           texts=[dict(shapeId=i) for i in (5,9)]))
                proof=production_trace(folder,meta)
                self.assertTrue(proof['frozen'])
                self.assertEqual((proof['matched'],proof['packets']),(1,2))
                self.assertEqual(proof['handoff']['P09']['verified'],verified)
            (folder/'production/AGENTS.md').write_text('changed',encoding='utf-8')
            self.assertIsNone(production_trace(folder,meta)['instructions'])

    def test_replaced_media_cannot_pass_under_the_same_inspection_key(self):
        info=dict(reference='QABCDE12345#P1',sourceSha256='c'*64,path='2/4',mediaSha256=sha256(b'one').hexdigest())
        info['objectKey']=_key(info['reference'],info['sourceSha256'],info['path'],info['mediaSha256'])
        with tempfile.TemporaryDirectory() as f:
            p=Path(f)/(info['objectKey']+'.bin')
            p.write_bytes(b'one')
            self.assertEqual(material_bytes(Path(f),info),b'one')
            p.write_bytes(b'two')
            with self.assertRaises(ValueError):material_bytes(Path(f),info)
