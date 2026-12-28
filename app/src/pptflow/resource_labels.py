"""只读接收已经封存的视觉证据。按原件和页框核对，在资源库内增量更新检索字段。"""
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import re
import sqlite3
import zlib

from .runtime import APP, read_json

STAGE = APP.parent/'annotation-workflow/runs/snapshot2-v1/stage.sqlite3'
TERMS = read_json(APP/'config/resource-terms.json')
PAGE_FIELDS = ('role','relation','visualFootprint','backgroundDependency','paletteCompatibility',
               'slots','objects','qualityEvidence')
FAMILY_FIELDS = ('scene','audience','style','palette','canvas','visualGrammar','typography','quality')
class RebuildRequired(ValueError):
    """A new receipt may change the winner. Never rebind an existing deck to another source."""


def metadata(db):
    return {k:json.loads(v) for k,v in db.execute('SELECT key,value FROM metadata')}


def _stage_changes(stage, meta):
    # Hold the stage read lock for the list of completed jobs only. Never reserve a worker.
    stage.execute('BEGIN')
    try:
        source = dict(stage.execute("SELECT k,v FROM meta WHERE k IN ('snapshot','manifest_id','byte_hash')"))
        if int(source['snapshot'])!=meta['snapshot'] or source['byte_hash']!='1':
            raise ValueError('标注与资源库的快照或总览校验状态不符。')
        top = stage.execute('SELECT coalesce(max(seq),0) FROM history').fetchone()[0]
        last = meta.get('stageRevision',0)
        done = {s for s, in stage.execute('SELECT source FROM jobs WHERE done=1')}
        if meta.get('manifest')!=source['manifest_id'] or top<last:
            changes = done
        else:
            changes = {s for s, in stage.execute('SELECT DISTINCT source FROM history WHERE seq>?',(last,))}
        return source['manifest_id'],top,done,changes
    finally:
        stage.rollback()


def corrections(stage_path,manifest,revision):
    """Use only the completed handoff for this manifest. Leave the underlying jobs untouched."""
    folder = stage_path.parent/'closeout-derived'
    if not folder.is_dir():
        return {},{}
    base = stage_path.parents[2].resolve()
    def checked(path,digest):
        path = (base/path).resolve()
        if not path.is_relative_to(base):
            raise ValueError('修正清单引用超出标记目录。')
        data = path.read_bytes()
        if sha256(data).hexdigest()!=digest:
            raise ValueError('收尾修正文件与回执不一致。')
        return data
    for path in sorted(folder.glob('*/receipt.json'),key=lambda p:p.stat().st_mtime_ns,reverse=True):
        receipt = read_json(path)
        if (receipt.get('version')!='dot-closeout-derived/1' or receipt.get('partial') is not False
                or receipt.get('manifest_id')!=manifest or receipt.get('digest')!=path.parent.name):
            continue
        digest = receipt['overlay_manifest_sha256']
        spec = json.loads(checked(receipt['overlay_manifest'],digest))
        if (spec.get('version')!='dot-closeout-overlay/1' or spec['manifest_id']!=manifest
                or spec['main_digest']!=receipt['base_digest'] or spec['base_rows']['audit-events']!=revision):
            continue
        batches = defaultdict(dict)
        for change in spec['overrides']:
            batches[change['correction_export']][change['source_sha256']] = change
        corrected = {}
        for batch,sources in batches.items():
            for name in ('families','pages'):
                hashes = {v['files_sha256'][name] for v in sources.values()}
                if len(hashes)!=1:
                    raise ValueError('同批修正回执的文件摘要不一致。')
                lines = checked(Path(batch)/(name+'.jsonl'),hashes.pop()).splitlines()
                for row in map(json.loads,lines):
                    src = row['source_sha256']
                    if src not in sources:
                        continue
                    # The exporter adds computed coverage, provenance and flags outside the sealed row.
                    expected = row.pop('staged_row_sha256')
                    for k in ('production_approved','provenance','pageRoleCoverage'):
                        row.pop(k,None)
                    raw = json.dumps(row,sort_keys=True,ensure_ascii=False,separators=(',',':'))
                    corrected.setdefault(src,[]).append((row['source_page'] or 0,expected,raw))
            for src,change in sources.items():
                if len(corrected.get(src,()))!=change['page_count']+1:
                    raise ValueError('修正回执未提供完整文稿。')
        if len(corrected)!=receipt['overlay_sources'] or sum(len(v)-1 for v in corrected.values())!=receipt['overlay_pages']:
            raise ValueError('修正回执的文稿或页数不一致。')
        return dict(digest=digest,sources=len(corrected),pages=receipt['overlay_pages'],
                    changed=receipt['changed_label_native_records']),corrected
    return {},{}


