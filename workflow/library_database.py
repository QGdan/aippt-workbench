"""从夸克快照发布去重后的正式库。重复来源只保留编号映射和选择依据。"""
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
from library_assets import source_category

from library_visual import check

SCHEMA = """
PRAGMA page_size=8192;
PRAGMA foreign_keys=ON;
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE sources (
    rid TEXT PRIMARY KEY, code TEXT NOT NULL UNIQUE, primary_rid TEXT NOT NULL REFERENCES sources
        DEFERRABLE INITIALLY DEFERRED, filename TEXT, suggested TEXT, source_hash TEXT,
    bytes INTEGER, updated_ms INTEGER, state TEXT NOT NULL, rights TEXT DEFAULT 'unverified',
    winner_rid TEXT REFERENCES sources DEFERRABLE INITIALLY DEFERRED,
    assessment TEXT, cover_digest TEXT, ordered_digest TEXT, duplicate_basis TEXT,
    CHECK(state IN ('published','alias','duplicate','omitted','closed','motion','large','unpublished')));
CREATE INDEX winner_lookup ON sources(winner_rid);
CREATE INDEX source_lookup ON sources(source_hash);
CREATE INDEX alias_primary ON sources(primary_rid);
CREATE TABLE decks (
    id INTEGER PRIMARY KEY, rid TEXT NOT NULL UNIQUE REFERENCES sources, source_hash TEXT UNIQUE NOT NULL,
    visual_digest TEXT NOT NULL, page_count INTEGER NOT NULL, topic TEXT, style TEXT, canvas TEXT,
    palette TEXT, tone TEXT, keywords TEXT, versions INTEGER NOT NULL DEFAULT 1,
    adaptable INTEGER NOT NULL, pack_id TEXT, pack_title TEXT, visual_text TEXT DEFAULT '', coverage TEXT DEFAULT '{}',
    sealed INTEGER DEFAULT 0, kind TEXT DEFAULT 'template' CHECK(kind IN ('template','collection','reference')),
    source_kind TEXT DEFAULT 'template', source_reason TEXT DEFAULT '', kind_reason TEXT DEFAULT '',
    selection_reason TEXT DEFAULT '', conflicts TEXT DEFAULT '[]', UNIQUE(visual_digest));
CREATE INDEX deck_kind ON decks(kind);
CREATE TABLE sheets (
    rid TEXT REFERENCES decks(rid), segment INTEGER, first_page INTEGER, hash TEXT NOT NULL,
    file TEXT NOT NULL, width INTEGER, height INTEGER, PRIMARY KEY(rid,segment));
CREATE TABLE pages (
    id INTEGER PRIMARY KEY, rid TEXT, page INTEGER NOT NULL, slide_id INTEGER NOT NULL,
    segment INTEGER NOT NULL, box TEXT NOT NULL, pixel_hash TEXT NOT NULL, view_key INTEGER NOT NULL,
    summary TEXT DEFAULT '', element_note TEXT DEFAULT '', element_status TEXT DEFAULT '',
    native INTEGER DEFAULT 0, ready INTEGER DEFAULT 0,
    component INTEGER DEFAULT 0, role TEXT DEFAULT 'unresolved', visual_text TEXT DEFAULT '',
    marked INTEGER DEFAULT 0, excluded INTEGER DEFAULT 0, numeric_check INTEGER DEFAULT 0,
    asset_only INTEGER DEFAULT 0, asset_issue TEXT NOT NULL DEFAULT '', asset_grade INTEGER NOT NULL DEFAULT 0,
    UNIQUE(rid,page), FOREIGN KEY(rid,segment) REFERENCES sheets);
CREATE INDEX native_lookup ON pages(native) WHERE native=1;
CREATE INDEX ready_lookup ON pages(ready) WHERE ready=1;
CREATE INDEX component_lookup ON pages(component) WHERE component=1;
CREATE INDEX role_lookup ON pages(role);
CREATE INDEX view_lookup ON pages(view_key);
CREATE TABLE reviewed_quality (pixel_hash TEXT PRIMARY KEY, reason TEXT NOT NULL);
CREATE VIEW asset_sources AS
    SELECT p.id AS page_id,p.rid,p.page,
           CASE WHEN d.kind='collection' THEN 'collection' ELSE 'replacement' END AS origin,
           p.role,p.element_note,p.element_status,p.visual_text,p.asset_issue,p.asset_grade
    FROM pages p JOIN decks d USING(rid)
    WHERE (p.excluded=0 OR p.asset_only=1) AND
          (d.kind='collection' OR (d.kind='template' AND d.sealed=1 AND p.marked=1));
CREATE VIEW assets AS SELECT * FROM asset_sources WHERE asset_issue='';
CREATE TABLE visual_records (
    rid TEXT REFERENCES decks(rid), page INTEGER, row_hash TEXT NOT NULL, payload BLOB NOT NULL,
    PRIMARY KEY(rid,page));
CREATE TABLE facets (
    field TEXT, value TEXT, item INTEGER, PRIMARY KEY(field,value,item)) WITHOUT ROWID;
CREATE VIEW elements AS
    SELECT a.rid,a.page,a.origin,a.page_id,f.value AS element,a.element_note AS evidence,a.element_status AS status
    FROM assets a JOIN facets f ON f.item=a.page_id AND f.field='objects'
    WHERE f.value NOT IN ('visible-text','other') AND a.element_note!='';
CREATE TABLE native_pages (
    rid TEXT, page INTEGER, kind TEXT, slide_id INTEGER, data TEXT NOT NULL,
    PRIMARY KEY(rid,page), FOREIGN KEY(rid,page) REFERENCES pages(rid,page));
CREATE TABLE native_previews (
    rid TEXT, page INTEGER, source_rid TEXT REFERENCES sources, digest TEXT NOT NULL, width INTEGER,
    height INTEGER, evidence TEXT, PRIMARY KEY(rid,page,digest), FOREIGN KEY(rid,page) REFERENCES pages(rid,page));
CREATE TABLE native_objects (
    rid TEXT, page INTEGER, path TEXT, shape_id INTEGER, object_name TEXT, kind TEXT, box_pt TEXT,
    fonts TEXT, sizes_pt TEXT, has_text INTEGER, has_picture INTEGER, has_chart INTEGER, has_table INTEGER,
    PRIMARY KEY(rid,page,path), FOREIGN KEY(rid,page) REFERENCES native_pages(rid,page)) WITHOUT ROWID;
CREATE TABLE modules (
    rid TEXT, page INTEGER, pack_id TEXT, revision INTEGER, pack_page INTEGER, module TEXT,
    source_hash TEXT NOT NULL, role TEXT NOT NULL, region TEXT, dependency TEXT NOT NULL
        CHECK(dependency IN ('independent','same-family-only')), target TEXT, declaration TEXT,
    PRIMARY KEY(pack_id,pack_page,module), FOREIGN KEY(rid,page) REFERENCES pages(rid,page),
    CHECK ((dependency='independent' AND target IS NOT NULL) OR
           (dependency='same-family-only' AND target IS NULL)));
CREATE INDEX page_modules_by_source ON modules(rid,page);
CREATE TABLE slots (
    pack_id TEXT, pack_page INTEGER, module TEXT, path TEXT, shape_id INTEGER, role TEXT, kind TEXT,
    box_pt TEXT, PRIMARY KEY(pack_id,pack_page,module,path),
    FOREIGN KEY(pack_id,pack_page,module) REFERENCES modules(pack_id,pack_page,module)) WITHOUT ROWID;
"""


