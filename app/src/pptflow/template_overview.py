"""登记经原件和页码校验的 PowerPoint 总览，保留商品图与原有人工决定。"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from functools import lru_cache
from hashlib import file_digest
from itertools import batched
import json
from pathlib import Path
import re
import sqlite3

from PIL import Image
from .preview_profile import describe, REVISION
from .template_index import directory


@lru_cache(maxsize=16384)
def _digest(path, size, mtime):
    with path.open('rb') as stream:
        return file_digest(stream,'sha256').hexdigest()


def digest(path):
    st=path.stat()
    return _digest(path,st.st_size,st.st_mtime_ns)


def _asset(root,relative):
    return _overview_path((root/'exported-previews').resolve(),relative)


def _overview_path(base,relative):
    file=(base/relative).resolve()
    if not file.is_relative_to(base) or not re.fullmatch(r'overview(?:-\d+)?\.jpg',file.name):
        raise ValueError('总览文件路径不在预览目录内。')
    return file


def register(root,folder,*,resource=None,version=None):
    root=Path(root).resolve()
    folder=Path(folder).resolve()
    relative=folder.relative_to((root/'exported-previews').resolve())
    record=json.loads((folder/'manifest.json').read_text('utf8'))
    pages=record['slides']
    count=len(pages)
    if (not re.fullmatch('[0-9a-f]{64}',record.get('sourceSha256','')) or record.get('renderer')!='PowerPoint' or not count or any(r['slideCount']!=count or r['page']!=n
            for n,r in enumerate(pages,1)) or len({r['slideId'] for r in pages})!=count):
        raise ValueError('只登记完整且页序可核对的 PowerPoint 总览。')
    sheets=[]
    number=1
    for sheet in record['files']:
        if 'boxes' not in sheet:continue
        path=_asset(root,relative/sheet['file'])
        if not sheet['boxes'] or path.parent!=folder or sheet['firstPage']!=number or digest(path)!=sheet['sha256']:
            raise ValueError('总览内容或分段页号与导出清单不符。')
        with Image.open(path) as image:
            if image.size!=(sheet['width'],sheet['height']) or image.format!='JPEG':
                raise ValueError('图像尺寸或格式不一致。')
            for x,y,w,h in sheet['boxes']:
                if min(x,y)<0 or min(w,h)<=0 or x+w>image.width or y+h>image.height:
                    raise ValueError('总览裁切坐标越界。')
            profile=describe(image, overview=True) if number==1 else None
        sheets.append(dict(path=(relative/sheet['file']).as_posix(),hash=sheet['sha256'],width=sheet['width'],
                           height=sheet['height'],boxes=sheet['boxes'],first=number,profile=profile))
        number+=len(sheet['boxes'])
    if number!=count+1:raise ValueError('总览未包含全部页面。')
    with closing(sqlite3.connect((root/'template-catalog.sqlite3').as_uri()+'?mode=rw',uri=True)) as db,db:
        snap=db.execute('SELECT max(snapshot) FROM organization').fetchone()[0]
        if resource is not None and version is None:
            raise ValueError('登记网盘原件须提供版本信息。')
        if resource is None:
            matches=db.execute('''SELECT resource_id FROM family_sources JOIN deck_families USING(family_id)
                WHERE snapshot=? AND pack_id=? AND source_sha256=? AND pages=?''',
                (snap,record['key'],record['sourceSha256'],count)).fetchall()
            if len(matches)!=1:raise ValueError('制作包缺少可验证的原件关联，请先登记原生页。')
            resource=matches[0][0]
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='family_sources'").fetchone():
            known=db.execute('''SELECT source_sha256,pages FROM family_sources JOIN deck_families USING(family_id)
                WHERE snapshot=? AND resource_id=?''',(snap,resource)).fetchone()
            if known and tuple(known)!=(record['sourceSha256'],count):
                raise ValueError('已登记的套系版本或页数与重导结果不符。')
        original=db.execute('SELECT bytes,updated_ms,cloud_hash FROM originals WHERE snapshot=? AND resource_id=?',(snap,resource)).fetchone()
        if not original or original[0]!=record['sourceBytes']:
            raise ValueError('快照与导出原件大小不符。')
        if version is not None and (version[:4]!=[resource,*original] or (version[4] and version[4]!=snap)
                or record['key']!='Q'+resource[:10].upper() or record.get('sourceVersion')!=version):
            raise ValueError('原件版本已变化，请先刷新快照。')
        db.execute('''CREATE TABLE IF NOT EXISTS rendered_overviews(
          snapshot INTEGER, resource_id TEXT, source_hash TEXT, page_count INTEGER, profile_revision INTEGER,
          sheets TEXT NOT NULL, PRIMARY KEY(snapshot,resource_id), FOREIGN KEY(snapshot,resource_id) REFERENCES originals)''')
        db.execute('INSERT OR REPLACE INTO rendered_overviews VALUES(?,?,?,?,?,?)',
            (snap,resource,record['sourceSha256'],count,REVISION,json.dumps(sheets,ensure_ascii=False)))
    return resource


def available(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='rendered_overviews'").fetchone():return {}
    root=Path(db.execute('PRAGMA database_list').fetchone()[2]).parent
    families={}
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='family_sources'").fetchone():
        families=dict(db.execute('''SELECT resource_id,source_sha256 FROM family_sources JOIN deck_families USING(family_id)
            WHERE snapshot=(SELECT max(snapshot) FROM organization)'''))
    base=(root/'exported-previews').resolve()
    def verified(row):
        rid,count,revision,raw,source=row
        try:
            if families.get(rid,source)!=source:return None
            parts=json.loads(raw)
            for index,sheet in enumerate(parts):
                path=_overview_path(base,sheet.pop('path'))
                if index==0:first=path
                if digest(path)!=sheet['hash']:raise ValueError('总览内容已变化')
            profile=parts[0].pop('profile')
            if revision!=REVISION:
                with Image.open(first) as image:profile=describe(image, overview=True)
            return rid,dict(count=count,sheets=parts,profile=profile,source=source)
        except (OSError,ValueError,KeyError,IndexError):
            return None
    # Keep the SQLite cursor on its owning thread. Hash all sheets, including
    # later segments, without serializing thousands of independent disk reads.
    rows=db.execute('''SELECT resource_id,page_count,profile_revision,sheets,source_hash
            FROM rendered_overviews WHERE snapshot=(SELECT max(snapshot) FROM organization)''')
    result={}
    with ThreadPoolExecutor(max_workers=6,thread_name_prefix='overview') as workers:
        for batch in batched(rows,128):
            result.update(pair for pair in workers.map(verified,batch) if pair is not None)
    return result


def overview_file(config,hash_value):
    root=directory(config).resolve().parent/'quark-client'
    with closing(sqlite3.connect((root/'template-catalog.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        row=db.execute("""SELECT json_extract(s.value,'$.path') FROM rendered_overviews o,json_each(o.sheets) s
            WHERE json_extract(s.value,'$.hash')=? AND o.snapshot=(SELECT max(snapshot) FROM organization)""",(hash_value,)).fetchone()
        if not row:raise ValueError('未登记该总览。')
        file=_asset(root,row[0])
        if digest(file)!=hash_value:raise ValueError('总览已变化，请重新导出。')
        return file
