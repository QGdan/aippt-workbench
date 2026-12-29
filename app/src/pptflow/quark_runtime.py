"""Materialize one selected Quark deck and its verified PowerPoint page previews."""
from collections import Counter
from contextlib import closing, ExitStack
from hashlib import sha256 as byte_hash
from pathlib import Path
import json
import re
import sqlite3
import subprocess
import sys
import tempfile
from threading import Lock
from zipfile import BadZipFile

from PIL import Image

from .agent.native_template import NS, slide_catalog
from .runtime import APP, read_json, sha256, write_bytes, write_json
from .template_library import PRIVATE_PACKS
from .production_scope import local_output,local_folders
from .template_overview import _asset

ROOT = APP.parent
STORE = ROOT / '.aippt/quark-client'
CATALOG = STORE / 'template-catalog.sqlite3'
QUEUE = PRIVATE_PACKS / 'adaptation-queue.json'
REVISION = 7
_lock = Lock()


def _live_queue(config=None):
    """Resolve private Quark identities locally. Fetch no original during search or preview."""
    from .resource_library import production_map
    queue = read_json(QUEUE)
    live = production_map(config,snapshot=queue['snapshot'])
    items = {}
    for item in queue['items']:
        if not item.get('overviewPublished') or item.get('extension')!='.pptx':
            continue
        rid = item['resourceId']
        if live and (rid not in live or live[rid][0]!=rid or live[rid][2]!='template'):
            continue
        items[item['code']] = item
    return queue['snapshot'],items,live


def resolve_candidate(code,config=None):
    """Return the winner even for an old Q number. A collection can never become a full-deck template."""
    snapshot,items,live = _live_queue(config)
    requested = code.upper() if isinstance(code,str) else ''
    if requested not in items:
        match = next((v for rid,v in live.items() if 'Q'+rid[:10].upper()==requested),None)
        if match and match[2]!='template':
            raise ValueError('这是素材或说明文稿，不能作为整套模板适配。')
        if match:
            requested = match[1]
    if requested not in items:
        raise ValueError('当前没有可按需适配的同源 PPTX。')
    item = items[requested]
    winner = live.get(item['resourceId'])
    return snapshot,item,winner[3] if winner else None


def rank_candidates(outline, limit=4, *, config=None, from_library=False):
    _,items,live = _live_queue(config)
    if from_library and not live:
        return []
    text = ' '.join([outline.get('title',''), outline.get('narrative',''),
                     *(p.get('title','') for p in outline['pages'])])
    signals = {}
    if live:
        from .resource_library import outline_matches
        signals = outline_matches(outline,config,contextual=from_library)
    def score(item):
        names = sum(bool(term) and term in text for term in [item.get('topic'),item.get('style'),*item.get('tags',[])])
        return (signals.get(item['resourceId'],0)+names,names)
    return sorted(items.values(),key=score,reverse=True)[:limit]


def choose_candidate(outline):
    return next(iter(rank_candidates(outline,1)),None)


def selected_plan(pack,config=None):
    """Offer page choices only for the exact, already verified runtime family."""
    from .resource_library import _open, _deck, location, metadata
    source=pack.get('provenance') or {}
    rid=source.get('sourceResourceId')
    if not source.get('runtime') or not rid or not location(config).is_file():
        return
    with _open(config) as db:
        local=any((folder/pack['id']/'pack.json').is_file() for folder in local_folders())
        if not db.execute("SELECT 1 FROM decks WHERE rid=? AND kind='template' AND (pack_id=? OR (? AND adaptable)) AND source_hash=?",
                          (rid,pack['id'],local,source.get('sourceSha256'))).fetchone():
            return
        item=_deck(db,rid)
        ready=sorted(p['sourceSlide'] for p in pack['adaptation']['pages'])
        if not ready:
            return
        choice=dict(reference=item['code'],title=item['title'],pages=item['pages'],adaptedPack=pack['id'],
                    sourceSha256=item['source'],readyPages=ready)
        return dict(snapshot=metadata(db)['snapshot'],pending=True,fixedReference=item['code'],choices=[choice],
                    guide='用户已选定套系。在该编号下检索替换页和相关素材，按大纲内容选择同套页码并说明理由，再一次绑定。')