def compact(value):
    return json.dumps(value,ensure_ascii=False,separators=(',',':'))


def identify(root, catalog, snapshot, decks, packs):
    errors = root/'preview-publications/source-errors.json'
    closed = json.loads(errors.read_text('utf-8-sig')) if errors.is_file() else {}
    queue = root.parent/'template-packs/adaptation-queue.json'
    adaptation = json.loads(queue.read_text('utf-8-sig')) if queue.is_file() else {}
    eligible = {r['resourceId'] for r in adaptation.get('items',[]) if
                adaptation.get('snapshot')==snapshot and r['overviewPublished'] and r['extension']=='.pptx'}
    source_rows, aliases = {}, {}
    for row in catalog.execute("""
        SELECT o.resource_id,o.filename,o.bytes,o.updated_ms,g.suggested,g.path,g.topic,g.style,g.tags,
               d.canonical_resource_id,d.source_hash AS alias_hash,r.source_hash
        FROM originals o LEFT JOIN organization g USING(snapshot,resource_id)
        LEFT JOIN dedup_exclusions d USING(snapshot,resource_id)
        LEFT JOIN rendered_overviews r USING(snapshot,resource_id) WHERE o.snapshot=?
        ORDER BY o.resource_id""", (snapshot,)):
        rid = row['resource_id']
        primary = row['canonical_resource_id'] or rid
        source = row['source_hash']
        if primary!=rid:
            check(source and source==row['alias_hash'] and source in decks and
                  primary==decks[source]['rid'] and row['bytes']==decks[source]['source_bytes'], f'同源别名记录不符 {rid}')
            state = 'alias'
            aliases.setdefault(primary,[]).append(row)
        elif source and source in decks:
            d = decks[source]
            check(d['rid']==rid and row['bytes']==d['source_bytes'], f'原件大小或身份不符 {rid}')
            d.update(info=row,adaptable=rid in eligible,packs=packs.get(source,[]))
            state = 'published'
        elif row['bytes'] and row['bytes']>50_000_000:
            state = 'large'
        elif any(t in (row['path'] or '') or t in (row['tags'] or '') for t in ('快闪','轮播','动态')):
            state = 'motion'
        elif rid in closed:
            state = 'closed'
        else:
            state = 'unpublished'
        source_rows[rid] = (rid,'Q'+rid[:10].upper(),primary,row['filename'],row['suggested'],
                            source,row['bytes'],row['updated_ms'],state)
    for d in decks.values():
        check('info' in d, '发布文稿缺少原件记录')
        d['aliases'] = aliases.get(d['rid'],[])
    return source_rows


