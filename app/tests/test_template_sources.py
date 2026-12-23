"""核对本机指定 PPTX 的登记、单页提取、来源一致性与缺图处理。"""
from contextlib import closing
from io import BytesIO
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from pptx import Presentation
from pptflow.template_sources import embedded, gallery_pages, prepare


class SourceTests(unittest.TestCase):
    def test_absent_thumbnail_does_not_invent_a_preview(self):
        stream=BytesIO()
        with ZipFile(stream,'w') as archive:
            archive.writestr('ppt/media/image1.png',b'not a package thumbnail')
        self.assertIsNone(embedded(stream.getvalue()))

    def test_local_source_repeat_preserves_identity_and_unreviewed_state(self):
        with TemporaryDirectory() as tmp:
            base=Path(tmp)
            root=base/'quark-client'
            root.mkdir()
            source=base/'sample.pptx'
            deck=Presentation()
            deck.slides.add_slide(deck.slide_layouts[6])
            deck.save(source)
            config={'agentStateDir':str(base)}
            with closing(sqlite3.connect(root/'template-catalog.sqlite3')) as db:
                db.executescript('''CREATE TABLE originals(snapshot,resource_id,bytes,PRIMARY KEY(snapshot,resource_id));
                    CREATE TABLE organization(snapshot,resource_id,path);
                    CREATE TABLE archive_locations(snapshot,asset_id,path);''')
                key='a'*32
                db.execute('INSERT INTO originals VALUES(1,?,?)',(key,source.stat().st_size))
                db.execute('INSERT INTO organization VALUES(1,?,?)',(key,'ppt/sample.pptx'))
                db.commit()
                for _ in range(2):
                    result=prepare(config,None,1,code='QAAAAAAAAAA',local_file=source)
                    self.assertEqual(result['declaredSlots'],0)
                self.assertEqual(len(gallery_pages(db)[key]['inspected']),1)
                self.assertEqual(db.execute('SELECT count(*) FROM page_modules').fetchone()[0],0)
                with self.assertRaises(ValueError):
                    prepare(config,None,1,code='QBBBBBBBBBB',local_file=source)