def resource_plan(outline,config=None):
    """A small local shortlist. The author may also select a different live Q reference."""
    from .resource_library import _open, _deck, metadata
    ranked = rank_candidates(outline,config=config,from_library=True)
    with _open(config) as db:
        choices = []
        for item in ranked:
            row = db.execute('''SELECT s.code, d.source_hash, d.page_count, d.coverage, d.pack_id
                       FROM decks d JOIN sources s USING(rid)
                       WHERE d.rid=? AND d.kind='template' AND d.adaptable=1''',(item['resourceId'],)).fetchone()
            if not row:
                continue
            code,digest,count,coverage,pack = row
            choices.append(dict(reference=code,title=_deck(db,item['resourceId'])['title'],pages=count,adaptedPack=pack,
                                roles=list(json.loads(coverage)),sourceSha256=digest))
        if choices:
            return dict(snapshot=metadata(db)['snapshot'],pending=True,choices=choices,
                        guide='可按主题检索其他候选。先看同套内页，再绑定一个模板。原件仅在选定后读取。')



def _download(ref, out, session_input):
    cmd = [sys.executable, '-B', '-X', 'utf8', str(ROOT/'workflow/quark-client.py'),
           '--session-input', session_input, 'download', '--fid', ref.removeprefix('quark:'),
           '--output-dir', str(out)]
    try:
        proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=300)
    except subprocess.TimeoutExpired:
        raise ValueError('夸克原件读取超时，未登记素材。') from None
    result = {}
    for line in proc.stdout.decode('utf8', 'replace').splitlines():
        if line.lstrip().startswith('{'):
            event = json.loads(line)
            if event.get('type') == 'result':
                result = event
    notice = (result.get('notice') or {}).get('text') or ''
    if proc.returncode or result.get('code') != 0:
        raise ValueError((result.get('msg') or '夸克读取失败') + ('\n'+notice if notice else ''))
    source = (out / (result.get('data') or {}).get('filePath', '')).resolve()
    if not source.is_relative_to(out) or not source.is_file():
        raise ValueError('未取得指定夸克原件')
    return source, notice


def _previews(public, pack_id, sheets, count):
    slides = []
    for sheet in sheets:
        path = _asset(STORE, sheet['path'])
        if sheet['first'] != len(slides)+1 or sha256(path) != sheet['hash']:
            raise ValueError('总览内容或页序已变化，停止适配')
        with Image.open(path) as image:
            if not slides:
                # Keep the task snapshot small; retain the full-resolution source in the gallery.
                overview = image.copy()
                overview.thumbnail((1200, 3600), Image.Resampling.LANCZOS)
                overview.save(public/'overview.png')
            for x, y, w, h in sheet['boxes']:
                n = len(slides)+1
                if min(x,y)<0 or min(w,h)<=0 or x+w>image.width or y+h>image.height:
                    raise ValueError('总览单页坐标错误')
                image.crop((x,y,x+w,y+h)).save(public/f'{n:02d}.jpg', quality=94)
                slides.append(dict(sourceSlide=n, title=f'原版第{n}页', image=f'/template-library/{pack_id}/{n:02d}.jpg'))
    if len(slides) != count:
        raise ValueError('预览与模板页数不同')
    write_json(public/'preview.json', dict(renderer='Microsoft PowerPoint', slides=slides,
                                          sourceFile='template.pptx', packRevision=REVISION))


def _profile(row, xml):
    # Match the native fill contract: include grouped and placeholder text, not tables/charts.
    texts = row['texts']
    if not texts or xml.find('.//p:graphicFrame', NS) is not None:
        return None
    ids = [int(sp.find('p:nvSpPr/p:cNvPr', NS).get('id')) for sp in xml.findall('.//p:sp', NS)
           if sp.find('p:txBody', NS) is not None and ''.join(sp.find('p:txBody', NS).itertext()).strip()]
    if not ids or set(ids) != {t['shapeId'] for t in texts} or len(set(ids)) != len(ids):
        return None
    title = min(texts, key=lambda t:(t['box'][1], -t['box'][2]))
    bodies = [t for t in texts if t is not title and len(t['text']) >= 32 and t['box'][3] >= 35]
    numbers = [t for t in texts if re.fullmatch(r'0?[1-9]', t['text'].strip())]
    roles = {str(t['shapeId']):f'text-{i}' for i,t in enumerate(texts,1)}
    roles[str(title['shapeId'])] = 'short-title'
    for name, group in [('body', bodies), ('number', numbers)]:
        for i,t in enumerate(group,1):
            roles[str(t['shapeId'])] = f'{name}-{i}'
    from .agent.native_text_fit import profile as fit_profile
    groups = len(bodies)
    parallel = groups >= 2 and len({tuple(t['box'][2:]) for t in bodies}) == 1
    kind = 'cover' if row['sourceSlide']==1 else 'parallel' if parallel and groups==3 and len(numbers)==3 else 'text'
    return dict(sourceSlide=row['sourceSlide'], role='封面' if kind=='cover' else f'{groups} 组并列正文' if parallel else '原生文字',
                matchRole=kind, bodyCount=groups, textRoles=roles, replaceableShapeIds=[],
                textFit=fit_profile(row,xml),
                titleGuide='按原版文字层次换字，标题与正文分段。保留编号、底图、对象和字号。竖排每段是一列，按原列长提炼，短题不加空格。宿主按声明换行、避让组内配图并为透明标题框留出字距。')