def _aspect(sheet):
    _,_,w,h = sheet['boxes'][0]
    ratio = w/h
    if abs(ratio-16/9)<.025:
        return '16:9'
    if abs(ratio-4/3)<.02:
        return '4:3'
    if abs(ratio-1)<.02:
        return '方形'
    return '竖版' if h>w else '其他横版'


def populate(db,snapshot,records,decks,winners,revision,selection,issues=None):
    db.executescript(SCHEMA)
    db.execute('BEGIN')
    db.executemany('INSERT INTO reviewed_quality VALUES(?,?)',(issues or {}).items())
    active = {d['rid']:d for d in decks.values()}
    old_codes = defaultdict(list)
    for rid,code,primary,name,suggested,source,size,modified,state in records.values():
        d = active.get(primary)
        winner = d['winner'] if d else None
        if state=='published' and winner!=rid:
            state = 'duplicate'
        if winner:
            old_codes[winner].append(code)
        assessment = d.get('quality') if d and primary==rid else None
        db.execute("""INSERT INTO sources(rid,code,primary_rid,filename,suggested,source_hash,bytes,
            updated_ms,state,winner_rid,assessment,cover_digest,ordered_digest,duplicate_basis)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (rid,code,primary,name,suggested,source,size,modified,state,winner,
             compact(assessment) if assessment else None,d['pages'][0][2] if d else None,
             d['visual_digest'] if d else None,d.get('basis') if d else None))
    viewed = {}
    for source,d in winners.items():
        rid = d['rid']
        info = d['info']
        profile = d['sheets'][0]['profile']
        palette = profile['palette']
        canvas = _aspect(d['sheets'][0])
        kind,why = source_category(info)
        tokens = [source,canvas,profile['tone'],*(c['name'] for c in palette),
                  *d['packs'],d.get('pack_title'),*old_codes[rid],why]
        for row in (info,*d['aliases']):
            tokens.extend([row['filename'],row['suggested'],row['topic'],row['style'],
                           *json.loads(row['tags'] or '[]')])
        db.execute("""INSERT INTO decks(rid,source_hash,visual_digest,page_count,topic,style,canvas,
            palette,tone,keywords,versions,adaptable,pack_id,pack_title,kind,source_kind,
            source_reason,kind_reason,selection_reason,conflicts)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (rid,source,d['visual_digest'],d['count'],info['topic'],info['style'],canvas,compact(palette),
             profile['tone'],' '.join(t for t in tokens if t).casefold(),d['versions'],int(d['adaptable']),
             next(iter(d['packs']),None),d.get('pack_title'),kind,kind,why,why,d['reason'],compact(d['conflicts'])))
        for pos,sheet in enumerate(d['sheets'],1):
            db.execute('INSERT INTO sheets VALUES(?,?,?,?,?,?,?)',
                       (rid,pos,sheet['first'],sheet['hash'],sheet['path'],sheet['width'],sheet['height']))
            rows = []
            for p,box in enumerate(sheet['boxes'],sheet['first']):
                page = d['pages'][p-1]
                view = viewed.setdefault(page,len(viewed)+1)
                rows.append((rid,p,d['slide_ids'][p-1],pos,compact(box),page[2],view))
            db.executemany('INSERT INTO pages(rid,page,slide_id,segment,box,pixel_hash,view_key) '
                           'VALUES(?,?,?,?,?,?,?)',rows)
    meta = dict(schema=4,snapshot=snapshot,algorithm=revision,created=datetime.now(timezone.utc).isoformat(),
                inputPages=sum(d['count'] for d in decks.values()),
                inputSheets=sum(len(d['sheets']) for d in decks.values()),
                sheetBytes=sum(s['bytes'] for d in decks.values() for s in d['sheets']),
                inputDigest=sha256(compact([(src,d['rid'],d['visual_digest']) for src,d in decks.items()]).encode()).hexdigest(),
                **selection)
    db.executemany('INSERT INTO metadata VALUES(?,?)',[(k,compact(v)) for k,v in meta.items()])
    db.commit()


def remove_nonproduction(db, winners):
    """Remove guides and promotion-only decks before installing any native pages."""
    from pptflow.resource_labels import _remove
    with db:
        for key,rid,src in db.execute("SELECT id,rid,source_hash FROM decks WHERE kind='reference'").fetchall():
            _remove(db,rid,key)
            db.execute("UPDATE sources SET winner_rid=NULL,state=CASE WHEN rid=? THEN 'omitted' ELSE state END "
                       "WHERE winner_rid=?",(rid,rid))
            db.execute('DELETE FROM pages WHERE rid=?',(rid,))
            db.execute('DELETE FROM sheets WHERE rid=?',(rid,))
            db.execute('DELETE FROM decks WHERE rid=?',(rid,))
            del winners[src]
