"""单条配图复核。按稳定资源与版本保存本地证据和可撤销结论，保留原始匹配。"""
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sqlite3
from zipfile import BadZipFile, ZipFile

from PIL import Image, ImageOps

from .runtime import write_bytes
from .template_index import directory
from .template_sources import embedded


SCHEMA = '''
CREATE TABLE IF NOT EXISTS review_materials(
    rid TEXT, iid TEXT, signature TEXT, kind TEXT, source_hash TEXT, image_hash TEXT,
    PRIMARY KEY(rid,iid,signature,kind));
CREATE TABLE IF NOT EXISTS review_events(
    event_id INTEGER PRIMARY KEY, rid TEXT NOT NULL, iid TEXT NOT NULL, signature TEXT NOT NULL,
    action TEXT NOT NULL, decision TEXT NOT NULL, prior INTEGER, cover_hash TEXT, picture_hash TEXT,
    created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS review_event_lookup ON review_events(rid,iid,event_id);
'''


def ensure_schema(db):
    db.executescript(SCHEMA)
    columns = {r[1] for r in db.execute('PRAGMA table_info(images)')}
    for name,kind in [('updated_ms','INTEGER'),('cloud_hash','TEXT')]:
        if name not in columns:
            db.execute(f'ALTER TABLE images ADD COLUMN {name} {kind}')


