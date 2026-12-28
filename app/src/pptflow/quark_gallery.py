"""夸克模板图库。按本地快照检索，用户指定的唯一配图才通过官方工具读取。"""
from collections import defaultdict
from contextlib import closing
from pathlib import Path
import json
import re
import secrets
import sqlite3
import subprocess
import threading
import time

from PIL import Image

from .preview_profile import profiles
from .template_sources import gallery_pages
from .template_overview import available
from .template_review import decisions, selected
from .template_index import TemplateIndex, directory, resource_id


# Keep the signed references inside this module. The browser only needs local IDs.
SELECT = '''SELECT o.resource_id AS id, o.suggested AS title, o.topic, o.style,
    o.tags, o.evidence, o.status, o.path AS original, a.path AS current,
    coalesce(p.path,i.path) AS picture, coalesce(p.ref,i.preview_ref) AS imageRef,
    coalesce(a.ref,r.ppt_ref) AS deckRef, coalesce(a.folder,r.folder) AS folder,
    i.bytes AS imageBytes, r.bytes AS deckBytes, i.image_id AS imageId
    FROM organization o JOIN originals r USING(snapshot,resource_id)
    LEFT JOIN archive_locations a ON a.snapshot=o.snapshot AND a.asset_id=o.resource_id
    LEFT JOIN preview_links l ON l.snapshot=o.snapshot AND l.resource_id=o.resource_id AND l.basis!='待核对'
    LEFT JOIN images i ON i.snapshot=o.snapshot AND i.image_id=l.image_id
    LEFT JOIN archive_locations p ON p.snapshot=o.snapshot AND p.asset_id=i.image_id
    WHERE o.snapshot=(SELECT max(snapshot) FROM organization)
    AND NOT EXISTS (SELECT 1 FROM dedup_exclusions d
                    WHERE d.snapshot=o.snapshot AND d.resource_id=o.resource_id)'''
LOCK = threading.Lock()


