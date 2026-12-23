"""验证原件总览的版本、页序、缺图回退和原始关联保留。"""
from contextlib import closing
from hashlib import sha256
import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from PIL import Image
from pptflow.template_overview import register,available,overview_file


class OverviewTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'quark-client'
        self.folder=self.root/'exported-previews'/'QA000000000'/'version'
        self.folder.mkdir(parents=True)
        self.image=self.folder/'overview.jpg'
        Image.new('RGB',(64,36),'#6688aa').save(self.image)
        self.rid='a'+'0'*31
        self.version=[self.rid,100,10,None,None]
        self.record=dict(key='QA000000000',sourceBytes=100,sourceSha256='b'*64,sourceVersion=self.version,
            renderer='PowerPoint',slides=[dict(page=1,slideCount=1,slideId=258)],files=[dict(firstPage=1,
            file=self.image.name,width=64,height=36,sha256=sha256(self.image.read_bytes()).hexdigest(),boxes=[[0,0,64,36]])])
        self.db=sqlite3.connect(self.root/'template-catalog.sqlite3')
        self.addCleanup(self.db.close)
        self.db.executescript('''CREATE TABLE originals(snapshot,resource_id,bytes,updated_ms,cloud_hash,PRIMARY KEY(snapshot,resource_id));
            CREATE TABLE organization(snapshot,resource_id); CREATE TABLE preview_links(snapshot,resource_id,image_id);
        ''')
        with self.db:
            self.db.execute('INSERT INTO originals VALUES(1,?,100,10,NULL)',(self.rid,))
            self.db.execute('INSERT INTO organization VALUES(1,?)',(self.rid,))
            self.db.execute("INSERT INTO preview_links VALUES(1,?,'old-image')",(self.rid,))

    def publish(self):
        (self.folder/'manifest.json').write_text(json.dumps(self.record),'utf8')
        register(self.root,self.folder,resource=self.rid,version=self.version)

    def test_keeps_original_and_falls_back_on_damage(self):
        self.publish()
        overview=available(self.db)[self.rid]
        self.assertEqual(overview['count'],1)
        self.assertEqual(self.db.execute('SELECT image_id FROM preview_links').fetchone()[0],'old-image')
        self.assertEqual(overview_file(dict(agentStateDir=self.root.parent),overview['sheets'][0]['hash']),self.image)
        self.image.write_bytes(b'damaged')
        self.assertEqual(available(self.db),{})
        with self.assertRaises(ValueError):self.publish()

    def test_different_snapshot_or_incomplete_deck_is_not_published(self):
        self.record['slides'][0]['slideCount']=2
        with self.assertRaises(ValueError):self.publish()
        self.record['slides'][0]['slideCount']=1
        self.record['files'][0]['boxes'][0][2]=66
        with self.assertRaises(ValueError):self.publish()
        self.record['files'][0]['boxes'][0][2]=64
        with self.db:self.db.execute('UPDATE originals SET updated_ms=11')
        with self.assertRaises(ValueError):self.publish()