def _fields(payload, page, identity, evidence):
    src,rid,snapshot,manifest = identity
    if (payload['schema_version']!='overview-visual/1' or payload['source_sha256']!=src
            or payload['resource_id']!=rid or payload['snapshot']!=snapshot or payload['manifest_id']!=manifest
            or payload['kind']!=('page' if page else 'family') or payload['source_page']!=(page or None)):
        raise ValueError(f'视觉记录来源不一致 Q{rid[:10].upper()} / {page}')
    refs = payload['evidence']
    if (not refs or (page and len(refs)!=1) or any(
        (page and ref['source_page']!=page) or evidence.get(ref['source_page'])!=(
            ref['sheet_position'],ref['sheet_sha256'],ref['bbox_xywh_px']) for ref in refs)):
        raise ValueError(f'视觉证据的原页或页框不一致 Q{rid[:10].upper()} / {page}')
    labels = payload['labels']
    return {k:labels[k]['values'] for k in (PAGE_FIELDS if page else FAMILY_FIELDS)
            if labels[k]['status'] in ('observed','inferred')}


def checked_records(stage, identity, evidence, corrected=None):
    """Read one sealed source, including all page rows, in a single read-only query."""
    src,rid,_,_ = identity
    rows = (corrected or {}).get(src) or stage.execute("""SELECT p,row_hash,payload FROM staged s JOIN jobs j USING(source)
        WHERE source=? AND j.done=1 ORDER BY p""",(src,)).fetchall()
    if [r[0] for r in rows]!=list(range(len(evidence)+1)):
        raise ValueError(f'封存记录缺页或刚被撤回 Q{rid[:10].upper()}')
    for page,digest,raw in rows:
        binary = raw.encode()
        if sha256(binary).hexdigest()!=digest:
            raise ValueError(f'视觉记录哈希不符 Q{rid[:10].upper()} / {page}')
        payload = json.loads(raw)
        labels = _fields(payload,page,identity,evidence)
        yield page,digest,binary,payload,labels


def _remove(db, rid, key):
    db.execute('DELETE FROM facets WHERE item=? OR item IN (SELECT id FROM pages WHERE rid=?)',(-key,rid))
    db.execute('DELETE FROM visual_records WHERE rid=?',(rid,))
    db.execute("""UPDATE decks SET sealed=0,coverage='{}',visual_text='',
        kind=source_kind,kind_reason=source_reason WHERE rid=?""",(rid,))
    db.execute("""UPDATE pages SET role='unresolved',visual_text='',summary='',marked=0,element_note='',
        element_status='',excluded=0,numeric_check=0,asset_only=0,asset_issue='',asset_grade=0 WHERE rid=?""",(rid,))


NON_CANDIDATE = re.compile(r'\bNON-CANDIDATE\b',re.I|re.ASCII)
NUMERIC_CHECK = re.compile(r'\bNUMERIC-CHECK\b',re.I|re.ASCII)
NOTICE = re.compile('广告|使用说明|操作说明|版权说明|使用指南|商家|授权说明|下载|推广|促销|宣传|教学说明|交易|交流群|联系卖家|操作教程|字体说明|扫码|二维码引导')
STANDALONE = re.compile('图标|素材|组件|图形库|配色卡|色卡|图示集|背景资源|装饰索引|swatch|icon.?set|icons library|symbols',re.I)


def page_flags(payload):
    # Marker boundaries match the sealed evidence convention, including adjacent Chinese characters.
    reasons = [f.get('reason','') for f in payload['labels'].values()]
    exclusions = [s for s in reasons if NON_CANDIDATE.search(s)]
    numeric = any(NUMERIC_CHECK.search(s) for s in reasons)
    # An icon index cannot be offered as a slide layout. Its original page remains a material reference.
    asset_only = any(STANDALONE.search(s) for s in exclusions) and not any(NOTICE.search(s) for s in exclusions)
    return bool(exclusions),numeric,asset_only