def connect(root):
    path = root.parent/'quark-client/template-catalog.sqlite3'
    db = sqlite3.connect(path.resolve().as_uri()+'?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    return db


def published_images(db):
    """Only use a verified publication for the matching source and original association."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='published_overviews'").fetchone():
        return {}
    return {rid: dict(picture=path, imageRef=ref, imageId=resource_id(ref), imageBytes=size, sheetHash=sha)
            for rid,path,ref,size,sha in db.execute("""SELECT p.resource_id,p.path,p.ref,p.bytes,p.sheet_hash
              FROM published_overviews p JOIN rendered_overviews v USING(snapshot,resource_id)
              WHERE p.snapshot=(SELECT max(snapshot) FROM organization)
              AND json_extract(v.sheets,'$[0].hash')=p.sheet_hash
              AND NOT EXISTS (SELECT 1 FROM dedup_exclusions d
                              WHERE d.snapshot=p.snapshot AND d.resource_id=p.resource_id)""")}


def current_image(row, published):
    if row and row['id'] in published:
        return {**row, **published[row['id']]}
    return row


def cached(root):
    index = TemplateIndex(root)
    result = {}
    with index.connect() as db:
        for rid,raw,labels in db.execute("""SELECT id,record,result FROM resources LEFT JOIN labels
                ON json_extract(record,'$.previewHash')=hash WHERE json_extract(record,'$.source')='quark'"""):
            record = json.loads(raw)
            name = record.get('previewFile') or ''
            if re.fullmatch('[a-f0-9]{64}\\.jpg',name) and (root/'previews'/name).is_file():
                result[rid] = (resource_id(record['previewRef']),json.loads(labels) if labels else {},record.get('templatePackId'),name)
    return result


def search(config, query):
    root = directory(config)
    def param(name):
        return query.get(name,[''])[0]
    offset = max(0,int(param('offset') or 0))
    limit = 24
    empty = dict(items=[],total=0,offset=offset,limit=limit,topics=[],styles=[],colors=[],stats=dict(total=0,cached=0,paired=0))
    if not (root.parent/'quark-client/template-catalog.sqlite3').is_file():
        return empty
    cache = cached(root)
    color,tone = param('color'),param('tone')
    colors = set()
    words = param('q').casefold().split()
    topic,style,mode = param('topic'),param('style'),param('mode')
    topics,styles,items = set(),set(),[]
    stats = empty['stats']
    groups = defaultdict(list)
    from .template_library import catalog,manifests
    from .quark_runtime import QUEUE
    from .runtime import read_json
    ready_ids = {p['id'] for p in catalog()['templates'] if p.get('sourceKind')=='native-adapted'
                 and p.get('productionReady') and 'codex' in p.get('supportedDrivers',[])}
    source_packs = {p['provenance']['sourceSha256']:p['id'] for p in manifests()
                    if p['id'] in ready_ids and p.get('provenance',{}).get('originalUnmodified')
                    and p['provenance'].get('sourceSha256') and not p['provenance'].get('sourceOriginalSha256')}
    candidates = {item['resourceId'] for item in read_json(QUEUE)['items'] if item.get('overviewPublished')
                  and item.get('extension')=='.pptx'} if QUEUE.is_file() else set()
    with closing(connect(root)) as db:
        db.execute('BEGIN')
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {'organization','images','preview_links','archive_locations'} <= tables:
            return empty
        native = gallery_pages(db) if 'family_sources' in tables else {}
        queue = {}
        if 'template_review' in tables:
            queue = {rid:dict(reason=reason,**json.loads(details)) for rid,reason,details in db.execute(
                'SELECT resource_id,reason,details FROM template_review WHERE snapshot=(SELECT max(snapshot) FROM organization)')}
        reviews = decisions(db)
        overviews=available(db)
        # Preserve evidence recorded under an archived alias, only for the identical source file.
        aliases = defaultdict(list)
        for old,rid,source in db.execute("""SELECT resource_id,canonical_resource_id,source_hash
                FROM dedup_exclusions WHERE snapshot=(SELECT max(snapshot) FROM organization)"""):
            if rid in overviews and source and source==overviews[rid]['source']:
                aliases[rid].append('Q'+old[:10].upper())
                if old in native and overviews.get(old,{}).get('source')==source:
                    native.setdefault(rid,native.pop(old))
        published=published_images(db)
        from .resource_library import production_map
        live_ids = production_map(config,db.execute("SELECT max(snapshot) FROM organization").fetchone()[0])
        removed = {rid for rid,(winner,_,_,_) in live_ids.items() if winner!=rid}
        omitted = {rid for rid in removed if live_ids[rid][2]=='omitted'}
        for rid in removed:
            if rid not in omitted:
                aliases[live_ids[rid][0]].append('Q'+rid[:10].upper())
        stats['overviews']=len(set(overviews)-removed)
        stats['published']=len(set(published)-removed)
        stats['duplicateVersions']=len(set(published)&(removed-omitted))
        stats['omitted']=len(set(published)&omitted)
        stats['confirmed'] = sum(bool(selected(choices)) for choices in reviews.values())
        stats['unarchived'] = len(queue)
        stats['native'] = len(native)
        active = dict(db.execute("""SELECT resource_id,image_id FROM preview_links
            WHERE snapshot=(SELECT max(snapshot) FROM organization) AND basis!='待核对'"""))
        active.update((rid, v['imageId']) for rid,v in published.items())
        for rid,image_id in active.items():
            if rid not in removed and rid in cache and cache[rid][0]==image_id:
                groups[cache[rid][3]].append('Q'+rid[:10].upper())
        measured = profiles(TemplateIndex(root), {v[3] for rid,v in cache.items() if rid not in overviews and v[3] in groups})
        local_images={choice['picture']+'.jpg' for choices in reviews.values() for choice in choices if choice['decision']=='approved'}
        if local_images:
            measured.update(profiles(TemplateIndex(root),local_images,folder=root.parent/'quark-client/review-previews'))
        stats['profiles'] = len(set(groups) | set(measured))
        for row in db.execute(SELECT):
            rid = row['id']
            if rid in removed:
                continue
            kind = live_ids[rid][2] if rid in live_ids else None
            choices = [] if rid in published else reviews.get(rid,[])
            manual = selected(choices)
            live = rid in published and not manual
            if live:
                row = current_image(row, published)
            states = {choice['decision'] for choice in choices}
            status = '已关联' if manual or live else '未找到配图' if states=={'rejected'} else row['status']
            picture = manual['path'] if manual else row['picture']
            preview,labels,pack,filename = cache.get(rid,('',{},None,''))
            ready = bool(preview and preview==row['imageId'])
            if not ready or pack not in ready_ids:
                pack = None
            related = [code for code in groups.get(filename,()) if code!='Q'+rid[:10].upper()] if ready else []
            topics.add(row['topic'])
            styles.add(row['style'])
            stats['total'] += 1
            stats['paired'] += int(bool(picture))
            stats['cached'] += int(bool(ready or manual))
            profile = measured.get(manual['picture']+'.jpg') if manual else measured.get(filename) if ready else None
            overview=overviews.get(rid)
            if overview and overview['source'] in source_packs:
                pack = source_packs[overview['source']]
            runtime_id = 'quark-'+rid[:16]
            if not pack and runtime_id in ready_ids and overview:
                pack = runtime_id
            if kind in ('collection','reference'):
                pack = None
            evidence = native.get(rid)
            review = queue.get(rid)
            if live and review and review['reason'] in ('配图待核对','需要补图'):
                review = None
            if overview:
                profile=overview['profile']
            palette = profile['palette'] if profile else []
            names = [c['name'] for c in palette]
            colors.update(names)
            if (color and color not in names) or (tone and (not profile or profile['tone']!=tone)):
                continue
            if (topic and row['topic']!=topic) or (style and row['style']!=style):
                continue
            if mode and not {'published':live,'unpublished':not live,'overview':overview,'to-review':states.intersection({'open','stale'}) and not manual,
                             'confirmed':manual, 'deferred':'deferred' in states, 'rejected':'rejected' in states,
                             'stale':'stale' in states, 'native':evidence, 'pending':review,
                             'bundle':review and review['reason']=='配套待核对',
                             'purpose':review and review['reason']=='用途待审',
                             'suggestions':review and review['suggestions'] and not manual and states!={'rejected'},
                             'tagged':ready and labels, 'review':profile and profile['flags'], 'cached':ready or manual, 'shared':related, 'usable':pack, 'cloud':row['imageId'] and not ready and not overview, 'archived':row['current'],
                             'uncertain':status=='待核对', 'missing':status=='未找到配图'}.get(mode):
                continue
            tags = json.loads(row['tags'])
            if ready and labels:
                tags = list(dict.fromkeys(tags + labels.get('scenes',[]) + labels.get('styles',[]) + labels.get('colors',[]) + labels.get('layouts',[]) + [labels.get('density','')]))
            if words:
                more = list(dict.fromkeys(aliases[rid]))
                if review:
                    more += [review['reason'],*review['candidates'],*review['suggestions'],*review['attachments']]
                if evidence:
                    more += [evidence['title'],*(p['role'] for p in evidence['inspected'])]
                haystack = ' '.join([*more,row['title'],row['topic'],row['style'],row['original'],row['current'] or '',row['picture'] or '',*tags,*names,*(c['hex'] for c in palette),profile['tone'] if profile else '']).casefold()
                if not all(w in haystack for w in words):
                    continue
            items.append(dict(id=rid,resourceKind=kind,
                              canAdapt=bool(overview and rid in candidates and (not live_ids or kind=='template')),overview=overview,published=live,native=evidence,review=review,title=row['title'],topic=row['topic'],style=row['style'],tags=tags,
                              original=row['original'],current=row['current'],picture=picture,choices=choices,confirmed=bool(manual),
                              imageBytes=manual['size'] if manual else row['imageBytes'],deckBytes=row['deckBytes'],status=status,
                              tagged=bool(ready and labels),visualLabels=labels if ready and labels else None,cached=bool(ready or manual),packId=pack,related=related,profile=profile))
    items.sort(key=lambda i:(not i['overview'],not i['cached'],not i['packId'],not bool(i['current']),not bool(i['picture']),i['title']))
    page = items[offset:offset+limit]
    return dict(items=page,total=len(items),offset=offset,limit=limit,
                topics=sorted(topics),styles=sorted(styles),colors=sorted(colors),stats=stats)


def import_image(root, row, image):
    if row['imageBytes'] is not None and image.stat().st_size != row['imageBytes']:
        raise ValueError('图片大小与清单不一致，请刷新网盘清单后核对。')
    with Image.open(image) as data:
        if data.format not in ('JPEG','PNG','WEBP'):
            raise ValueError('配图格式不支持。')
        data.verify()
    return TemplateIndex(root).import_records([dict(source='quark',title=row['title'],folder=row['folder'],
        pptRef=row['deckRef'],previewRef=row['imageRef'],previewFile=str(image))])


def fetch_preview(config, rid, *, session=None, user_input=None):
    if not isinstance(rid,str) or not re.fullmatch('[a-f0-9]{32}',rid):
        raise ValueError('请选择图库中的一份文稿。')
    root = directory(config)
    with LOCK:
        with closing(connect(root)) as db:
            row = current_image(db.execute(SELECT+' AND o.resource_id=?',(rid,)).fetchone(), published_images(db))
        if not row or not row['imageId'] or not row['imageRef'].startswith('quark:') or Path(row['picture']).suffix.lower() not in ('.jpg','.jpeg','.png','.webp'):
            raise ValueError('没有唯一配图，请先核对配图关系。')
        if cached(root).get(rid,(None,))[0] == row['imageId']:
            return dict(cached=True,reused=True)
        cli = Path.home()/'.codex/skills/quarkclouddrive/scripts/quark-drive.cjs'
        if not cli.is_file():
            raise ValueError('请先安装并授权本机夸克官方工具。')
        folder = root.parent/'quark-client/preview-sync'/row['imageId']
        folder.mkdir(parents=True,exist_ok=True)
        cmd = ['node',str(cli),'download','--fid',row['imageRef'][6:],'--output-dir',str(folder),
               '--session-id',session or f'{int(time.time())}-{secrets.token_hex(3)}']
        if user_input:
            cmd.extend(['--session-input',user_input])
        try:
            proc = subprocess.run(cmd,cwd=folder,capture_output=True,timeout=180)
        except subprocess.TimeoutExpired as exc:
            raise ValueError('夸克读取超时，结果未知。请检查本机下载任务。') from exc
        result = next((v for v in (json.loads(line) for line in reversed(proc.stdout.decode('utf8').splitlines()) if line.strip()) if v.get('type')=='result'),{})
        notice = (result.get('notice') or {}).get('text','')
        if proc.returncode or result.get('code')!=0:
            raise ValueError((result.get('msg') or '夸克未返回读取结果。')+('\n'+notice if notice else ''))
        image = Path((result.get('data') or {}).get('filePath') or '.').resolve()
        if image.parent!=folder.resolve() or not image.is_file():
            raise ValueError('未能定位本次取得的图片。')
        import_image(root,row,image)
        # The index owns the compressed copy. Only discard this download after import succeeds.
        image.unlink(missing_ok=True)
        return dict(cached=True,reused=False,notice=notice)
