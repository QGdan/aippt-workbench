"""批量发布模板总览，仅按 50 MB 上限及快闪、轮播、动态标记筛选。默认只读本机。"""
import argparse
from collections import defaultdict, Counter
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from contextlib import closing
from dataclasses import dataclass
from types import SimpleNamespace
import runpy
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import re
import time
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app/src'))
from pptflow.agent.mutation import FileLease, EnvironmentBusy, office_write
from pptflow.quark_gallery import SELECT
from pptflow.runtime import write_json, write_bytes
from pptflow.template_index import TemplateIndex, resource_id
from pptflow.template_inventory import quark_identity as identity
from pptflow.template_overview import register as register_local
from pptflow.quark_gallery import published_images

STORE = ROOT / '.aippt/quark-client'
CATALOG = STORE / 'template-catalog.sqlite3'
LOG = STORE / 'preview-publications'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def records(path):
    with Path(path).open(encoding='utf-8-sig') as stream:
        return [json.loads(line) for line in stream if line.strip()]


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def asset(row):
    return resource_id('quark:' + row['fid'])


@dataclass
class Plan:
    snap: int
    rid: str
    folder: str
    parent: str
    deck: str
    deck_size: int
    stamp: int
    source: str
    old_id: str
    old_size: int
    target: str
    old_folder: str
    old_name: str
    old_parent: str
    item: dict
    local: Path = None
    sha: str = ''
    sheets: tuple = ()
    topic: str = ''
    deferred: str = ''

    @property
    def code(self):
        return 'Q' + self.rid[:10].upper()


