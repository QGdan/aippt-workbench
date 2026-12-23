"""统一原件、套系、单页、声明模块与原生预览的来源，保留原件版本。"""
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sqlite3
import subprocess
from uuid import uuid4
from zipfile import ZipFile

from PIL import Image
from pptx import Presentation

from .office_bridge import walk_native_shapes
from .runtime import APP, write_bytes
from .template_index import directory
from .template_library import manifests, pack_folder

SCHEMA = '''
CREATE TABLE IF NOT EXISTS deck_families(
    family_id TEXT PRIMARY KEY, source_sha256 TEXT NOT NULL, pack_id TEXT NOT NULL, revision INTEGER NOT NULL,
    title TEXT NOT NULL, pages INTEGER NOT NULL, width_pt REAL NOT NULL, height_pt REAL NOT NULL);
CREATE TABLE IF NOT EXISTS family_sources(
    snapshot INTEGER, resource_id TEXT, family_id TEXT NOT NULL REFERENCES deck_families,
    PRIMARY KEY(snapshot,resource_id), FOREIGN KEY(snapshot,resource_id) REFERENCES originals);
CREATE TABLE IF NOT EXISTS deck_pages(
    family_id TEXT REFERENCES deck_families, page INTEGER, slide_id INTEGER NOT NULL, role TEXT NOT NULL,
    layout_part TEXT, master_part TEXT, PRIMARY KEY(family_id,page));
CREATE TABLE IF NOT EXISTS native_objects(
    family_id TEXT, page INTEGER, object_path TEXT, kind TEXT, box_pt TEXT, slot_role TEXT,
    PRIMARY KEY(family_id,page,object_path), FOREIGN KEY(family_id,page) REFERENCES deck_pages);
CREATE TABLE IF NOT EXISTS page_modules(
    family_id TEXT, page INTEGER, module_id TEXT, role TEXT, object_paths TEXT NOT NULL,
    background_dependency TEXT NOT NULL CHECK(background_dependency IN ('same-family-only','independent')),
    PRIMARY KEY(family_id,page,module_id), FOREIGN KEY(family_id,page) REFERENCES deck_pages);
CREATE TABLE IF NOT EXISTS visual_assets(
    family_id TEXT REFERENCES deck_families, page INTEGER, kind TEXT, hash TEXT NOT NULL,
    width INTEGER, height INTEGER, evidence TEXT, PRIMARY KEY(family_id,page,kind));
'''


def embedded(data):
    """Return a package-level thumbnail if present. It is not proof of any page number."""
    with ZipFile(BytesIO(data)) as archive:
        for name in archive.namelist():
            if not re.fullmatch(r'docProps/thumbnail\.(?:jpe?g|png)',name,re.I):
                continue
            try:
                with Image.open(BytesIO(archive.read(name))) as image:
                    out = BytesIO()
                    image.convert('RGB').save(out,format='PNG')
                    return out.getvalue()
            except OSError:
                continue
    return None


def export_one(source, folder, page, width):
    folder.mkdir(exist_ok=True,parents=True)
    output = folder/(uuid4().hex+'.png')
    try:
        args = ['pwsh','-NoProfile','-File',str(APP/'scripts/export-template-page.ps1'),
                '-InputPptx',str(source),'-OutputPng',str(output),'-Page',str(page),'-Width',str(width)]
        process = subprocess.run(args,capture_output=True,text=True,encoding='utf8',errors='replace')
        if process.returncode:
            raise ValueError(process.stderr.strip() or 'PowerPoint 未完成导图')
        return output.read_bytes(),json.loads(process.stdout)
    finally:
        output.unlink(missing_ok=True)


def store_visual(db, folder, family, number, kind, data, evidence):
    fingerprint = sha256(data).hexdigest()
    with Image.open(BytesIO(data)) as image:
        w,h = image.size
        image.verify()
    if kind=='powerpoint' and (w,h)!=(evidence['width'],evidence['height']):
        raise ValueError('导出尺寸与回执不符')
    path = folder/(fingerprint+'.png')
    if not path.is_file() or sha256(path.read_bytes()).hexdigest()!=fingerprint:
        write_bytes(path,data)
    db.execute('INSERT OR REPLACE INTO visual_assets VALUES(?,?,?,?,?,?,?)',
               (family,number,kind,fingerprint,w,h,json.dumps(evidence)))
    return dict(kind=kind,width=w,height=h,sha256=fingerprint)


