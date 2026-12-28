"""Read committed dots annotations without loading the worker or taking a job."""
from contextlib import closing
from functools import lru_cache
import json
import sqlite3
import zlib

from .runtime import APP

DATABASE = APP.parent / 'annotation-workflow/runs/snapshot2-v1/stage.sqlite3'


@lru_cache(maxsize=2)
def _catalog(database, manifest):
    # The manifest identifies the immutable set of templates. Never cache job state.
    with closing(sqlite3.connect(database.as_uri() + '?mode=ro', uri=True, timeout=0.25)) as db:
        return db.execute("""
            SELECT source, resource_id, json_extract(payload,'$.filename'), n, cohort
            FROM families ORDER BY source
        """).fetchall()


def _active(config, manifest, revision, source, since):
    """Use the same winning original and closeout labels as the three libraries."""
    from .resource_library import _open, location, metadata, _resolve
    if not location(config).is_file():
        return None
    with _open(config) as library:
        meta = metadata(library)
        if meta.get('manifest')!=manifest or meta.get('stageRevision')!=revision:
            return None
        cursor = f"{manifest}-{revision}-{meta['created'].replace('+','_')}"
        if not source:
            if since==cursor:
                return dict(unchanged=True)
            return dict(revision=cursor,active={r[0] for r in library.execute('SELECT source_hash FROM decks')})
        winner = _resolve(library,source)
        segments = [dict(first=p,hash=h,width=w,height=y,boxes=[]) for p,h,w,y in library.execute(
            'SELECT first_page,hash,width,height FROM sheets WHERE rid=? ORDER BY segment',(winner,))]
        for segment,box in library.execute('SELECT segment,box FROM pages WHERE rid=? ORDER BY page',(winner,)):
            segments[segment-1]['boxes'].append(json.loads(box))
        records = {page:json.loads(zlib.decompress(raw)) for page,raw in library.execute(
            'SELECT page,payload FROM visual_records WHERE rid=?',(winner,))}
        return dict(segments=segments,records=records)


def read_annotations(source='', since='', database=DATABASE, config=None):
    try:
        with closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro',
                                     uri=True, timeout=0.25)) as db:
            db.execute('PRAGMA query_only=ON')
            db.execute('BEGIN')
            last = db.execute('SELECT seq, ts FROM history ORDER BY seq DESC LIMIT 1').fetchone()
            revision, stamp = last or (0, None)
            manifest = db.execute("SELECT v FROM meta WHERE k='manifest_id'").fetchone()[0]
            current = _active(config,manifest,revision,source,since) if database==DATABASE else None
            if source:
                return current or _detail(db,source)
            if current and current.get('unchanged'):
                return current
            cursor = current['revision'] if current else f'{manifest}-{revision}'
            if cursor == since:
                return dict(unchanged=True)
            rows = db.execute("""
                WITH counts AS (
                    SELECT source, sum(p>0) AS marked FROM staged GROUP BY source
                ), latest AS (
                    SELECT source, max(seq) AS seq FROM history GROUP BY source
                )
                SELECT j.source, coalesce(c.marked,0), j.done, j.worker, l.seq
                FROM jobs j LEFT JOIN counts c USING(source) LEFT JOIN latest l USING(source)
            """).fetchall()
        catalog = _catalog(database.resolve(), manifest)
    except sqlite3.Error as error:
        raise ValueError('暂时无法读取 dots 标注库，请检查本机快照或稍后刷新。') from error
    jobs = {s: (m, done, w, seq) for s,m,done,w,seq in rows}
    items = []
    for source, rid, name, pages, group in catalog:
        if current and source not in current['active']:
            continue
        marked, done, worker, seq = jobs.get(source, (0, None, None, 0))
        state = 'pending' if done is None else 'sealed' if done else 'claimed'
        items.append(dict(source=source, code='Q'+rid[:10].upper(), name=name, pages=pages,
                          marked=marked, state=state, worker=worker, cohort=group, seq=seq or 0))
    items.sort(key=lambda item: -item['seq'])
    return dict(revision=cursor, updated=stamp and stamp.replace(' ', 'T')+'Z', items=items,
                scope='retained' if current else 'stage')


def _detail(db, source):
    family = db.execute('SELECT payload FROM families WHERE source=?', (source,)).fetchone()
    if not family:
        raise ValueError('此模板不在当前标注清单中。')
    rows = db.execute('SELECT p,payload FROM staged WHERE source=? ORDER BY p', (source,)).fetchall()
    db.rollback()  # End the read transaction before decoding long decks.
    segments = [{k: seg[k] for k in ('first','hash','boxes','width','height')}
                for seg in json.loads(family[0])['segments']]
    return dict(segments=segments, records={p: json.loads(data) for p,data in rows})