def inventory(codes):
    tree = read(STORE / 'ppt-tree-20261215.json')
    paths = defaultdict(list)
    for v in tree['completed'].values():
        paths[v['name']].append(v['artifact'])
    for name, path in read(STORE / 'topic-locations-20261215.json').items():
        paths[name].append(path)
    folders = {}
    def listing(folder):
        if folder not in folders:
            folders[folder] = {asset(r): r for path in paths[folder] for r in records(path)}
        return folders[folder]
    with closing(sqlite3.connect(CATALOG.as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        snap = db.execute('SELECT max(snapshot) FROM organization').fetchone()[0]
        published = published_images(db)
        versions = {r[0]:list(r) for r in db.execute('SELECT resource_id,bytes,updated_ms,cloud_hash FROM originals WHERE snapshot=?',(snap,))}
        used, targets, plans = set(), set(), []
        for row in db.execute(SELECT + ' ORDER BY o.resource_id'):
            rid = row['id']
            code = 'Q' + rid[:10].upper()
            if codes and code not in codes:
                continue
            if code in used:
                raise ValueError('编号重复')
            used.add(code)
            if rid in published:
                continue
            deck = Path(row['current'] or row['original'])
            folder = deck.parent.as_posix()
            original = listing(folder)[rid]
            target = deck.with_suffix('.jpg').name
            key = row['folder'], target.casefold()
            if (original['filename'] != deck.name or original['size'] != row['deckBytes'] or
                    identity(original['parent_fid']) != row['folder'] or key in targets or
                    deck.suffix.lower() not in ('.ppt','.pptx') or not original.get('updated_at')):
                raise ValueError(code+' 原件路径或版本冲突')
            targets.add(key)
            old_folder = old_name = old_parent = ''
            if row['imageId']:
                picture = Path(row['picture'])
                old_folder, old_name = picture.parent.as_posix(), picture.name
                image = listing(old_folder)[row['imageId']]
                if image['filename'] != old_name or image['size'] != row['imageBytes'] or picture.suffix.lower() not in ('.jpg','.jpeg','.png'):
                    raise ValueError(code+' 旧配图清单不符')
                old_parent = image['parent_fid']
            version = versions[rid]
            version.append(None if version[2] or version[3] else snap)
            item = dict(key=code, title=Path(row['title']).stem, ref=original['fid'], size=row['deckBytes'], version=version, name=deck.name)
            plans.append(Plan(snap,rid,folder,original['parent_fid'],deck.name,row['deckBytes'],original['updated_at'],'',
                              row['imageId'],row['imageBytes'],target,old_folder,old_name,old_parent,item,
                              topic=row['topic'], deferred=EXPORT['deferred_reason'](row['deckBytes'],row['original'],row['tags'])))
        if codes-used:
            raise ValueError('缺少编号 '+str(codes-used))
    return plans, len(published), records(tree['seed'])[0]['parent_fid']


class Client:
    def __init__(self, prompt):
        self.prompt = prompt
        self.folders = {}

    def call(self, action, *args, receipt=None):
        # The read operations have no cloud side effects. Never repeat a write with unknown outcome.
        if action not in ('browse','download'):
            return self.request(action,*args,receipt=receipt)
        for delay in (0,5,15,30,60):
            if delay:
                print('等待只读服务恢复',action,delay,'秒',flush=True)
                time.sleep(delay)
            try:
                return self.request(action,*args,receipt=receipt)
            except RuntimeError as exc:
                if delay==60 or STOP.exists() or not (
                        re.search('ENOTFOUND|EAI_AGAIN|ECONNRESET|ETIMEDOUT|EHOSTUNREACH|ENETUNREACH|self-signed certificate|status 412|网盘请求异常|服务器内部异常|网络异常|连接超时|文件列表第\\s*1\\s*页失败|502|503|504',str(exc),re.I) or
                        (action=='download' and ('请核对官方回执' in str(exc) or '下载操作失败' in str(exc)))):
                    raise
                if action=='download':
                    # A partial file must never be mistaken for a successful download.
                    dest=Path(args[args.index('--output-dir')+1])
                    if any(dest.iterdir()):raise

    def request(self, action, *args, receipt=None):
        cmd = [sys.executable, '-B', '-X', 'utf8', str(ROOT / 'workflow/quark-client.py'),
               '--session-input', self.prompt, action, *map(str, args)]
        proc = subprocess.run(cmd, capture_output=True)
        events = [json.loads(line) for line in proc.stdout.decode('utf8').splitlines() if line.strip()]
        result = next((e for e in reversed(events) if e.get('type') == 'result'), {})
        if receipt:
            write_json(receipt, result)
        notice = (result.get('notice') or {}).get('text')
        if notice:
            print(notice, flush=True)
        data = result.get('data') or {}
        if proc.returncode or result.get('code') != 0:
            raise RuntimeError(f'{action} 未成功。' + (result.get('msg') if action != 'rename' and result.get('msg') else '请核对官方回执'))
        return data

    def browse(self, parent):
        with TemporaryDirectory(dir=LOG) as tmp:
            data = self.call('browse', '--parent-fid', parent, '--all', '--task-dir', tmp)
            if data.get('hasMore') is not False or identity(data['parent_fid']) != identity(parent):
                raise ValueError('未取得指定目录的完整清单')
            rows = records(data['file_path'])
            if any(identity(r['parent_fid']) != identity(parent) for r in rows):
                raise ValueError('清单混入其他目录')
            return list({asset(r): r for r in rows}.values())

    def verify(self, row, sha):
        with TemporaryDirectory(dir=LOG) as tmp:
            data = self.call('download', '--fid', row['fid'], '--output-dir', tmp)
            path = Path(data['filePath']).resolve()
            if (path.parent != Path(tmp).resolve() or path.name != row['filename'] or
                    path.stat().st_size != row['size'] or digest(path) != sha):
                raise ValueError(f"{row['filename']} 回读与本机内容不一致")


def switch_cache(db, index, p, ref):
    """Retire only this image's unused labels and cache, never another template's."""
    item = db.execute('SELECT record FROM idx.resources WHERE id=?', (p.rid,)).fetchone()
    row = db.execute(SELECT + ' AND o.resource_id=?', (p.rid,)).fetchone()
    if not row or row['imageId'] != p.old_id or resource_id(row['deckRef']) != p.rid:
        raise ValueError('模板配对已经变化')
    record = json.loads(item[0]) if item else dict(id=p.rid, source='quark', title=row['title'],
        pptRef=row['deckRef'], folder=row['folder'], matchStatus='matched', candidateRefs=[],
        editable=None, adapted=False, templatePackId='')
    if item and resource_id(record.get('previewRef') or '') not in (p.old_id, resource_id(ref)):
        raise ValueError('本机另有配图，请核实后同步')
    previous = record.get('previewHash')
    data = p.local.read_bytes()
    if sha256(data).hexdigest() != p.sha:
        raise ValueError('本机总览哈希已变化')
    record.update(index.cache_preview(data), previewRef=ref, previewUrl='')
    db.execute('INSERT OR REPLACE INTO idx.resources VALUES(?,?,?)',
               (p.rid, json.dumps(record, ensure_ascii=False), time.time()))
    if row['evidence'] == '已有预览标签和文件线索':
        # Keep the archived classification, drop old picture-derived keywords and suggested wording.
        title = Path(p.deck).stem
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='family_sources'").fetchone():
            family = db.execute("""SELECT title FROM family_sources JOIN deck_families USING(family_id)
                            WHERE snapshot=? AND resource_id=?""",(p.snap,p.rid)).fetchone()
            if family:
                title = family[0].split(' · ')[0]
            elif row['current']:
                title = Path(row['original']).stem
        suggested = f"{row['topic']}_{title}_{p.code}{Path(p.deck).suffix}"
        db.execute("UPDATE organization SET tags='[]', evidence='原件重导及归档分类', suggested=? WHERE snapshot=? AND resource_id=?",
                   (suggested,p.snap,p.rid))
    if not previous or previous == record['previewHash'] or not re.fullmatch('[a-f0-9]{64}', previous):
        return None
    if db.execute("""SELECT 1 FROM idx.resources WHERE json_extract(record,'$.previewHash')=?
                     OR json_extract(record,'$.previewFile')=?""", (previous,previous+'.jpg')).fetchone():
        return None
    db.execute('DELETE FROM idx.labels WHERE hash=?', (previous,))
    if db.execute("SELECT 1 FROM idx.sqlite_master WHERE name='preview_profiles'").fetchone():
        db.execute('DELETE FROM idx.preview_profiles WHERE hash=?', (previous,))
    return index.root / 'previews' / (previous+'.jpg')


def sync_exports():
    """Refresh matching rows of the offline pair list and catalogue without rescanning the drive."""
    from pptflow.quark_gallery import published_images, cached
    with closing(sqlite3.connect(CATALOG.as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        snap = db.execute('SELECT max(snapshot) FROM organization').fetchone()[0]
        live = published_images(db)
        rows = {row['id']: row for row in db.execute(SELECT) if row['id'] in live}
    if not rows:
        return
    manifest = STORE / f'paired-{snap}.jsonl'
    if manifest.exists():
        pairs = records(manifest)
        known = {resource_id(v['pptRef']) for v in pairs}
        for rid in rows.keys()-known:
            row = rows[rid]
            pairs.append(dict(pptRef=row['deckRef'], folder=row['folder'], source='quark'))
        for item in pairs:
            rid = resource_id(item['pptRef'])
            if rid in rows:
                item.update(previewRef=live[rid]['imageRef'], matchBasis='原件重导', title=Path(rows[rid]['title']).stem)
        write_bytes(manifest, ''.join(json.dumps(item, ensure_ascii=False)+'\n' for item in pairs).encode())
    page = STORE / 'quark-library.html'
    if page.exists():
        text = page.read_text('utf8')
        start = text.index('const data=') + len('const data=')
        data, end = json.JSONDecoder().raw_decode(text, start)
        cache = cached(STORE.parent / 'template-index')
        targets = {row['original']: rid for rid, row in rows.items()}
        for item in data:
            rid = targets.get(item['origin'])
            if rid and ('Q'+rid[:10].upper()) in item['title']:
                picture, row = live[rid]['picture'], rows[rid]
                item.update(status='已关联', title=row['title'], tags=json.loads(row['tags']), evidence=row['evidence'],
                            reason='原件重导', preview=[picture], currentPreview=picture,
                            thumbnail=cache[rid][3] if rid in cache and cache[rid][0]==live[rid]['imageId'] else '')
        encoded = json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
        write_bytes(page, (text[:start] + encoded + text[end:]).encode())


def register(completed, sync=True):
    # Attach both catalogues to commit the published reference and current cache together.
    index = TemplateIndex(STORE.parent / 'template-index')
    obsolete = []
    with closing(sqlite3.connect(CATALOG.as_uri() + '?mode=rw', uri=True)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute('ATTACH DATABASE ? AS idx', (str(index.root / 'index.sqlite3'),))
        db.execute('BEGIN IMMEDIATE')
        db.execute('''CREATE TABLE IF NOT EXISTS published_overviews(
            snapshot INTEGER, resource_id TEXT, sheet_hash TEXT, path TEXT, ref TEXT,
            bytes INTEGER, updated_ms INTEGER, original_image_id TEXT, backup_path TEXT,
            PRIMARY KEY(snapshot,resource_id,sheet_hash))''')
        for p, old, new in completed:
            current = db.execute('''SELECT source_hash,json_extract(sheets,'$[0].hash') FROM rendered_overviews
                WHERE snapshot=? AND resource_id=? AND snapshot=(SELECT max(snapshot) FROM organization)''',
                (p.snap, p.rid)).fetchone()
            if not current or tuple(current) != (p.source, p.sha):
                raise ValueError('登记期间本机总览或快照已变化，请重新核对')
            backup = ''
            if old:
                backup = old['path']
                db.execute('INSERT OR REPLACE INTO archive_locations VALUES (?,?,?,?,?)',
                           (p.snap,p.old_id,backup,'quark:'+old['fid'],identity(old['parent_fid'])))
            db.execute('INSERT OR REPLACE INTO published_overviews VALUES (?,?,?,?,?,?,?,?,?)',
                       (p.snap, p.rid, p.sha, p.folder + '/' + p.target, 'quark:' + new['fid'],
                        new['size'], new['updated_at'], p.old_id, backup))
            obsolete.append(switch_cache(db, index, p, 'quark:' + new['fid']))
            db.execute('''CREATE TABLE IF NOT EXISTS published_sheets(snapshot INTEGER, resource_id TEXT,
                       sheet_hash TEXT, position INTEGER, path TEXT, ref TEXT, bytes INTEGER,
                       PRIMARY KEY(snapshot,resource_id,position))''')
            for number,(name,path,sha) in enumerate(p.sheets,1):
                remote = new['sheets'][name]
                db.execute('INSERT OR REPLACE INTO published_sheets VALUES(?,?,?,?,?,?,?)',
                           (p.snap,p.rid,sha,number,p.folder+'/'+name,'quark:'+remote['fid'],remote['size']))
    if sync:
        sync_exports()
    for file in filter(None, obsolete):
        if file.resolve().parent == index.root / 'previews' and not file.is_symlink():
            file.unlink(missing_ok=True)


EXPORT = runpy.run_path(str(ROOT / 'workflow/export-template-overviews.py'))
TRASH = '总览替换待清理_20261216'
STOP = LOG / 'pause'
PRIORITY = ('职场与汇报','教学答辩','竞赛路演','企业与产品','风格套系','行业与文化','图表与组件','活动与庆典')
FAILURES = LOG / 'source-errors.json'
RECHECK = LOG / 'archive' / 'motion-deferred-v1.json'
OPTIONS = SimpleNamespace(page=None,all_pages=False,columns=3,width=2048,pack=None,output=EXPORT['DEFAULT'])


def folder(client, name, parent):
    key = (identity(parent),name)
    if key not in client.folders:
        matches = [r for r in client.browse(parent) if r['filename']==name and str(r['file_type'])=='0']
        if len(matches)>1:raise ValueError('目录重名 '+name)
        client.folders[key] = (matches[0]['fid'] if matches else
                               client.call('create-folder','--dir-path',name,'--parent-fid',parent)['fid'])
    return client.folders[key]


def by_name(rows, name):
    matches = [r for r in rows if r['filename'].casefold() == name.casefold()]
    if len(matches)>1 or matches and (str(matches[0]['file_type'])!='1' or matches[0]['filename']!=name):
        raise ValueError('文件名冲突 '+name)
    return matches[0] if matches else None


def original(p, rows):
    r = by_name(rows,p.deck)
    if not r or (asset(r),r['size'],r['updated_at']) != (p.rid,p.deck_size,p.stamp):
        raise ValueError(p.code+' 原件身份、大小或时间已变化')
    p.item['ref'] = r['fid']


def prefetch(client,p,work):
    if STOP.exists():return None
    if p.deferred or p.deck_size>EXPORT['MAX_SOURCE_BYTES']:
        raise ValueError('不符合本轮范围')
    dest=work/p.code
    dest.mkdir()
    folder_path,stamp,reuse=EXPORT['output_info'](p.item,OPTIONS)
    if reuse:return dict(plan=p,folder=folder_path,reuse=True)
    started=time.perf_counter()
    data=client.call('download','--fid',p.item['ref'],'--output-dir',dest)
    download_seconds=time.perf_counter()-started
    source=Path(data['filePath']).resolve()
    if source.parent!=dest or source.name!=p.deck or source.stat().st_size!=p.deck_size:
        raise ValueError('下载的原件名称、大小或目录不符')
    return dict(plan=p,source=source,work=dest,sha=digest(source),folder=folder_path,stamp=stamp,reuse=False,
                timings=dict(downloadSeconds=round(download_seconds,3)))


@office_write
def render_group(inputs,work):
    jobs=[dict(key=j['plan'].code,source=str(j['source']),output=str(j['work'])) for j in inputs if not j['reuse']]
    if not jobs:return {}
    spec=work/'jobs.json'
    write_json(spec,jobs)
    cmd=['pwsh','-NoProfile','-File',str(EXPORT['WORKER']),'-BatchFile',str(spec),'-Width',str(OPTIONS.width)]
    proc=subprocess.run(cmd,capture_output=True,encoding='utf8',errors='replace',
                        env={**os.environ,'TEMP':str(work),'TMP':str(work)})
    if proc.returncode:
        if 'OFFICE_BUSY' in proc.stderr:raise EnvironmentBusy('已有 PowerPoint 会话')
        raise RuntimeError(proc.stderr.strip()[-600:] or 'PowerPoint 未完成批次')
    results=[json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    if [r['key'] for r in results]!=[j['key'] for j in jobs]:raise RuntimeError('PowerPoint 批次回执不全')
    return {r['key']:r for r in results}


def stitch(job,result):
    p=job['plan']
    path=job['folder']
    if not job['reuse']:
        if result.get('error'):raise ValueError(result['error'])
        if digest(job['source'])!=job['sha']:raise ValueError('导图期间源文件发生变化')
        EXPORT['finish_export'](p.item,OPTIONS,path,job['stamp'],job['work'],result['pages'],job['sha'])
    record=read(path/'manifest.json')
    p.source=record['sourceSha256']
    return path,record


def prepare(p,path,record):
    register_local(STORE,path,resource=p.rid,version=p.item['version'])
    p.sheets = tuple((p.target if i==0 else f'{Path(p.target).stem}_总览_{i+1:03d}.jpg',
                      path / sheet['file'],sheet['sha256']) for i,sheet in enumerate(record['files']))
    _,p.local,p.sha = p.sheets[0]
    print('已导出',p.code,len(record['slides']),'页',len(p.sheets),'张',flush=True)


def move(client, rows, dest, receipt):
    if not rows:
        return
    if len(rows)>100 or any(Path(r['filename']).suffix.lower() not in ('.jpg','.png','.jpeg') for r in rows):
        raise ValueError('仅移动已核对的图片')
    result = client.call('move',*[r['fid'] for r in rows],'--target-fid',dest,receipt=receipt)
    if identity(result['targetFid'])!=identity(dest) or set(map(identity,result['fids']))!={identity(r['fid']) for r in rows}:
        raise RuntimeError('移动回执未确认所有指定图片')


def upload(client, files, dest, receipt):
    with TemporaryDirectory(dir=LOG) as tmp:
        paths = []
        for name,source,sha in files:
            copy = Path(tmp) / name
            if copy.parent!=Path(tmp) or copy.exists() or any(c in name for c in '/\\:*?"<>|\r\n'):
                raise ValueError('总览文件名冲突')
            shutil.copyfile(source,copy)
            if digest(copy)!=sha:
                raise ValueError('图片内容已变化')
            paths.append(copy)
        client.call('upload',*paths,'--parent-fid',dest,receipt=receipt)


def settled(client, parent, expected):
    # Quark acknowledges a move before browse listings always show the result.
    for wait in (0, 1, 2, 4, 8, 15):
        if wait:
            time.sleep(wait)
        rows = client.browse(parent)
        if expected <= {asset(r) for r in rows}:
            return rows
    raise RuntimeError('夸克目录尚未反映已提交的移动，未重复写入')


def batch(client, entries, stagedir, clean, attempt):
    timings={}
    clock=time.perf_counter()
    if any(p.deferred or p.deck_size>EXPORT['MAX_SOURCE_BYTES'] for p in entries):
        raise ValueError('批次包含暂缓文稿')
    parent = entries[0].parent
    key = sha256(identity(parent).encode()).hexdigest()[:16]
    stage = folder(client,'新图_'+key,stagedir)
    staged = client.browse(stage)
    before = client.browse(parent)
    sources = {identity(parent):before}
    removed, old_dests, olds, ready, pending, verify_jobs = {}, {}, {}, {}, [], {}
    for p in entries:
        original(p,before)
        if p.old_id:
            source = identity(p.old_parent)
            if source not in sources:
                sources[source] = client.browse(p.old_parent)
            if source not in old_dests:
                sub = '旧图_'+sha256(source.encode()).hexdigest()[:16]
                dest = folder(client,sub,clean)
                old_dests[source] = dest, sub
                removed[source] = client.browse(dest)
            dest,sub = old_dests[source]
            old = next((r for r in sources[source] if asset(r)==p.old_id),None)
            gone = by_name(removed[source],p.old_name)
            if bool(old)==bool(gone) or asset(old or gone)!=p.old_id or (old or gone)['filename']!=p.old_name or (old or gone)['size']!=p.old_size:
                raise ValueError(p.code+' 旧图已变化或暂存目录重名')
            olds[p.rid] = (old,source,sub)
        for name,path,sha in p.sheets:
            dest_file = by_name([r for r in before if asset(r)!=p.old_id],name)
            src = by_name(staged,name)
            if src and dest_file:
                raise ValueError(p.code+' 暂存与目标同时存在，请核对')
            if dest_file or src:
                row=dest_file or src
                ready[name] = (row, bool(dest_file))
                verify_jobs[name]=(row,sha)
            else:
                pending.append((name,path,sha))
    timings['discoverSeconds']=round(time.perf_counter()-clock,3)
    if pending:
        clock=time.perf_counter()
        for start in range(0,len(pending),60):
            upload(client,pending[start:start+60],stage,attempt/f'upload-{start}.json')
        timings['uploadSeconds']=round(time.perf_counter()-clock,3)
        clock=time.perf_counter()
        for wait in (0,1,2,4,8,15):
            if wait: time.sleep(wait)
            staged = client.browse(stage)
            if {name for name,_,_ in pending} <= {r['filename'] for r in staged}:break
        for name,path,sha in pending:
            row = by_name(staged,name)
            if not row or row['size']!=path.stat().st_size:
                raise ValueError('未定位上传文件 '+name)
            ready[name] = row,False
            verify_jobs[name]=(row,sha)
        timings['uploadVisibilitySeconds']=round(time.perf_counter()-clock,3)
    clock=time.perf_counter()
    def verify_one(item):
        name,(row,sha)=item
        started=time.perf_counter();client.verify(row,sha)
        return name,round(time.perf_counter()-started,3)
    with ThreadPoolExecutor(max_workers=2) as verifier:
        verify_seconds=dict(verifier.map(verify_one,verify_jobs.items()))
    timings['readbackSeconds']=round(time.perf_counter()-clock,3)
    timings['readbackFileSeconds']=verify_seconds
    print('已回读新图',len(ready),'张，哈希一致',flush=True)
    if len(ready)!=sum(len(p.sheets) for p in entries):
        raise ValueError('新图重名')
    to_move = [r for r,exists in ready.values() if not exists]
    if STOP.exists():raise InterruptedError('切换前暂停，已上传的新图可复用')
    clock=time.perf_counter()
    for source,(dest,sub) in old_dests.items():
        old_rows = [old for old,folder_id,_ in olds.values() if old and folder_id==source]
        if old_rows:
            move(client,old_rows,dest,attempt/(sub+'.json'))
            removed[source] = settled(client,dest,{asset(r) for r in old_rows})
    timings['oldMoveAndSettleSeconds']=round(time.perf_counter()-clock,3)
    archived = {}
    for p in entries:
        if p.rid in olds:
            _,src,sub = olds[p.rid]
            old = by_name(removed[src],p.old_name)
            if not old or asset(old)!=p.old_id:
                raise ValueError('旧图移出结果未确认')
            archived[p.rid] = dict(old,path=f'ppt/{TRASH}/旧图/{sub}/{p.old_name}')
    clock=time.perf_counter()
    for start in range(0,len(to_move),100):
        move(client,to_move[start:start+100],parent,attempt/f'publish-{start}.json')
    timings['newMoveSeconds']=round(time.perf_counter()-clock,3)
    clock=time.perf_counter()
    final = settled(client,parent,{asset(r) for r,_ in ready.values()})
    timings['finalBrowseSeconds']=round(time.perf_counter()-clock,3)
    done = []
    for p in entries:
        original(p,final)
        for name,path,sha in p.sheets:
            row = by_name(final,name)
            if not row or asset(row)!=asset(ready[name][0]) or row['size']!=path.stat().st_size:
                raise RuntimeError('总览位置或身份未确认 '+name)
        remote = {name:by_name(final,name) for name,_,_ in p.sheets}
        done.append((p,archived.get(p.rid),dict(remote[p.target],sheets=remote)))
    clock=time.perf_counter();register(done,sync=False)
    timings['catalogRegisterSeconds']=round(time.perf_counter()-clock,3)
    timings['batchTotalSeconds']=round(sum(v for k,v in timings.items() if k.endswith('Seconds') and isinstance(v,(int,float))),3)
    write_json(attempt/'timings.json',timings)
    print('网盘与图库已同步',len(done),'份；耗时',json.dumps(timings,ensure_ascii=False,separators=(',',':')),flush=True)



def choose(plans):
    failures=read(FAILURES) if FAILURES.is_file() else {}
    recheck=set(read(RECHECK)) if RECHECK.is_file() else set()
    last=LOG/'progress.json'
    interrupted=set(read(last).get('publishing',[])) if last.is_file() else set()
    priority={topic:i for i,topic in enumerate(PRIORITY)}
    counts=Counter()
    active=[]
    for p in plans:
        if not p.deferred and failures.get(p.rid,{}).get('version')==[p.snap,p.deck_size,p.stamp]:
            p.deferred='failed'
        if p.deferred:
            counts[p.deferred]+=1
            continue
        active.append(p)
    active.sort(key=lambda p:(p.code not in interrupted,p.rid not in recheck,priority.get(p.topic,len(priority)),not p.folder.startswith('ppt/模板库 · '),p.folder,p.deck_size))
    groups=defaultdict(list)
    for p in active:groups[identity(p.parent)].append(p)
    return list(groups.values()),counts


def windows(groups, size, client, pool):
    # Exactly two raw batches can exist at a time. The producer only reads originals.
    for group in groups:
        if STOP.exists():return
        rows=client.browse(group[0].parent)
        for i in range(0,len(group),size):
            if STOP.exists():return
            entries=group[i:i+size]
            for p in entries:original(p,rows)
            work=EXPORT['CACHE']/os.urandom(16).hex()
            if work.resolve()!=work:raise ValueError('缓存目录已重定向')
            work.mkdir(parents=True)
            (work/'.owner').write_text(work.name,'ascii')
            yield work,[(p,pool.submit(prefetch,client,p,work)) for p in entries]


def run(args, groups, prior, root, counts):
    client=Client(args.session_input)
    state=dict(status='running',pid=os.getpid(),prior=prior,planned=sum(map(len,groups)),
               excludedLarge=counts['large'],excludedByLabel={k:counts[k] for k in EXPORT['EXCLUDED_LABELS']},
               completed=0,failed=[],current=[],publishing=[],renderedBatch=[],started=time.strftime('%Y-%m-%d %H:%M:%S'))
    failures=read(FAILURES) if FAILURES.is_file() else {}
    state['priorFailed']=counts['failed']
    state['filterRevision']=4
    guard=Lock()
    def save(**fields):
        with guard:
            state.update(fields)
            state.update(totalPublished=prior+state['completed'],updated=time.strftime('%Y-%m-%d %H:%M:%S'))
            write_json(LOG/'progress.json',state)
    if (LOG/'progress.json').exists():
        write_json(LOG/('progress-'+str(time.time_ns())+'.json'),read(LOG/'progress.json'))
    save(phase='准备')
    def publish(entries):
        if STOP.exists():return
        save(publishing=[p.code for p in entries])
        attempt=LOG/('publish-'+str(time.time_ns()))
        attempt.mkdir()
        write_json(attempt/'items.json',[p.code for p in entries])
        batch(client,entries,stage,clean,attempt)
        save(completed=state['completed']+len(entries),publishing=[])
        clock=time.perf_counter();sync_exports();elapsed=round(time.perf_counter()-clock,3)
        timing_path=attempt/'timings.json'
        if timing_path.is_file():
            timings=read(timing_path);timings['gallerySyncSeconds']=elapsed;write_json(timing_path,timings)
    def problem(p,error):
        msg=str(error).replace(p.item['ref'],'[private]')[:600]
        if 'OpenRead' in msg or 'GetEntry' in msg or 'Central Directory' in msg:
            failures[p.rid]=dict(version=[p.snap,p.deck_size,p.stamp],code=p.code,error=msg)
            write_json(FAILURES,failures)
        save(failed=[*state['failed'],dict(code=p.code,error=msg)])
        print('单份异常',p.code,msg,flush=True)
    try:
        base=folder(client,TRASH,root)
        clean=folder(client,'旧图',base)
        stage=folder(client,'新图中转',base)
        with ThreadPoolExecutor(2) as downloads, ThreadPoolExecutor(2) as images, ThreadPoolExecutor(1) as writer:
            queue=windows(groups,args.batch_size,client,downloads)
            current=next(queue,None)
            pending=None
            while current and not STOP.exists():
                work,tasks=current
                save(phase='预取原件',current=[p.code for p,_ in tasks],renderedBatch=[])
                inputs=[]
                prefetch_times={}
                for p,task in tasks:
                    try:
                        job=task.result()
                        if job:
                            inputs.append(job)
                            prefetch_times[p.code]=job.get('timings',{})
                    except ValueError as exc:problem(p,exc)
                if pending and pending.done():pending.result()
                if STOP.exists():break
                current=next(queue,None)
                save(phase='批内顺序导图')
                render_clock=time.perf_counter()
                while not STOP.exists():
                    try:
                        results=render_group(inputs,work)
                        prefetch_times['_renderGroupSeconds']=round(time.perf_counter()-render_clock,3)
                        break
                    except EnvironmentBusy:
                        save(phase='等待 PowerPoint 空闲')
                        time.sleep(3)
                        if pending and pending.done():pending.result()
                if STOP.exists():break
                save(phase='拼图与本机登记')
                jobs=[(j['plan'],images.submit(stitch,j,results.get(j['plan'].code))) for j in inputs]
                entries=[];stitch_seconds={};register_local_seconds={}
                for p,future in jobs:
                    try:
                        stitch_clock=time.perf_counter();output=future.result()
                        stitch_seconds[p.code]=round(time.perf_counter()-stitch_clock,3)
                        register_clock=time.perf_counter();prepare(p,*output)
                        register_local_seconds[p.code]=round(time.perf_counter()-register_clock,3)
                        entries.append(p)
                    except (OSError,ValueError,KeyError) as exc:problem(p,exc)
                EXPORT['clear_work'](work)
                save(phase='等待上一批发布',renderedBatch=[p.code for p in entries])
                if entries and not STOP.exists():
                    if pending:pending.result()
                    if not STOP.exists():
                        def publish_timed(batch_entries,details):
                            publish(batch_entries)
                            attempt=next((d for d in sorted(LOG.glob('publish-*'),key=lambda x:x.stat().st_mtime,reverse=True)
                                          if (d/'items.json').is_file() and read(d/'items.json')==[p.code for p in batch_entries]),None)
                            if attempt and (attempt/'timings.json').is_file():
                                data=read(attempt/'timings.json');data.update(details);write_json(attempt/'timings.json',data)
                        details={'downloadPerFileSeconds':prefetch_times,
                                 'stitchPerFileSeconds':stitch_seconds,
                                 'localRegisterPerFileSeconds':register_local_seconds}
                        pending=writer.submit(publish_timed,entries,details)
            save(phase='完成当前发布',current=[])
            if pending:pending.result()
        status='paused' if STOP.exists() else 'partial' if state['failed'] else 'completed'
        save(status=status,phase='已暂停' if STOP.exists() else '本轮队列结束',renderedBatch=[])
    except BaseException as exc:
        save(status='paused',error=str(exc)[:900])
        raise
    finally:
        # No worker is using these folders once the executors have drained.
        EXPORT['cleanup_pending']()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    scope=parser.add_mutually_exclusive_group()
    scope.add_argument('--code',action='append',type=str.upper)
    scope.add_argument('--all',action='store_true')
    parser.add_argument('--run',action='store_true')
    parser.add_argument('--session-input')
    parser.add_argument('--batch-size',type=int,default=5)
    args=parser.parse_args()
    if args.run and (not args.session_input or not (args.code or args.all)):
        parser.error('执行需使用 --all 或 --code 并附上 --session-input')
    if not 1<=args.batch_size<=100:parser.error('每次转移 1 到 100 份')
    plans,prior,root=inventory(set(args.code or []))
    groups,counts=choose(plans)
    print('已发布',prior,'暂缓大文件',counts['large'],'另按标记暂缓',{k:counts[k] for k in EXPORT['EXCLUDED_LABELS']},'历史异常',counts['failed'],
          '候选',sum(map(len,groups)),'原件字节',sum(p.deck_size for group in groups for p in group),
          '目录',len(groups),flush=True)
    if not args.run or not groups:return
    if STOP.exists():raise SystemExit('任务处于暂停状态')
    LOG.mkdir(parents=True,exist_ok=True)
    with FileLease(LOG/'publish.lock'), FileLease(ROOT/'tmp/ppt-overview.lock'):
        EXPORT['cleanup_pending']()
        run(args,groups,prior,root,counts)


if __name__=='__main__':main()