def asset_quality(tags, marked, status, reason, context=''):
    """按本页已有证据筛选素材，保留原始页、标记和换页资格。"""
    if not marked or status not in ('observed','inferred'):
        return '缺少可定位的元素标记',0
    flags = set(tags)
    problems = [TERMS[k] for k in ('blur','blocked','visible-clipping','stretched') if k in flags]
    if problems:
        return '、'.join(problems),0
    # A decorative background can be described as a watermark. Other fields must indicate
    # an actual photo imprint, stock provider, copyright overlay or obscured content.
    def positive(text):
        return re.sub(r'(?:没有|未见|无|非)(?:明显|可见)?水印','',text)
    if '水印' in positive(reason) or re.search(
        r'(?:版权|授权|来源|相机|摄图网|觅知网|素材|照片|图片|图像|图中|肖像)[^，。； ]{0,9}水印'
        r'|水印(?:文字|样字|覆盖|遮挡|遮住)|照片(?:带tangfeng|可见设计字)|样例标识占画',positive(context),re.I
    ):
        return '标记提示水印',0
    detail = bool(flags & {'readable-detail','clean'})
    readable = detail or 'readable-for-role' in flags
    # Most templates contain example text. A placeholder alone says nothing about image quality.
    if 'low-contrast' in flags and (not readable or flags & {'crowded','tiny-text'}):
        return '对比度低且内容难辨',0
    if 'tiny-text' in flags and (not readable or ('crowded' in flags and not detail)):
        return '细字难辨或过密',0
    if 'crowded' in flags and not readable:
        return '拥挤且缺少可读证据',0
    grade = 2 if detail else int(readable)
    return '',max(0,grade-int(bool(flags & {'low-contrast','crowded'})))


def _purpose(kind,why,scene,coverage,updates,grammar):
    # A normal template can have an icon appendix. Avoid reclassifying the entire deck for that.
    if kind!='template' or any(coverage.get(k) for k in ('cover','closing','section','contents')):
        return kind,why
    if updates and all(r[-2] for r in updates):
        return 'collection','全套为单独素材页'
    if ('图示居中' in grammar and '固定题段' in grammar and
            set(coverage)<={'process','relationship','data-evidence','comparison'}):
        return 'collection','全套为独立图解和数据组件'
    if re.search('单独素材汇总.{0,10}推广页|全套为.{0,18}操作说明',scene):
        return 'reference','随附说明或推广页'
    if re.search('素材集|素材汇编|素材索引|图形素材|通用图示/图表|通用标题、关系/编号信息图|图示资源集|插画资源|图标合集',scene):
        return 'collection','整套标记指向独立的图示或装饰组件'
    return kind,why


def _project(db, stage, key, identity, corrected):
    _,rid,_,_ = identity
    refs = db.execute("""SELECT p.id,p.page,p.segment,s.hash,p.box,q.reason FROM pages p
        JOIN sheets s USING(rid,segment) LEFT JOIN reviewed_quality q USING(pixel_hash)
        WHERE p.rid=? ORDER BY p.page""",(rid,)).fetchall()
    evidence = {p:(seg,digest,json.loads(box)) for _,p,seg,digest,box,_ in refs}
    coverage = defaultdict(list)
    index, records, updates = [],[],[]
    for page,digest,binary,payload,labels in checked_records(stage,identity,evidence,corrected):
        records.append((rid,page,digest,zlib.compress(binary,1)))
        # Positive IDs refer to original pages. Negative IDs identify their deck-level facets.
        item = refs[page-1][0] if page else -key
        values, reasons = [], {}
        for field,tags in labels.items():
            index.extend((field,t,item) for t in tags)
            values.extend(tags)
            reasons[field] = payload['labels'][field].get('reason','')
        words = ' '.join(dict.fromkeys([*values,*(TERMS.get(v,'') for v in values),*reasons.values()])).casefold()
        if not page:
            family_words = words
            scene = reasons.get('scene','')
            grammar = reasons.get('visualGrammar','')
            continue
        role = next(iter(labels.get('role',[])),'unresolved')
        coverage[role].append(page)
        summary = ' · '.join(dict.fromkeys(reasons[k] for k in ('objects','visualFootprint','relation')
                                          if reasons.get(k)))
        # The object labels describe an entire original page. Never invent individual shape IDs.
        note = reasons.get('objects','')
        status = payload['labels']['objects']['status']
        marked = bool(note and set(labels.get('objects',()))-{'visible-text','other'})
        excluded,numeric,asset_only = page_flags(payload)
        issue,grade = asset_quality(labels.get('qualityEvidence',()),marked,status,
                                    ' '.join(reasons.get(k,'') for k in ('qualityEvidence','objects')),words)
        if refs[page-1][5]:
            issue,grade = refs[page-1][5],0
        updates.append((role,words,summary,note,status,int(marked),int(excluded),int(numeric),
                        issue,grade,int(asset_only),item))
    kind,why = db.execute('SELECT source_kind,source_reason FROM decks WHERE id=?',(key,)).fetchone()
    kind,why = _purpose(kind,why,scene,coverage,updates,grammar)
    db.executemany('INSERT INTO visual_records VALUES(?,?,?,?)',records)
    db.executemany('INSERT OR IGNORE INTO facets VALUES(?,?,?)',index)
    db.executemany("""UPDATE pages SET role=?,visual_text=?,summary=?,element_note=?,element_status=?,
        marked=?,excluded=?,numeric_check=?,asset_issue=?,asset_grade=?,asset_only=? WHERE id=?""",updates)
    db.execute('UPDATE decks SET visual_text=?,coverage=?,sealed=1,kind=?,kind_reason=? WHERE id=?',
               (family_words,json.dumps(coverage,separators=(',',':')),kind,why,key))