def _build(source, item, digest, count, sheets, folder, config=None):
    rows = slide_catalog(source.read_bytes())
    if len(rows) != count:
        raise ValueError('原件页数与已发布总览不一致')
    from pptx import Presentation
    deck = Presentation(source)
    from .resource_library import excluded_pages
    excluded = excluded_pages(item['resourceId'],digest,config)
    pages = [profile for row,slide in zip(rows,deck.slides)
             if row['sourceSlide'] not in excluded and (profile := _profile(row,slide._element))]
    if not pages:
        raise ValueError('这套模板没有可直接填充的原生文字页，请改选其他模板')
    # Identical text counts do not imply the same design. Preserve the exact numbered
    # layouts that passed native checks. snapshot() freezes only the chosen pages.
    for page in pages:
        if not page['bodyCount'] and page['sourceSlide']!=1:
            page['shortTextCount'] = len(page['textRoles'])-1
    fonts = Counter(run['name'] for r in rows for t in r['texts'] for run in t['fontRuns'] if run['name'])
    font = fonts.most_common(1)[0][0] if fonts else 'Microsoft YaHei'
    colors = dict(paper='#FFFFFF',surface='#FFFFFF',ink='#1C403E',muted='#526B62',accent='#477C72',
                  secondary='#CFA05C',line='#CBD7CD',dark='#1C403E',inverse='#FFFFFF')
    pack = dict(schemaVersion=1, id=folder.name, revision=REVISION, title=item['title'], mode='native-pptx',
                nativePptx='original.pptx', description='夸克按需适配 · 原生文字填充', categories=[item['topic'],item['style']],
                theme=dict(colors=colors, typography=dict(heading=font,body=font)), layouts=[],
                adaptation=dict(schemaVersion=1,canvas=rows[0]['canvasPt'],pages=pages,sourceSha256=digest),
                rules=['保留原版母版、图形和原生文字对象，按本页 textFit 声明排入新文案。'],
                provenance=dict(method='On-demand Quark native template',sourceResourceId=item['resourceId'],
                                sourceSha256=digest,originalUnmodified=True,runtime=True))
    public = folder/'public'
    public.mkdir(parents=True,exist_ok=True)
    _previews(public,folder.name,sheets,count)
    original = folder/'original.pptx'
    if source != original:
        write_bytes(original,source.read_bytes())
    # Public download and native source share one file, not two copies of the deck.
    download = public/'template.pptx'
    if download.exists() and not download.samefile(original):
        download.unlink()
    if not download.exists():
        download.hardlink_to(original)
    write_json(folder/'pack.json', pack)