def resolve_source(index, pack_id, code, local_file):
    if pack_id:
        pack = next((p for p in manifests() if p['id']==pack_id and p.get('mode')=='native-pptx'),None)
        if not pack:
            raise ValueError('请选择已登记原版包')
        source = (pack_folder(pack_id)/pack['nativePptx']).resolve()
        with closing(sqlite3.connect((index/'index.sqlite3').as_uri()+'?mode=ro',uri=True)) as previews:
            resources = previews.execute("""SELECT id FROM resources WHERE json_extract(record,'$.source')='quark'
                AND json_extract(record,'$.templatePackId')=?""",(pack_id,)).fetchall()
        if len(resources)!=1:
            raise ValueError('需要唯一的原件关联，不能用名称猜测来源')
        return resources[0][0],source,pack
    if not code or not re.fullmatch(r'Q[0-9A-Fa-f]{10}',code) or not local_file:
        raise ValueError('请提供图库 Q 编号和对应的本机 PPTX 原件。')
    source = Path(local_file).resolve()
    if source.suffix.lower()!='.pptx' or not source.is_file():
        raise ValueError('仅支持可读取的 PPTX 文件。旧 PPT 需先独立核对转换副本。')
    root = index.parent/'quark-client'
    with closing(sqlite3.connect((root/'template-catalog.sqlite3').as_uri()+'?mode=ro',uri=True)) as db:
        matches = db.execute("""SELECT o.resource_id,o.path,a.path FROM organization o
            LEFT JOIN archive_locations a ON a.snapshot=o.snapshot AND a.asset_id=o.resource_id
            WHERE o.snapshot=(SELECT max(snapshot) FROM organization) AND substr(o.resource_id,1,10)=?""",
            (code[1:].lower(),)).fetchall()
    if len(matches)!=1 or source.name not in {Path(name).name for name in matches[0][1:] if name}:
        raise ValueError('编号或原件名与清单不一致，未登记。')
    rid = matches[0][0]
    return rid,source,dict(id='local-'+rid,revision=1,title=source.stem)


def prepare(config, pack_id, number, render=False, width=1920, *, code=None, local_file=None):
    index = directory(config).resolve()
    root = index.parent/'quark-client'
    rid,source,pack = resolve_source(index,pack_id,code,local_file)
    data = source.read_bytes()
    fingerprint = sha256(data).hexdigest()
    if pack_id and (fingerprint!=pack['provenance'].get('sourceSha256') or not pack['provenance'].get('originalUnmodified')):
        raise ValueError('原件与已登记来源不一致')
    family = sha256(f"{pack['id']}:{pack['revision']}:{fingerprint}".encode()).hexdigest()[:32]
    deck = Presentation(BytesIO(data))
    if not 1<=number<=len(deck.slides):
        raise ValueError('页号超出原件范围')
    slide = deck.slides[number-1]
    profile = next((v for v in pack.get('adaptation',{}).get('pages',[]) if v['sourceSlide']==number),{})
    role = profile.get('role','待审核')
    slots = dict(profile.get('textRoles',{}))
    for picture in profile.get('pictureSlots',[]):
        slots[str(picture['shapeId'])]='picture'
    objects,allowed = [],[]
    for shape,path,_,bounds in walk_native_shapes(slide.shapes):
        obj_path = '/'.join(map(str,path))
        slot = slots.get(str(shape.shape_id))
        if slot:
            allowed.append(obj_path)
        box = [round(x,2) for x in bounds] if bounds is not None else None
        objects.append((family,number,obj_path,str(shape.shape_type),json.dumps(box),slot))
    if len(slots)!=len(allowed):
        raise ValueError('已声明对象与原页不一致')
    folder = root/'native-previews'
    assets = []
    with closing(sqlite3.connect((root/'template-catalog.sqlite3').as_uri()+'?mode=rw',uri=True)) as db:
        db.execute('PRAGMA foreign_keys=ON')
        snap = db.execute('SELECT max(snapshot) FROM organization').fetchone()[0]
        info = db.execute('SELECT bytes FROM originals WHERE snapshot=? AND resource_id=?',(snap,rid)).fetchone()
        if not info or info[0]!=len(data):
            raise ValueError('本地包与快照原件大小不一致，需重新核对')
        if not pack_id and db.execute("SELECT 1 FROM sqlite_master WHERE name='family_sources'").fetchone():
            prior = db.execute('SELECT family_id FROM family_sources WHERE snapshot=? AND resource_id=?',(snap,rid)).fetchone()
            if prior and prior[0]!=family:
                raise ValueError('当前快照已有其他原件或制作包关联，请核对原件版本。')
        thumb = embedded(data)
        rendered = export_one(source,folder,number,width) if render else None
        if rendered and (rendered[1]['slideId']!=slide.slide_id or rendered[1]['page']!=number):
            raise ValueError('PowerPoint 的页标识与原件不符')
        if sha256(source.read_bytes()).hexdigest()!=fingerprint:
            raise ValueError('处理时原件发生变化，请重新核对')
        db.executescript(SCHEMA)
        with db:
            db.execute('INSERT OR IGNORE INTO deck_families VALUES(?,?,?,?,?,?,?,?)',
                       (family,fingerprint,pack['id'],pack['revision'],pack['title'],len(deck.slides),deck.slide_width.pt,deck.slide_height.pt))
            db.execute('INSERT OR REPLACE INTO family_sources VALUES(?,?,?)',(snap,rid,family))
            db.execute('INSERT OR IGNORE INTO deck_pages VALUES(?,?,?,?,?,?)',
                       (family,number,slide.slide_id,role,str(slide.slide_layout.part.partname),str(slide.slide_layout.slide_master.part.partname)))
            db.executemany('INSERT OR REPLACE INTO native_objects VALUES(?,?,?,?,?,?)',objects)
            if allowed:
                db.execute('INSERT OR IGNORE INTO page_modules VALUES(?,?,?,?,?,?)',
                           (family,number,'declared-slots',role,json.dumps(allowed),'same-family-only'))
            if thumb:
                assets.append(store_visual(db,folder,family,0,'embedded',thumb,dict(source='docProps')))
            if rendered:
                assets.append(store_visual(db,folder,family,number,'powerpoint',*rendered))
    return dict(pack=pack_id,resource=rid,page=number,role=role,deckPages=len(deck.slides),nativeObjects=len(objects),
                declaredSlots=len(allowed),assets=assets,sourceSha256=fingerprint)