def _check_selection(db,stage,meta,manifest,revision,complete,changes,sources):
    duplicate = {s for s, in db.execute("SELECT source_hash FROM sources WHERE state='duplicate'")}
    omitted = {s for s, in db.execute("SELECT source_hash FROM sources WHERE state='omitted'")}
    if omitted.intersection(changes):
        raise RebuildRequired('已清理的非制作文稿发生了修订。')
    if not complete.issubset(sources.keys() | duplicate | omitted):
        raise ValueError('已封存记录包含未进入本次发布快照的版本。')
    if not duplicate:
        return
    # Only an exact duplicate group can require a different winner. Ordinary source updates are incremental.
    contest = {s:json.loads(v)['sealed'] for s,v in db.execute(
        'SELECT source_hash,assessment FROM sources WHERE assessment IS NOT NULL')}
    if 'stageRevision' not in meta:
        last = meta.get('selectionRevision',0)
        identities_changed = meta.get('selectionManifest')!=manifest or revision<last
        changed = {s for s, in stage.execute('SELECT DISTINCT source FROM history WHERE seq>?',(last,))}
    else:
        identities_changed = meta.get('manifest')!=manifest
        changed = changes
    if (identities_changed or changed.intersection(contest)
            or any(bool(sealed)!=(src in complete) for src,sealed in contest.items())):
        raise RebuildRequired('重复组的记录已改变，需要按当前证据重新选留。')


def refresh(db,stage_path=STAGE,*,recount=None):
    """A failed or busy source never publishes partial projections or changes staging."""
    with closing(sqlite3.connect(stage_path.resolve().as_uri()+'?mode=ro',uri=True,timeout=5)) as stage, db:
        stage.execute('PRAGMA query_only=ON')
        db.execute('BEGIN IMMEDIATE')
        meta = metadata(db)
        manifest,revision,complete,changes = _stage_changes(stage,meta)
        overlay,corrected = corrections(stage_path,manifest,revision)
        if overlay!=meta.get('closeout',{}):
            raise RebuildRequired('收尾修正已变化，重新按最终标记选留。')
        sources = {src:(key,rid,bool(sealed)) for key,rid,src,sealed in
                   db.execute('SELECT id,rid,source_hash,sealed FROM decks')}
        added,removed = 0,0
        _check_selection(db,stage,meta,manifest,revision,complete,changes,sources)
        for src,(key,rid,active) in sources.items():
            if active and src not in complete:
                _remove(db,rid,key)
                removed += 1
            if src not in complete or (active and src not in changes):
                continue
            if active:
                _remove(db,rid,key)
            _project(db,stage,key,(src,rid,meta['snapshot'],manifest),corrected)
            added += 1
        if recount and db.execute("SELECT 1 FROM decks WHERE kind='reference' LIMIT 1").fetchone():
            raise RebuildRequired('检索记录新增说明或推广稿。')
        values = dict(manifest=manifest,stageRevision=revision,visualUpdated=datetime.now(timezone.utc).isoformat())
        db.executemany('INSERT OR REPLACE INTO metadata VALUES(?,?)',[(k,json.dumps(v)) for k,v in values.items()])
        db.execute('CREATE INDEX IF NOT EXISTS facet_items ON facets(item)')
        result = dict(updated=added,withdrawn=removed,sealed=db.execute("SELECT count(*) FROM decks WHERE sealed=1").fetchone()[0],revision=revision)
        if recount:
            result['counts'] = recount(db) if added or removed or 'counts' not in meta else meta['counts']
            db.execute("INSERT OR REPLACE INTO metadata VALUES('counts',?)",(json.dumps(result['counts']),))
        return result


def record(db,rid,page):
    row = db.execute('SELECT row_hash,payload FROM visual_records WHERE rid=? AND page=?',(rid,page)).fetchone()
    if not row:
        return None
    data = json.loads(zlib.decompress(row[1]))
    return dict(hash=row[0],labels=data['labels'],evidence=data['evidence'],reading=data.get('reading'),
                nativeRequest=data.get('native'),schema=data['schema_version'])