def create_runtime_pack(code, session_input='平台按需读取用户选中的夸克模板并建立临时原版模板包', *, expected_source=None, config=None):
    snapshot,item,expected = resolve_candidate(code,config)
    rid = item['resourceId']
    local=local_output()
    folder = (local or PRIVATE_PACKS) / ('quark-'+rid[:16])
    with closing(sqlite3.connect(CATALOG.as_uri()+'?mode=ro',uri=True)) as db:
        row = db.execute('''SELECT coalesce(a.ref,r.ppt_ref),v.source_hash,v.page_count,v.sheets
            FROM originals r LEFT JOIN archive_locations a ON a.snapshot=r.snapshot AND a.asset_id=r.resource_id
            JOIN rendered_overviews v ON v.snapshot=r.snapshot AND v.resource_id=r.resource_id
            WHERE r.snapshot=? AND r.resource_id=?''',(snapshot,rid)).fetchone()
    if not row:
        raise ValueError('没有与该资源关联的已校验 PowerPoint 总览')
    ref,digest,count,sheets = row
    if (expected and digest!=expected) or (expected_source and digest!=expected_source):
        raise ValueError('夸克登记版本与资源库不符，请先刷新资源库。')
    with _lock, ExitStack() as stack:
        source = folder/'original.pptx'
        reused = source.is_file() and sha256(source)==digest
        notice = ''
        if local and not reused:
            # A cache hit is never a write permission. Copy bytes, not a shared hardlink.
            for directory in (*local_folders()[1:],PRIVATE_PACKS):
                cached=directory/folder.name/'original.pptx'
                if cached.is_file() and sha256(cached)==digest:
                    write_bytes(source,cached.read_bytes());reused=True;break
        if not reused:
            temp = stack.enter_context(tempfile.TemporaryDirectory(prefix='quark-runtime-',dir=local or STORE))
            source,notice = _download(ref,Path(temp),session_input)
            if source.stat().st_size!=item['bytes'] or sha256(source)!=digest:
                raise ValueError('夸克原件与总览哈希不符，未适配')
        pack = read_json(folder/'pack.json') if (folder/'pack.json').is_file() else {}
        public = folder/'public'
        valid = (reused and pack.get('revision')==REVISION and pack['provenance']['sourceSha256']==digest
                and all((public/file).is_file() for file in ('preview.json','overview.png','template.pptx'))
                and all((public/f'{n:02d}.jpg').is_file() for n in range(1,count+1)))
        if not valid:
            try:
                _build(source,item,digest,count,json.loads(sheets),folder,config)
            except BadZipFile as exc:
                raise ValueError('所选文件不是有效的 PPTX') from exc
        if expected and not local:
            from .resource_library import _open
            from .resource_native import attach_pack
            try:
                with _open(config) as library:
                    registered = library.execute("""SELECT 1 FROM modules
                        WHERE rid=? AND source_hash=? AND pack_id=? AND revision=? LIMIT 1""",
                        (rid,digest,folder.name,REVISION)).fetchone()
                if not valid or not registered:
                    attach_pack(rid,digest,folder/'original.pptx',read_json(folder/'pack.json'),config)
            except (ValueError,OSError,KeyError,sqlite3.Error,BadZipFile):
                notice += ' 制作包已建立，资源库尚未同步，请重新构建资源库。'
        return dict(templateId=folder.name,resourceId=rid,reused=reused,slides=count,sourceRetained=True,notice=notice)


def read_component_source(rid,source,snapshot):
    """Only reached through an explicit single-page request. Do not publish a material deck as a template."""
    raw,notice,_=component_original(rid,source,snapshot)
    return raw,notice


def component_original(rid,source,snapshot):
    """A material original is a byte-verified cache, never a new template or a preview crop."""
    if not isinstance(source,str) or not re.fullmatch('[0-9a-f]{64}',source):
        raise ValueError('素材原件缺少有效的来源摘要。')
    queue = read_json(QUEUE)
    item = next((x for x in queue['items'] if x['resourceId']==rid and x.get('overviewPublished')
                 and x.get('extension')=='.pptx'),None)
    if not item or queue['snapshot']!=snapshot:
        raise ValueError('该原件不在当前可读取的 PPTX 清单内。')
    with closing(sqlite3.connect(CATALOG.as_uri()+'?mode=ro',uri=True)) as db:
        row = db.execute("""SELECT coalesce(a.ref,o.ppt_ref),v.source_hash,o.bytes
            FROM originals o JOIN rendered_overviews v USING(snapshot,resource_id)
            JOIN published_overviews p USING(snapshot,resource_id)
            LEFT JOIN archive_locations a ON a.snapshot=o.snapshot AND a.asset_id=o.resource_id
            WHERE o.snapshot=? AND o.resource_id=?""",(snapshot,rid)).fetchone()
    if not row or row[1]!=source or row[2]!=item['bytes']:
        raise ValueError('已发布的原件身份发生变化，请刷新资源库。')
    with _lock, ExitStack() as stack:
        packed = PRIVATE_PACKS/('quark-'+rid[:16])/'original.pptx'
        destination=local_output()
        cached = (destination or STORE)/'component-originals'/(source+'.pptx')
        choices=[(cached,'material-cache'),(packed,'template-cache')]
        if destination:choices.append((STORE/'component-originals'/(source+'.pptx'),'material-cache'))
        for local,origin in choices:
            if local.is_file() and local.stat().st_size==row[2]:
                raw=local.read_bytes()
                if byte_hash(raw).hexdigest()==source:
                    return raw,'',origin
        notice = ''
        tmp = stack.enter_context(tempfile.TemporaryDirectory(prefix='quark-page-',dir=destination or STORE))
        local,notice = _download(row[0],Path(tmp),'按需取一份夸克素材 PPTX，核对已选标记原页和独立组件')
        raw = local.read_bytes()
        if len(raw)!=row[2] or byte_hash(raw).hexdigest()!=source:
            raise ValueError('原件身份与正式总览不符，未登记组件。')
        write_bytes(cached,raw)
        return raw,notice,'quark-download'
