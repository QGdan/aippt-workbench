"""核验夸克原件的导出记录与每段总览。仅保存整张原页的像素摘要。"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
import sqlite3

import cv2
import numpy as np
from PIL import Image

PIXELS = 'bgr-exact/1'


def read_only(path):
    db = sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True, timeout=1)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA query_only=ON')
    return db


def check(condition, message):
    if not condition:
        raise ValueError(message)


def published(db, snapshot):
    """Keep every alias separately. Only the current primary gets its own page sequence."""
    parts = {(r['resource_id'], r['position']): (r['sheet_hash'], r['bytes'])
             for r in db.execute('SELECT * FROM published_sheets WHERE snapshot=?', (snapshot,))}
    results = {}
    for row in db.execute("""
        SELECT p.resource_id,p.sheet_hash,p.bytes,r.source_hash,r.page_count,r.sheets
        FROM published_overviews p LEFT JOIN rendered_overviews r USING(snapshot,resource_id)
        LEFT JOIN dedup_exclusions d USING(snapshot,resource_id)
        WHERE p.snapshot=? AND d.resource_id IS NULL ORDER BY r.source_hash""", (snapshot,)):
        rid, first, size, source, n, raw = row
        check(source and re.fullmatch('[a-f0-9]{64}', source) and source not in results,
              f'缺少有效原件版本或主记录冲突 {rid}')
        sheets = json.loads(raw)
        check(sheets and parts.get((rid, 1)) == (first, size), f'首段发布记录不符 {rid}')
        expected = 1
        for pos, part in enumerate(sheets, 1):
            key = rid, pos
            check(key in parts and parts[key][0] == part['hash'] and
                  part['first'] == expected and part['boxes'], f'分段或页码不符 {rid} #{pos}')
            part['bytes'] = parts[key][1]
            for box in part['boxes']:
                x, y, w, h = box
                check(all(type(v) is int for v in box) and min(x,y) >= 0 and min(w,h) > 0 and
                      x+w <= part['width'] and y+h <= part['height'], f'页框越界 {rid} #{expected}')
                expected += 1
        check(n == expected-1 and (rid, len(sheets)+1) not in parts, f'原页总数不符 {rid}')
        results[source] = dict(rid=rid, count=n, sheets=sheets)
    check(results, '没有正式发布的总览')
    return results


def bind_manifest(base, source, deck):
    """保留各自的 Office 原页 ID，不能将其用作重复依据。"""
    path = (base / deck['sheets'][0]['path']).resolve().parent / 'manifest.json'
    check(path.resolve().is_relative_to(base), '导出记录路径超出登记目录')
    manifest = json.loads(path.read_text('utf-8-sig'))
    slides, files = manifest['slides'], manifest['files']
    check(manifest['sourceSha256'] == source and manifest['renderer'] == 'PowerPoint' and
          len(slides) == deck['count'] and len(files) == len(deck['sheets']), f'导出身份不符 {source}')
    for part, sheet in zip(files, deck['sheets']):
        check((part['sha256'],part['firstPage'],part['boxes']) ==
              (sheet['hash'],sheet['first'],sheet['boxes']), f'导出页框不符 {source}')
    check(all(row['page'] == p and row['slideCount'] == len(slides)
              for p,row in enumerate(slides,1)), f'原页顺序不符 {source}')
    deck['slide_ids'] = [row['slideId'] for row in slides]
    deck['source_bytes'] = manifest['sourceBytes']


def _scan(base, sheet, cached):
    path = (base / sheet['path']).resolve()
    check(path.is_relative_to(base) and re.fullmatch(r'overview(?:-\d+)?\.jpg', path.name),
          '总览路径超出登记目录')
    data = path.read_bytes()
    check(len(data) == sheet['bytes'] and sha256(data).hexdigest() == sheet['hash'],
          f"总览文件身份不符 {sheet['hash']}")
    with Image.open(BytesIO(data)) as im:
        check(im.format == 'JPEG' and im.size == (sheet['width'],sheet['height']), '总览格式或尺寸不符')
    if cached:
        return None
    pixels = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
    check(pixels is not None and pixels.shape[:2] == (sheet['height'], sheet['width']), '总览解码失败')
    # Compare the complete page, including colours, whitespace and text. Never rescale.
    return b''.join(sha256(np.ascontiguousarray(pixels[y:y+h,x:x+w])).digest()
                    for x,y,w,h in sheet['boxes'])


def _key(sheet):
    layout = [PIXELS,sheet['hash'],sheet['width'],sheet['height'],sheet['boxes']]
    return sha256(json.dumps(layout,separators=(',',':')).encode()).hexdigest()


def scan(root, decks, output, workers=4):
    """每次全量构建复核总览字节。缓存只含摘要，不保存页图、视觉描述子或素材。"""
    base = (root/'exported-previews').resolve()
    sheets = [s for deck in decks.values() for s in deck['sheets']]
    output.mkdir(parents=True, exist_ok=True)
    cv2.setNumThreads(1)
    with closing(sqlite3.connect(output/'page-digests.sqlite3')) as cache, ThreadPoolExecutor(workers) as pool:
        for source, deck in decks.items():
            bind_manifest(base, source, deck)
        cache.execute('CREATE TABLE IF NOT EXISTS digests (id TEXT PRIMARY KEY, data BLOB, digest TEXT)')
        known = {}
        for key,data,digest in cache.execute('SELECT * FROM digests'):
            if sha256(data).hexdigest()==digest:
                known[key] = data
        completed = 0
        for start in range(0, len(sheets), 32):
            batch = [(_key(s),s) for s in sheets[start:start+32]]
            futures = [(key,s,pool.submit(_scan, base, s, key in known)) for key,s in batch]
            with cache:
                for key,sheet,future in futures:
                    raw = future.result()
                    if raw is not None:
                        cache.execute('INSERT OR REPLACE INTO digests VALUES(?,?,?)',
                                      (key,raw,sha256(raw).hexdigest()))
                    else:
                        raw = known[key]
                    check(len(raw)==32*len(sheet['boxes']),'原页摘要与总览框数量不符')
                    sheet['digests'] = [raw[i:i+32].hex() for i in range(0,len(raw),32)]
                    completed += 1
            if completed % 320 == 0 or completed == len(sheets):
                print(f'已核验总览 {completed}/{len(sheets)}', flush=True)
    for deck in decks.values():
        pages = [(box[2],box[3],digest) for s in deck['sheets']
                 for box,digest in zip(s['boxes'],s['digests'],strict=True)]
        check(len(pages)==deck['count'],'原页摘要与页数不一致')
        deck['pages'] = pages
        deck['visual_digest'] = sha256(json.dumps(pages,separators=(',',':')).encode()).hexdigest()