def signature(values):
    return sha256(json.dumps(values,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()


def decisions(db,snapshot=None):
    """Resolve candidates on this snapshot only. Changed sources keep their history but lose approval."""
    tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'review_events' not in tables:
        return {}
    if snapshot is None:
        snapshot=db.execute('SELECT max(snapshot) FROM organization').fetchone()[0]
    evidence_root=Path(db.execute('PRAGMA database_list').fetchone()[2]).parent
    sources={}
    native_covers={}
    if 'family_sources' in tables:
        for rid,source in db.execute('SELECT resource_id,source_sha256 FROM family_sources JOIN deck_families USING(family_id) WHERE snapshot=?',(snapshot,)):
            sources[rid]=source
        for rid,kind,digest in db.execute("""SELECT resource_id,kind,hash FROM family_sources JOIN visual_assets USING(family_id)
                    WHERE snapshot=? AND ((page=1 AND kind='powerpoint') OR kind='embedded') ORDER BY page""",(snapshot,)):
            if (evidence_root/'native-previews'/(digest+'.png')).is_file():
                native_covers[rid]=(kind,digest)
    images=defaultdict(list)
    for path,iid,size,updated,cloud in db.execute('SELECT path,image_id,bytes,updated_ms,cloud_hash FROM images WHERE snapshot=?',(snapshot,)):
        images[path].append((iid,size,updated,cloud))
    latest={(rid,iid):(event,version,decision,cover,picture) for rid,iid,event,version,decision,cover,picture in db.execute('''
        SELECT rid,iid,event_id,signature,decision,cover_hash,picture_hash FROM review_events
        WHERE event_id IN (SELECT max(event_id) FROM review_events GROUP BY rid,iid)''')}
    materials=defaultdict(dict)
    for rid,iid,version,kind,source,image in db.execute('SELECT * FROM review_materials'):
        materials[rid,iid,version][kind]=(source,image)
    claimed={iid:rid for rid,iid in db.execute("SELECT resource_id,image_id FROM preview_links WHERE snapshot=? AND basis!='待核对'",(snapshot,))}
    result={}
    for rid,details,size,updated,cloud in db.execute('''SELECT t.resource_id,t.details,r.bytes,r.updated_ms,r.cloud_hash
            FROM template_review t JOIN originals r USING(snapshot,resource_id) WHERE t.snapshot=?''',(snapshot,)):
        info=json.loads(details)
        paths=info['candidates'] or info['suggestions']
        choices=[]
        for path in dict.fromkeys(paths):
            if len(images[path])!=1:
                continue
            iid,n,stamp,digest=images[path][0]
            version=signature([rid,size,updated,cloud,iid,n,stamp,digest,
                               snapshot if (not updated and not cloud) or (not stamp and not digest) else None,
                               sources.get(rid),native_covers.get(rid)])
            item=materials[rid,iid,version]
            cover,cover_image=item.get('deck',(None,None))
            picture,picture_image=item.get('picture',(None,None))
            for kind,digest_value in [('deck',cover_image),('picture',picture_image)]:
                if digest_value and not (evidence_root/'review-previews'/(digest_value+'.jpg')).is_file():
                    if kind=='deck':cover,cover_image=None,None
                    else:picture,picture_image=None,None
            event,old,decision,prior_cover,prior_picture=latest.get((rid,iid),(0,version,'open',None,None))
            stale=decision!='open' and (old!=version or prior_cover!=(sources.get(rid) if rid in native_covers else cover) or prior_picture!=picture)
            if stale or (decision=='approved' and (not picture_image or not (cover_image or rid in native_covers))):
                decision='stale'
            choices.append(dict(id=iid,path=path,size=n,version=version,event=event,decision=decision,
                                deck=cover_image,picture=picture_image,hasNative=rid in sources,nativeCover=native_covers.get(rid),
                                conflict=iid in claimed and claimed[iid]!=rid))
        if choices:
            result[rid]=choices
    # A changed directory may place the same image alongside another original.
    for rid,choices in result.items():
        for choice in choices:
            if choice['decision']=='approved' and not choice['conflict']:
                claimed.setdefault(choice['id'],rid)
    for rid,choices in result.items():
        multiple=sum(c['decision']=='approved' for c in choices)>1
        for choice in choices:
            choice['conflict']=claimed.get(choice['id'],rid)!=rid
            if (multiple or choice['conflict']) and choice['decision']=='approved':
                choice['decision']='stale'
    return result


def selected(choices):
    return next((choice for choice in choices if choice['decision']=='approved'),None)


def _convert(data,kind):
    try:
        if kind=='deck':
            with ZipFile(BytesIO(data)) as archive:
                if 'ppt/presentation.xml' not in archive.namelist():
                    raise ValueError('文件不是有效的 PPTX 演示文稿。')
                if any(i.file_size>16*1024*1024 for i in archive.infolist() if i.filename.lower().startswith('docprops/thumbnail.')):
                    raise ValueError('内置图过大，请改用已登记的原生封面。')
            data=embedded(data)
            if not data:
                raise ValueError('此 PPTX 没有可用内置图，请先用原生预览工具导出第 1 页。')
        with Image.open(BytesIO(data)) as image:
            if image.format not in ('JPEG','PNG','WEBP'):
                raise ValueError('只支持 JPG、PNG 或 WebP 配图。')
            thumb=ImageOps.exif_transpose(image).convert('RGB')
            thumb.thumbnail((1920,1920))
            out=BytesIO()
            thumb.save(out,'JPEG',quality=90)
            return out.getvalue()
    except (BadZipFile,OSError,Image.DecompressionBombError,RuntimeError) as exc:
        raise ValueError('文件无法读取，请核对原件或图片格式。') from exc


def operate(config,body,*,data=None,filename=''):
    if not isinstance(body,dict):
        raise ValueError('请选定一条候选。')
    rid,iid,action=(body.get(k) for k in ('id','candidate','action'))
    if not all(isinstance(i,str) and re.fullmatch('[a-f0-9]{32}',i) for i in (rid,iid)):
        raise ValueError('请选定文稿和配图。')
    root=directory(config).resolve().parent/'quark-client'
    with closing(sqlite3.connect((root/'template-catalog.sqlite3').as_uri()+'?mode=rw',uri=True)) as db,db:
        db.execute('BEGIN IMMEDIATE')
        choices=decisions(db).get(rid,[])
        item=next((c for c in choices if c['id']==iid),None)
        if not item or body.get('version')!=item['version'] or body.get('event')!=item['event']:
            raise ValueError('清单或复核状态已变化，请刷新后重新核对。')
        version=item['version']
        if body.get('deck')!=item['deck'] or body.get('picture')!=item['picture']:
            raise ValueError('对照图已发生变化，请刷新后重新核对。')
        if data is not None:
            if item['decision']=='approved':
                raise ValueError('已确认的配对请先撤销，才能更换复核材料。')
            if action not in ('deck','picture'):
                raise ValueError('请选择 PPTX 或配图。')
            name,size=db.execute('''SELECT filename,bytes FROM originals WHERE snapshot=(SELECT max(snapshot) FROM organization)
                                  AND resource_id=?''',(rid,)).fetchone()
            if action=='picture':
                name,size=Path(item['path']).name,item['size']
            elif not name.lower().endswith('.pptx') or item['nativeCover']:
                raise ValueError('请使用已登记的原生封面。')
            if filename!=name or size!=len(data):
                raise ValueError('文件名或大小与本条记录不一致，请核对网盘目录与版本。')
            preview=_convert(data,action)
            source_hash=sha256(data).hexdigest()
            digest=sha256(preview).hexdigest()
            write_bytes(root/'review-previews'/(digest+'.jpg'),preview)
            db.execute('INSERT OR REPLACE INTO review_materials VALUES(?,?,?,?,?,?)',
                       (rid,iid,version,action,source_hash,digest))
        else:
            if action not in ('approved','rejected','deferred','undo'):
                raise ValueError('未知的复核操作。')
            files={kind:source for kind,source in db.execute('SELECT kind,source_hash FROM review_materials WHERE rid=? AND iid=? AND signature=?',(rid,iid,version))}
            cover=files.get('deck')
            if item['nativeCover']:
                cover=db.execute('''SELECT f.source_sha256 FROM family_sources s JOIN deck_families f USING(family_id)
                    WHERE s.snapshot=(SELECT max(snapshot) FROM organization) AND s.resource_id=?''',(rid,)).fetchone()[0]
            if action==item['decision']:
                raise ValueError('当前结论已保存。')
            if action=='approved':
                if item['conflict'] or any(c['decision']=='approved' and c['id']!=iid for c in choices):
                    raise ValueError('已有关联冲突，请先核对或撤销原配对。')
                if not cover or not item['picture'] or not (item['deck'] or item['nativeCover']):
                    raise ValueError('确认前请先对照封面和候选图。')
                cover_file=(root/'native-previews'/(item['nativeCover'][1]+'.png') if item['nativeCover'] else
                            root/'review-previews'/(item['deck']+'.jpg'))
                for file in (cover_file,root/'review-previews'/(item['picture']+'.jpg')):
                    if not file.is_file() or sha256(file.read_bytes()).hexdigest()!=file.stem:
                        raise ValueError('本地对照图缺失或已变化，请重新提供。')
            prior=item['event'] if item['decision'] not in ('open','stale') else None
            decision=action
            picture=files.get('picture')
            if action=='undo':
                if not prior:
                    raise ValueError('没有可撤销的结论。')
                previous=db.execute('SELECT prior FROM review_events WHERE event_id=?',(prior,)).fetchone()[0]
                decision,prior,cover,picture=('open',None,None,None) if not previous else db.execute(
                    'SELECT decision,prior,cover_hash,picture_hash FROM review_events WHERE event_id=?',(previous,)).fetchone()
            if decision=='approved' and action=='undo' and (item['conflict'] or any(
                    c['decision']=='approved' and c['id']!=iid for c in choices)):
                raise ValueError('另一配对已生效，请先撤销那条配对。')
            db.execute('INSERT INTO review_events(rid,iid,signature,action,decision,prior,cover_hash,picture_hash) VALUES(?,?,?,?,?,?,?,?)',
                       (rid,iid,version,action,decision,prior,cover,picture))
        return dict(choices=decisions(db)[rid],cloudChanged=False)


def material_path(config,digest):
    root=directory(config).resolve().parent/'quark-client'
    if not re.fullmatch('[0-9a-f]{64}',digest):
        raise ValueError('无效的复核图。')
    with closing(sqlite3.connect((root/'template-catalog.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        if not db.execute('SELECT 1 FROM review_materials WHERE image_hash=?',(digest,)).fetchone():
            raise ValueError('未登记的复核图片。')
    path=root/'review-previews'/(digest+'.jpg')
    if not path.is_file() or sha256(path.read_bytes()).hexdigest()!=digest:
        raise ValueError('本地复核图缺失或已修改。')
    return path
