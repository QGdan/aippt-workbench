"""A one-page template-first workflow integration that makes no model calls."""
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from pptx import Presentation

APP = Path(__file__).resolve().parents[1]
ROOT = APP.parent
sys.path.insert(0, str(APP/'src'))
from pptflow.agent.codex_tools import PptTools, MatchedTemplatePage
from pptflow.agent.goal import GoalRequest
from pptflow.agent.routes import resolve_route
from pptflow.agent.tools import ToolContext
from pptflow.agent.upstream_studio import StudioDirection
from pptflow.ingest.service import ingest_project
from pptflow.planning.draft import source_fingerprint
from pptflow.runtime import read_json, write_json, sha256
from pptflow.template_match import match_outline, freeze_layouts
from pptflow.workbench import ModelSession, Workbench, start_project
from pptflow.checks import check_presentation


class TemplateMatchIntegration(unittest.TestCase):
    def test_outline_override_native_photo_fill_and_export(self):
        case=read_json(ROOT/'workflow/fixtures/earth-photo/case.json')
        content=case['outline']
        with tempfile.TemporaryDirectory(dir=ROOT/'tmp') as directory:
            project=Path(directory)/'project'
            start_project(project)
            for source in case['sources']:
                ingest_project(project,ROOT/'workflow/fixtures/earth-photo'/source['file'],
                               source['sourceId'],source['origin'])
            snapshot=dict(revision=1,sourceFingerprint=source_fingerprint(read_json(project/'project.json')),
                outline=content,updatedAt=datetime.now(timezone.utc).isoformat(),runId='local',skills=['ppt-content-plan@2'])
            write_json(project/'outlines/current.json',snapshot)
            recommendation=match_outline(project,content)
            self.assertEqual(recommendation['familyId'],'green-gold-report')
            self.assertEqual(recommendation['pages'][0]['selected'],7)
            self.assertEqual([row['sourceSlide'] for row in recommendation['pages'][0]['options']],[7,12])
            request=GoalRequest(goal='将这一页换成同套的三项纵列右图版式',mode='create',driver='codex',
                workflowRef='presentation@25',outlineRevision=1,firstDraftOnly=True,templateId='auto',
                layoutFamily=recommendation['familyId'],layoutOverrides={'P01':12})
            svg_request=request.model_copy(update={'route':'template-fill','layoutOverrides':{'P01':None}})
            packs,selection=freeze_layouts(project,content,svg_request)
            self.assertEqual(packs,[])
            self.assertIsNone(selection['P01']['sourceSlide'])
            self.assertEqual(resolve_route(svg_request,packs)['id'],'svg-native')
            with self.assertRaisesRegex(ValueError,'套系'):
                freeze_layouts(project,content,request.model_copy(update={'templateId':'blue-gold-sail'}))
            no_photo=dict(content,pages=[dict(content['pages'][0],sourceIds=['activity'])])
            manual=request.model_copy(update={'templateId':'green-gold-report'})
            _,kept=freeze_layouts(project,no_photo,manual)
            self.assertNotIn('imageAssetId',kept['P01'])
            self.assertIn('保留原图',kept['P01']['reason'])
            model=ModelSession(dict(model='offline-fixture',protocol='chat-completions',
                endpoint='https://fixture.invalid/v1/chat/completions',apiKeyEnv=''))
            config=read_json(APP/'config/runtime.example.json')
            config.update(agentStateDir=str(Path(directory)/'agent-state'),python=sys.executable,
                          node=shutil.which('node'),powershell=shutil.which('pwsh') or 'pwsh',fontFiles=['msyh.ttc'])
            bench=Workbench(project,config,None,model)
            with patch.object(bench,'_launch',side_effect=lambda job,lease:lease.close()):
                job=bench.submit('agent',sha256(project/'project.json'),request.model_dump_json().encode(),
                                 '','','','template-first-integration')
            metadata,raw=bench.store.request(project,job['id'])
            self.assertTrue(GoalRequest.model_validate_json(raw).firstDraftOnly)
            self.assertEqual(metadata['layoutSelections']['P01']['sourceSlide'],12)
            self.assertTrue(metadata['layoutSelections']['P01']['locked'])
            self.assertEqual(metadata['executionRoute']['id'],'template-fill')
            self.assertFalse(metadata['automaticModelRepairs'])
            folder=project/'ai-runs'/job['id']/'codex'
            frozen_request=GoalRequest.model_validate_json(raw)
            spec=read_json(project/'project.json')
            ctx=ToolContext(bench,job,'codex',folder,frozen_request,spec['brief'],spec,metadata,None,lambda _:None)
            tools=PptTools(ctx)
            style=metadata['templatePackages'][0]['theme']
            direction=StudioDirection.model_validate({
                'rationale':'地球照片与三条观察关系对应。原版第12页保留右图和三组纵列，改写三个样例标题和正文。',
                'visualStyle':'editorial','palette':style['colors'],'typography':style['typography'],
                'motif':'photo-led original layout','templatePack':'green-gold-report',
                'pages':[{
                    'slideId':'P01','visualBlueprint':'右侧照片原位换入地球全景；左侧三组短标题各配一行说明。',
                    'relationship':'一张照片中的三个可观察区域','template':'同套图文页',
                    'blueprint':{
                        'readerQuestion':'地球照片中能辨认出哪些区域？','takeaway':'从非洲海岸向南观察云层与冰盖。',
                        'dominantVisual':'原版右侧照片框中的地球全景。',
                        'mustKeepFacts':content['pages'][0]['bullets'][:2],
                        'evidencePlacement':'speaker notes','adjacentContrast':'保留原版交替底板与绿金主题。',
                        'assetNeeds':['earthphoto-image'],'pageMode':'template','layoutRef':12,
                        'bindings':{},'editableRoles':['original-text','declared-picture-slot']
                    }
                }]
            })
            tools.design(direction)
            context_model=tools.calls['ppt_context'][0]
            page_context=tools.context(context_model.model_validate({'slideId':'P01','includeNotes':True}))
            self.assertEqual(page_context['layoutSelection']['sourceSlide'],12)
            self.assertEqual(page_context['layoutSelection']['pictureShapeId'],34)
            self.assertEqual(page_context['blueprint']['pageMode'],'template')
            profile=next(page for page in metadata['templatePackages'][0]['adaptation']['pages'] if page['sourceSlide']==12)
            texts={str(profile['title']):'回望地球'}
            groups=[('非洲海岸','照片中可以看到几乎完整的非洲海岸线。'),
                    ('南半球云层','大片白色云带覆盖南半球。'),
                    ('南极冰盖','照片下方的亮白区域是南极冰盖。')]
            for (heading,body),(label,detail) in zip(profile['pairs'],groups):
                texts[str(heading)]=label;texts[str(body)]=detail
            for index,shape_id in enumerate(profile.get('numbers',[]),1):texts[str(shape_id)]=f'{index:02d}'
            page=MatchedTemplatePage(slideId='P01',blueprintRevision=page_context['blueprintRevision'],sourceSlide=12,
                explanation='按整稿推荐换到原版第12页；三条观察使用原有文字对象与右侧图片框。',
                texts=[dict(shapeId=int(key),text=value) for key,value in texts.items()],
                pictureFills=[dict(shapeId=34,assetId='earthphoto-image',altText='从太空拍摄的地球全景')],
                speakerNotesAppend='NASA / Apollo 17 crew，AS17-148-22727。原始照片用于观察海岸、云层与冰盖。')
            filled=tools.call('ppt_fill_template_page',page.model_dump(mode='json'),1)
            self.assertIn('template_page_ready',filled['content'][0]['text'])
            template_file=read_json(folder/'authoring/pages/P01/template.json')
            self.assertEqual(template_file['pictureFills'][0]['shapeId'],34)
            self.assertIn('NASA / Apollo 17 crew',(folder/'authoring/notes/001.md').read_text('utf8'))
            design=read_json(folder/'authoring/design.json')
            self.assertEqual(design['pages'][0]['blueprint']['layoutRef'],12)
            note=folder/'authoring/notes/001.md'
            original=note.read_bytes()
            note.write_text('讲稿有变动',encoding='utf8')
            self.assertEqual(tools.saved_page_states(spec)[0]['status'],'stale')
            note.write_bytes(original)
            self.assertEqual(tools.saved_page_states(spec)[0]['status'],'ready')
            published=tools.call('ppt_publish',{},2)
            exported=json.loads(published['content'][0]['text'])
            self.assertEqual(exported['quality']['status'],'passed')
            self.assertEqual(check_presentation(project,build_id=exported['buildId'])['status'],'passed')
            self.assertTrue(frozen_request.firstDraftOnly)
            build=project/'builds'/exported['buildId']
            self.assertTrue((build/'deck.pptx').is_file())
            slide=Presentation(build/'deck.pptx').slides[0]
            self.assertIn('NASA / Apollo 17 crew',slide.notes_slide.notes_text_frame.text)
            picture=next(shape for shape in slide.shapes if shape.shape_type==13)
            self.assertEqual(sha256_picture(picture.image.blob),case['sources'][1]['sha256'])
            if os.environ.get('PPTFLOW_KEEP_TEMPLATE_SAMPLE') == '1':
                target=ROOT/'experiments/native-reuse-20261214/matched-12'
                target.mkdir(exist_ok=True,parents=True)
                report=build/exported['officeReport']
                shutil.copyfile(build/'deck.pptx',target/'deck.pptx')
                shutil.copyfile(next(report.parent.rglob('*.png')),target/'slide.png')
                write_json(target/'selection.json',dict(buildId=exported['buildId'],modelCalls=0,
                    layout=template_file['layoutSelection'],sha256=sha256(build/'deck.pptx')))



def sha256_picture(data):
    import hashlib
    return hashlib.sha256(data).hexdigest()


if __name__=='__main__':unittest.main()
