"""Materialize one selected Quark deck and its verified PowerPoint page previews."""
from collections import Counter
from contextlib import closing, ExitStack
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
from .template_overview import _asset

ROOT = APP.parent
STORE = ROOT / '.aippt/quark-client'
CATALOG = STORE / 'template-catalog.sqlite3'
QUEUE = PRIVATE_PACKS / 'adaptation-queue.json'
REVISION = 3
_lock = Lock()


def choose_candidate(outline):
    text = ' '.join([outline.get('title',''), outline.get('narrative',''),
                     *(p.get('title','') for p in outline['pages'])])
    candidates = (item for item in read_json(QUEUE)['items']
                  if item.get('overviewPublished') and item.get('extension')=='.pptx')
    def score(item):
        return sum(bool(term) and term in text for term in [item.get('topic'),item.get('style'),*item.get('tags',[])])
    return max(candidates,key=score,default=None)


def _download(ref, out, session_input):
    cmd = [sys.executable, '-B', '-X', 'utf8', str(ROOT/'workflow/quark-client.py'),
           '--session-input', session_input, 'download', '--fid', ref.removeprefix('quark:'),
           '--output-dir', str(out)]
    proc = subprocess.run(cmd, cwd=ROOT, capture_output=True, timeout=300)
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
    if set(ids) != {t['shapeId'] for t in texts} or len(set(ids)) != len(ids):
        return None
    title = min(texts, key=lambda t:(t['box'][1], -t['box'][2]))
    bodies = [t for t in texts if t is not title and len(t['text']) >= 32 and t['box'][3] >= 35]
    numbers = [t for t in texts if re.fullmatch(r'0?[1-9]', t['text'].strip())]
    roles = {str(t['shapeId']):f'text-{i}' for i,t in enumerate(texts,1)}
    roles[str(title['shapeId'])] = 'short-title'
    for name, group in [('body', bodies), ('number', numbers)]:
        for i,t in enumerate(group,1):
            roles[str(t['shapeId'])] = f'{name}-{i}'
    groups = len(bodies)
    parallel = groups >= 2 and len({tuple(t['box'][2:]) for t in bodies}) == 1
    kind = 'cover' if row['sourceSlide']==1 else 'parallel' if parallel and groups==3 and len(numbers)==3 else 'text'
    return dict(sourceSlide=row['sourceSlide'], role='封面' if kind=='cover' else f'{groups} 组并列正文' if parallel else '原生文字',
                matchRole=kind, bodyCount=groups, textRoles=roles, replaceableShapeIds=[],
                titleGuide='根据原页预览逐一替换所有样例文字，保留编号、底图和原有文字框；只换字，不删对象或叠加 SVG。')


def _build(source, item, digest, count, sheets, folder):
    rows = slide_catalog(source.read_bytes())
    if len(rows) != count:
        raise ValueError('原件页数与已发布总览不一致')
    from pptx import Presentation
    deck = Presentation(source)
    pages = [profile for row,slide in zip(rows,deck.slides) if (profile := _profile(row,slide._element))]
    if not pages:
        raise ValueError('这套模板没有可直接填充的原生文字页，请改选其他模板')
    # Publish a compact set of representative layouts, not every noisy text object on every slide.
    # Keep the full preview list so the source numbering always stays intact.
    representatives = {}
    for page in sorted(pages, key=lambda p:len(p['textRoles'])):
        representatives.setdefault((page['matchRole'],page['bodyCount']),page)
    pages = sorted(representatives.values(),key=lambda p:p['sourceSlide'])
    fonts = Counter(run['name'] for r in rows for t in r['texts'] for run in t['fontRuns'] if run['name'])
    font = fonts.most_common(1)[0][0] if fonts else 'Microsoft YaHei'
    colors = dict(paper='#FFFFFF',surface='#FFFFFF',ink='#1C403E',muted='#526B62',accent='#477C72',
                  secondary='#CFA05C',line='#CBD7CD',dark='#1C403E',inverse='#FFFFFF')
    pack = dict(schemaVersion=1, id=folder.name, revision=REVISION, title=item['title'], mode='native-pptx',
                nativePptx='original.pptx', description='夸克按需适配 · 原生文字填充', categories=[item['topic'],item['style']],
                theme=dict(colors=colors, typography=dict(heading=font,body=font)), layouts=[],
                adaptation=dict(schemaVersion=1,canvas=rows[0]['canvasPt'],pages=pages,sourceSha256=digest),
                rules=['保留原版母版、图形和原生文字框，仅换字。'],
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


def create_runtime_pack(code, session_input='平台按需读取用户选中的夸克模板并建立临时原版模板包'):
    queue = read_json(QUEUE)
    item = next((x for x in queue['items'] if isinstance(code,str) and x['code']==code.upper()),None)
    if not item:
        raise ValueError('适配候选队列中不存在该 Q 编号')
    rid = item['resourceId']
    folder = PRIVATE_PACKS / ('quark-'+rid[:16])
    with closing(sqlite3.connect(CATALOG.as_uri()+'?mode=ro',uri=True)) as db:
        row = db.execute('''SELECT coalesce(a.ref,r.ppt_ref),v.source_hash,v.page_count,v.sheets
            FROM originals r LEFT JOIN archive_locations a ON a.snapshot=r.snapshot AND a.asset_id=r.resource_id
            JOIN rendered_overviews v ON v.snapshot=r.snapshot AND v.resource_id=r.resource_id
            WHERE r.snapshot=? AND r.resource_id=?''',(queue['snapshot'],rid)).fetchone()
    if not row:
        raise ValueError('没有与该资源关联的已校验 PowerPoint 总览')
    ref,digest,count,sheets = row
    with _lock, ExitStack() as stack:
        source = folder/'original.pptx'
        reused = source.is_file() and sha256(source)==digest
        notice = ''
        if not reused:
            temp = stack.enter_context(tempfile.TemporaryDirectory(prefix='quark-runtime-',dir=STORE))
            source,notice = _download(ref,Path(temp),session_input)
            if source.stat().st_size!=item['bytes'] or sha256(source)!=digest:
                raise ValueError('夸克原件与总览哈希不符，未适配')
        pack = read_json(folder/'pack.json') if (folder/'pack.json').is_file() else {}
        public = folder/'public'
        if not (reused and pack.get('revision')==REVISION and pack['provenance']['sourceSha256']==digest
                and all((public/file).is_file() for file in ('preview.json','overview.png','template.pptx'))
                and all((public/f'{n:02d}.jpg').is_file() for n in range(1,count+1))):
            try:
                _build(source,item,digest,count,json.loads(sheets),folder)
            except BadZipFile as exc:
                raise ValueError('所选文件不是有效的 PPTX') from exc
        return dict(templateId=folder.name,resourceId=rid,reused=reused,slides=count,sourceRetained=True,notice=notice)
