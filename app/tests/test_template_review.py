"""在隔离单页清单中验证人工配图结论、重建、来源变化和撤销。"""
from contextlib import closing, redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import runpy
import sqlite3
import tempfile
import unittest
from zipfile import ZipFile

from PIL import Image
from pptx import Presentation
from pptflow.quark_gallery import search
from pptflow.template_review import operate, material_path


ROOT=Path(__file__).resolve().parents[2]
CATALOG=runpy.run_path(str(ROOT/'workflow/catalog-quark-templates.py'))
ORGANIZE=runpy.run_path(str(ROOT/'workflow/organize-quark-templates.py'))


def sample(base):
    directory=base/'quark-client'
    directory.mkdir(parents=True)
    image=base/'01.png'
    Image.new('RGB',(640,360),'#235bc2').save(image)
    deck=base/'样本蓝封面(01).pptx'
    data=BytesIO()
    presentation=Presentation()
    presentation.slides.add_slide(presentation.slide_layouts[6])
    presentation.save(data)
    with ZipFile(data) as original,ZipFile(deck,'w') as package:
        for name in original.namelist():
            if not name.startswith('docProps/thumbnail.'):
                package.writestr(name,original.read(name))
        package.writestr('docProps/thumbnail.png',image.read_bytes())
    return deck,image


def rebuild(base,version=1,stamp=10):
    deck,image=base/'样本蓝封面(01).pptx',base/'01.png'
    root=base/'quark-client'
    def artifact(key,rows):
        path=base/f'{key}-{version}.jsonl'
        path.write_text(''.join(json.dumps(dict(filename=name,parent_fid='sign|'+key,fid=str(version)+'|'+fid,
            file_type='0' if not size else '1',size=size,updated_at=updated))+'\n' for name,fid,size,updated in rows),encoding='utf8')
        return str(path)
    seed=artifact('root',[('系列','series',0,1)])
    state=dict(seed=seed,pending=[],initialized=True,completed={
        'series':dict(name='ppt/系列',artifact=artifact('series',[('样本蓝封面','source',0,1),('预览图','pictures',0,1)])),
        'source':dict(name='ppt/系列/样本蓝封面',artifact=artifact('source',[(deck.name,'deck',deck.stat().st_size,10)])),
        'pictures':dict(name='ppt/系列/预览图',artifact=artifact('pictures',[(image.name,'image',image.stat().st_size,stamp)]))})
    target=root/'template-catalog.sqlite3'
    with closing(sqlite3.connect(target)) as db,redirect_stdout(StringIO()):
        db.executescript(CATALOG['SCHEMA'])
        with db:
            snap=CATALOG['load_snapshot'](db,[Path(seed),*(Path(v['artifact']) for v in state['completed'].values())])
        ORGANIZE['organize'](state,db,target,None)
        assert not db.execute('PRAGMA foreign_key_check').fetchall()
    return root/f'paired-{snap}.jsonl'


class ReviewTests(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base=Path(folder.name)
        self.config=dict(agentStateDir=str(self.base))
        self.deck,self.image=sample(self.base)
        self.manifest=rebuild(self.base)

    def body(self,action):
        row=search(self.config,{})['items'][0]
        c=row['choices'][0]
        return dict(id=row['id'],candidate=c['id'],action=action,**{k:c[k] for k in ('version','event','deck','picture')})

    def decide(self,action):
        return operate(self.config,self.body(action))['choices'][0]['decision']

    def supply(self):
        for action,path in [('deck',self.deck),('picture',self.image)]:
            operate(self.config,self.body(action),data=path.read_bytes(),filename=path.name)

    def test_confirm_rebuild_change_and_undo(self):
        with self.assertRaises(ValueError):self.decide('approved')
        self.supply()
        self.assertEqual(self.decide('approved'),'approved')
        for version in (1,2):
            output=rebuild(self.base,version)
            self.assertEqual(json.loads(output.read_text('utf8'))['matchBasis'],'人工确认')
            self.assertEqual(search(self.config,{'mode':['confirmed']})['total'],1)
            self.assertEqual(search(self.config,{'mode':['missing']})['total'],0)
        self.assertEqual(self.decide('undo'),'open')
        self.assertEqual(rebuild(self.base,2).read_text('utf8'),'')
        self.assertEqual(self.decide('approved'),'approved')
        self.assertEqual(rebuild(self.base,3,11).read_text('utf8'),'')
        self.assertEqual(search(self.config,{'mode':['stale']})['total'],1)
        self.assertEqual(search(self.config,{})['stats']['paired'],0)

    def test_reject_defer_and_undo_history(self):
        before=self.body('approved')
        self.assertEqual(self.decide('deferred'),'deferred')
        self.assertEqual(self.decide('rejected'),'rejected')
        self.assertEqual(search(self.config,{'mode':['to-review']})['total'],0)
        with self.assertRaises(ValueError):operate(self.config,before)
        self.assertEqual(self.decide('undo'),'deferred')
        self.assertEqual(self.decide('undo'),'open')
        with self.assertRaises(ValueError):self.decide('undo')

    def test_reject_invalid_material_and_stale_comparison(self):
        before=self.body('picture')
        with self.assertRaises(ValueError):operate(self.config,before,data=self.image.read_bytes(),filename='错误.png')
        self.supply()
        with self.assertRaises(ValueError):operate(self.config,before,data=self.image.read_bytes(),filename=self.image.name)
        path=material_path(self.config,self.body('approved')['picture'])
        path.write_bytes(b'damaged')
        with self.assertRaises(ValueError):self.decide('approved')