def gallery_pages(db):
    result = {}
    for rid,pack,title,count,page,role,objects,slots in db.execute('''SELECT s.resource_id,f.pack_id,f.title,f.pages,p.page,p.role,
        count(n.object_path),count(n.slot_role) FROM family_sources s JOIN deck_families f USING(family_id)
        JOIN deck_pages p USING(family_id) LEFT JOIN native_objects n USING(family_id,page)
        WHERE s.snapshot=(SELECT max(snapshot) FROM organization) GROUP BY s.resource_id,p.page'''):
        result.setdefault(rid,dict(pack=pack,title=title,pages=count,registered=not pack.startswith('local-'),inspected=[],assets=[]))['inspected'].append(
            dict(page=page,role=role,objects=objects,slots=slots))
    for rid,page,path,role,box in db.execute("""SELECT s.resource_id,n.page,n.object_path,n.slot_role,n.box_pt
        FROM family_sources s JOIN native_objects n USING(family_id) WHERE n.slot_role IS NOT NULL
        AND s.snapshot=(SELECT max(snapshot) FROM organization) ORDER BY n.page,n.object_path"""):
        selected = next(i for i in result[rid]['inspected'] if i['page']==page)
        selected.setdefault('declared',[]).append(dict(path=path,role=role,box=json.loads(box)))
    for rid,page,kind,digest,w,h in db.execute('''SELECT s.resource_id,v.page,v.kind,v.hash,v.width,v.height
        FROM family_sources s JOIN visual_assets v USING(family_id) WHERE s.snapshot=(SELECT max(snapshot) FROM organization)
        ORDER BY page DESC'''):
        if rid in result:
            result[rid]['assets'].append(dict(page=page,kind=kind,hash=digest,width=w,height=h))
    return result


def native_preview(config, digest):
    root = directory(config).parent/'quark-client'
    if not re.fullmatch('[a-f0-9]{64}',digest):
        raise ValueError('原生预览不存在')
    with closing(sqlite3.connect((root/'template-catalog.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)) as db:
        if not db.execute('SELECT 1 FROM visual_assets WHERE hash=?',(digest,)).fetchone():
            raise ValueError('原生预览未登记')
    return root/'native-previews'/(digest+'.png')
