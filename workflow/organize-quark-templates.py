"""按网盘真实目录关联预览与文稿，生成本机标签、建议名、可检索目录及可选的整理草案。"""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import sqlite3
import sys
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app/src'))
from pptflow.template_index import resource_id
from pptflow.quark_gallery import published_images
from pptflow.template_review import ensure_schema,decisions,selected
from pptflow.template_inventory import quark_identity as ident

DECK = {'.ppt', '.pptx'}
IMAGE = {'.jpg', '.png', '.jpeg', '.webp'}
PREVIEW = re.compile(r'缩略图|预览|效果图|总览图|preview', re.I)
# Only explicit clues. Never infer slide contents, quality, master or editability.
TOPICS = {
    '图表与组件': '数据图表|商务图标|小图标|逻辑图|逻辑版式|图表风格|配色方案|单独图形|逻辑页|图表页',
    '快闪与动效': '快闪|动画效果|轮播|转场|平滑切换|动态开场|旋转效果',
    '竞赛路演': '路演|融资|商业计划|创业计划|创赛|挑战杯|国赛|互联网\\+|创新创业',
    '教学答辩': '开题|毕业|答辩|教学|课件|说课|培训|教案|班会|教师|学生|学术|课堂',
    '职场与汇报': '总结|汇报|述职|年中|年终|复盘|工作计划|财务|简历|竞选|竞聘|求职|自我介绍',
    '企业与产品': '项目策划|项目计划|产品|企业|公司|招商|品牌|营销|商业|推广|商务|策划书|发布会',
    '活动与庆典': '颁奖|年会|节日|庆典|婚礼|婚庆|爱情|生日|新年|春节|晚会|活动|表白|情人节',
    '行业与文化': '旅游|美食|餐饮|中餐|西餐|水果|甜品|蔬菜|医疗|医学|医院|农业|环保|室内设计|城市建设|乡村|文化|读书|茶艺',
}
STYLES = {
    '国风': '中国风|国风|中式|古风|国潮|水墨|宋风|传统文化', '极简': '极简|简约|简致|简洁',
    '文艺': '文艺|治愈|清新|画册|杂志|北欧|日系|和风|手绘|插画|ins风', '商务': '商务|商业|欧美|大气',
    '科技': '科技|星空|未来|炫酷|数字化', '创意': '创意|扁平|卡通|时尚|快闪|抖音|动效|动态',
    '配色与质感': '鎏金|高级色|莫兰迪|马卡龙|黑白灰|大理石|轻奢|质感|配色',
}
KEYWORDS = '年终总结 工作汇报 工作总结 总结汇报 述职报告 毕业答辩 开题报告 培训课件 教师说课 个人简历 竞聘 简历 年会 颁奖 企业宣传 产品发布 项目策划 路演 融资 商业计划 创赛 国赛 快闪 图表 数据分析 图标 配色 逻辑 动态 静态 竖版 宽版 国潮 中式 水墨 鎏金 古风 极简 简约 莫兰迪 马卡龙 轻奢 北欧 日系 和风 手绘 卡通 扁平 画册 治愈 大理石 高级色 黑白灰 欧美 星空 时尚 清新 婚庆 节日 环保 医疗 科技 美食 农业'.split()


def records(path):
    with Path(path).open(encoding='utf-8-sig') as source:
        for line in source:
            if line.strip():
                yield json.loads(line)


def read_tree(state):
    if state['pending'] or not state.get('initialized'):
        raise ValueError('目录清点尚未完成')
    paths = [state['seed'], *(item['artifact'] for item in state['completed'].values())]
    digests, folders, files = set(), {}, {}
    for path in paths:
        with Path(path).open('rb') as stream:
            digests.add(file_digest(stream, 'sha256').hexdigest())
        for row in records(path):
            key = ident(row['fid'])
            row['parent'] = ident(row['parent_fid'])
            row['ext'] = Path(row['filename']).suffix.lower()
            if str(row.get('file_type')) == '0' or row.get('category') == 0:
                folders.setdefault(key, row)
            else:
                files.setdefault(key, row)
    if set(folders) != set(state['completed']):
        raise ValueError('缺少部分目录的清点记录')
    return sha256(''.join(sorted(digests)).encode()).hexdigest(), folders, files


def clean(name):
    value = unicodedata.normalize('NFKC', Path(name).stem).casefold()
    value = re.sub(r'\s+', '', value)
    return re.sub(r'([_-]?(?:预览图?|缩略图|拷贝|preview)|\.pptx?)$', '', value)


def sequence(value):
    # Used only for tentative suggestions within a designated preview folder.
    match = re.search(r'(?:^|[^0-9])(\d{1,4})\)?$', value)
    return int(match[1]) if match else None


def match_files(folders, files):
    decks = {k:v for k,v in files.items() if v['ext'] in DECK}
    images = {k:v for k,v in files.items() if v['ext'] in IMAGE}
    at, by_seq, children = defaultdict(list), defaultdict(list), defaultdict(list)
    for key, row in decks.items():
        parent = row['parent']
        name = clean(row['filename'])
        at[parent, name].append(key)
        if sequence(name) is not None:
            by_seq[parent, sequence(name)].append(key)
        if parent in folders:
            children[folders[parent]['parent']].append(parent)
    links, uncertain = defaultdict(list), defaultdict(set)
    for image_id, image in images.items():
        parent = image['parent']
        folder = folders.get(parent, {})
        title = folder.get('filename', '')
        name = clean(image['filename'])
        if not name or re.search('字体安装|买家指南|安装方法', name):
            continue
        search = [(parent, '同目录')]
        if PREVIEW.search(title):
            base = folder['parent']
            search.append((base, '下级预览目录'))
            siblings = set(children[base]) - {parent}
            if '动态' in title or '静态' in title:
                siblings = {k for k in siblings if folders[k]['filename'] in title}
            if len(siblings) == 1:
                search.append((next(iter(siblings)), '同套平行目录'))
        exact = [(key, reason) for pid,reason in search for key in at[pid,name]]
        if len(exact) == 1:
            key, reason = exact[0]
            links[key].append((image_id,reason))
        elif exact:
            for key, _ in exact:
                uncertain[key].add(image_id)
        elif len(search)>1 and sequence(name) is not None:
            for pid,_ in search:
                for key in by_seq[pid,sequence(name)]:
                    uncertain[key].add(image_id)
    for key in list(links):
        if len(links[key]) > 1:
            uncertain[key].update(i for i,_ in links.pop(key))
    return decks, images, {k:v[0] for k,v in links.items()}, uncertain


def classify(row, folders, rid, visual):
    parts, parent = [], row['parent']
    while parent in folders:
        folder = folders[parent]
        name = folder['filename']
        if '超豪华' in name or '800套工作总结' in name or '999+PPT' in name:
            break
        if not re.fullmatch('高级感简约古风教学|封面、主图款|0-详情展示描述页面.*', name):
            parts.append(name)
        parent = folder['parent']
    original = Path(row['filename']).stem.strip()
    clues = [*visual, original, *parts[:2]]
    def category(rules, fallback):
        return next((tag for clue in clues for tag, pattern in rules.items() if re.search(pattern,clue,re.I)),fallback)
    style = category(STYLES, '风格待审')
    topic = category(TOPICS, '风格套系' if style!='风格待审' else '用途待审')
    tags = list(dict.fromkeys([*visual, *(word for word in KEYWORDS if any(word in clue for clue in clues))]))
    if row['ext']=='.ppt':
        tags.append('旧版格式')
    if '静态' in tags and '动态' in tags:
        tags.remove('动态')
    label = re.sub(r'(?i)\b[\da-f-]{24,}\b|tukuppt-[a-z0-9]+|[\\/:*?"<>|\s]|唐峰旗舰店|唐峰|小浩浩素材|[Pp][Pp][Tt][Xx]?|模[板版]|旗舰店|【编号\d+】|【模板\d+】','',original)
    label = re.sub(r'---FSYC设计馆$|—\[\d+\]$|【[^】]*】','',label)
    label = re.sub(r'[（(]\d+[）)]$|^\d+(?=[\u4e00-\u9fff])|---+$','',label).strip('._-【】()（）')
    if not re.search('[\u4e00-\u9fff]',label) or label in ['素材','通用','源文件','完整','副本']:
        label = ''
    chunks = [topic]
    for tag in [*tags, style]:
        if tag in ('风格待审','旧版格式') or any(tag in word or word in tag for word in chunks):
            continue
        if len(chunks)<3 and (not label or tag not in label):
            chunks.append(tag)
    if label and not any(label in word for word in chunks):
        chunks.append(label[:22].rstrip('._-'))
    title = re.sub(r'[\\/:*?"<>|\x00-\x1f]', '', '_'.join(chunks))+'_Q'+rid[:10].upper()
    return topic, style, tags, title


def cached_previews(index):
    cached = {}
    if index.exists():
        with closing(sqlite3.connect(index.resolve().as_uri()+'?mode=ro', uri=True)) as db:
            for record, labels in db.execute("""SELECT record, result FROM resources LEFT JOIN labels
                    ON json_extract(record,'$.previewHash')=labels.hash WHERE json_extract(record,'$.source')='quark'"""):
                item = json.loads(record)
                tags = json.loads(labels) if labels else {}
                preview = item.get('previewFile') or ''
                if re.fullmatch('[a-f0-9]{64}\\.jpg', preview) and (index.parent/'previews'/preview).is_file():
                    cached[item['id']] = (ident(item['previewRef'][6:]), preview,
                                          tags.get('scenes',[])[:1]+tags.get('styles',[])[:2])
    return cached


def plan(task, records_by_key, files, anchor, field):
    groups = defaultdict(list)
    used = set()
    for key, entry in records_by_key.items():
        if not entry['planned']:
            continue
        for k in (key, entry['image']):
            row = files[k]
            groups[entry[field]].append(dict(fid=row['fid'], parent_fid=row['parent_fid'],
                origin_name=row['filename'], new_name=entry['title']+Path(row['filename']).suffix))
            used.add(k)
    proposal = dict(version=4, source_scope=[dict(path='/ppt',fid=anchor)], new_folders=[],operations=[],
                    unplanned=[dict(name=row['filename'],fid=row['fid'],reason='other')
                               for k,row in files.items() if k not in used])
    for n,(name,items) in enumerate(sorted(groups.items())):
        target = 's_group'+str(n)
        proposal['new_folders'].append(dict(plan_id=target,parent_fid=anchor,path='模板库 · '+name))
        proposal['operations'].append(dict(op='move',to=target,items=items))
    path = task/f'proposal-{field}.json'
    with path.open('x',encoding='utf8') as output:
        json.dump(proposal,output,ensure_ascii=False,indent=1)
    print(field,{name:len(items) for name,items in groups.items()},'included',len(used),'excluded',len(proposal['unplanned']))


def archive_locations(db, snapshot, listing):
    """Overlay current locations on the immutable source snapshot, using only observed identities."""
    db.execute('''CREATE TABLE IF NOT EXISTS archive_locations(
        snapshot INTEGER, asset_id TEXT, path TEXT, ref TEXT, folder TEXT,
        PRIMARY KEY(snapshot,asset_id))''')
    if listing:
        known = {row[0] for row in db.execute('SELECT resource_id FROM originals WHERE snapshot=? UNION ALL SELECT image_id FROM images WHERE snapshot=?',(snapshot,snapshot))}
        locations = []
        for path, artifact in listing.items():
            for row in records(artifact):
                ref = 'quark:'+row['fid']
                asset = resource_id(ref)
                if asset in known:
                    locations.append((snapshot,asset,path+'/'+row['filename'],ref,ident(row['parent_fid'])))
        if not locations:
            raise ValueError('没有匹配当前快照的归档文件')
        with db:
            db.execute('DELETE FROM archive_locations WHERE snapshot=?',(snapshot,))
            db.executemany('INSERT INTO archive_locations VALUES(?,?,?,?,?)',locations)
    return {key:dict(path=path,ref=ref,folder=folder) for key,path,ref,folder in db.execute(
        'SELECT asset_id,path,ref,folder FROM archive_locations WHERE snapshot=?',(snapshot,))}


def build_review_queue(db, snapshot, folders, files):
    """Keep suggested links outside preview_links. No cloud change or automatic promotion."""
    db.execute('CREATE TABLE IF NOT EXISTS template_review(snapshot INTEGER, resource_id TEXT, reason TEXT, details TEXT, PRIMARY KEY(snapshot,resource_id), FOREIGN KEY(snapshot,resource_id) REFERENCES originals)')
    db.execute('CREATE TABLE IF NOT EXISTS unlinked_images(snapshot INTEGER, image_id TEXT, category TEXT, PRIMARY KEY(snapshot,image_id), FOREIGN KEY(snapshot,image_id) REFERENCES images)')
    db.execute('DELETE FROM template_review WHERE snapshot=?',(snapshot,))
    db.execute('DELETE FROM unlinked_images WHERE snapshot=?',(snapshot,))
    attachments = defaultdict(list)
    for item in files.values():
        if item['ext'] not in DECK|IMAGE:
            attachments[item['parent']].append(item['filename'])
    for folder in folders.values():
        if re.search('字体|素材|音频|音乐|视频|配套|fonts',folder['filename'],re.I):
            attachments[folder['parent']].append(folder['filename']+'/')
    orphans = defaultdict(list)
    for image_id,path in db.execute("""SELECT image_id,path FROM images i WHERE snapshot=? AND NOT EXISTS
            (SELECT 1 FROM preview_links l WHERE l.snapshot=i.snapshot AND l.image_id=i.image_id)""",(snapshot,)):
        image = Path(path)
        folder = image.parent.name
        if re.search('指南|安装|教程|说明',folder+image.name):
            category = '说明或教程'
        elif re.search('预览|缩略|效果图|展示图',folder):
            category = '疑似预览'
            orphans[image.parent.parent].append(image)
        else:
            category = '其他图片'
        db.execute('INSERT INTO unlinked_images VALUES(?,?,?)',(snapshot,image_id,category))
    by_candidate = defaultdict(list)
    for rid,path in db.execute("""SELECT l.resource_id,i.path FROM preview_links l JOIN images i USING(snapshot,image_id)
            WHERE l.snapshot=? AND l.basis='待核对'""",(snapshot,)):
        by_candidate[rid].append(path)
    rows = db.execute("""SELECT o.resource_id,o.status,o.topic,o.path,r.folder FROM organization o JOIN originals r
        USING(snapshot,resource_id) LEFT JOIN archive_locations a ON a.snapshot=o.snapshot AND a.asset_id=o.resource_id
        WHERE o.snapshot=? AND a.path IS NULL""",(snapshot,)).fetchall()
    provisional = defaultdict(set)
    for rid,status,topic,path,parent in rows:
        if status!='未找到配图':
            continue
        source = Path(path)
        # Only a same-bundle nested folder and identical normalized full title are evidence.
        for picture in orphans.get(source.parent.parent,[]):
            title=clean(picture.name)
            if len(title)>=4 and not title.isdigit() and title in (clean(source.name),clean(source.parent.name+'.pptx')):
                provisional[picture.as_posix()].add(rid)
    recovered = defaultdict(list)
    for path,keys in provisional.items():
        if len(keys)==1:
            recovered[next(iter(keys))].append(path)
    for rid,status,topic,path,parent in rows:
        info = dict(candidates=sorted(by_candidate.get(rid,())),attachments=[],suggestions=sorted(recovered.get(rid,())))
        if status=='待核对':
            reason='配图待核对'
        elif status=='未找到配图':
            reason='需要补图'
        elif topic=='用途待审':
            reason='用途待审'
        else:
            reason='配套待核对'
            info['attachments']=sorted(attachments[parent])
        db.execute('INSERT INTO template_review VALUES(?,?,?,?)',(snapshot,rid,reason,json.dumps(info,ensure_ascii=False)))
    print('未归档文稿',dict(db.execute('SELECT reason,count(*) FROM template_review WHERE snapshot=? GROUP BY reason',(snapshot,))))
    print('未关联图片',dict(db.execute('SELECT category,count(*) FROM unlinked_images WHERE snapshot=? GROUP BY category',(snapshot,))))
    print('补图线索',len(recovered))


def write_review_report(db,snapshot,folder):
    """Human-readable review list. Do not publish signed references or authorize moves."""
    def cell(value):
        return str(value).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;').replace('|','&#124;').replace('`','&#96;').replace('[','&#91;').replace(']','&#93;').replace('\n',' ').replace('\r',' ')
    def rows(entries):
        return ['| '+' | '.join(cell(v) for v in row)+' |' for row in entries]
    lines=[f'# 夸克模板待处理清单 · 快照 {snapshot}', '',
           '本清单记录未归档文稿。仅人工确认项进入本地配对，配套文件名只表示位于相同目录。文稿编号可在[图库](http://127.0.0.1:8080/#settings/quark)查询。','']
    groups=defaultdict(list)
    reviews=decisions(db,snapshot)
    for rid,reason,details,origin in db.execute("""SELECT resource_id,reason,details,path FROM template_review
              JOIN organization USING(snapshot,resource_id) WHERE snapshot=? ORDER BY path""",(snapshot,)):
        info=json.loads(details)
        area='补图新线索' if info['suggestions'] else reason
        choices=reviews.get(rid,[])
        if choices:
            area={'approved':'人工确认','deferred':'已暂缓','rejected':'已排除','stale':'来源变化'}.get(
                'approved' if selected(choices) else choices[0]['decision'],area)
        clues=info['suggestions'] or info['candidates'] or info['attachments']
        groups[area].append(('Q'+rid[:10].upper(),origin,'、'.join(clues)))
    for reason in ('补图新线索','配图待核对','用途待审','配套待核对','需要补图','人工确认','已排除','已暂缓','来源变化'):
        if not groups[reason]:continue
        entries=groups[reason]
        lines += [f'## {reason}（{len(entries)} 份）','','| 编号 | 原件路径 | 待核对线索 |','|---|---|---|',*rows(entries),'']
    unlinked=db.execute("""SELECT category,path FROM unlinked_images JOIN images USING(snapshot,image_id)
                    WHERE snapshot=? ORDER BY category,path""",(snapshot,)).fetchall()
    lines += [f'## 自动配对及原候选未覆盖的图片（{len(unlinked)} 张）','',
              '此处包括上方新增的补图线索，不重复计为新增文稿。','','| 初步分类 | 图片位置 |','|---|---|',*rows(unlinked)]
    (folder/f'template-review-{snapshot}.md').write_text('\n'.join(lines)+'\n',encoding='utf8')


def organize(state, db, catalog, task, listing=None):
    digest, folders, files = read_tree(state)
    snap = db.execute('SELECT id FROM snapshots WHERE manifest_sha256=?',(digest,)).fetchone()
    if not snap:
        raise ValueError('请先使用 catalog-quark-templates.py --inventory-state 导入相同清单')
    snapshot = snap[0]
    decks, images, links, uncertain = match_files(folders, files)
    cache = cached_previews(ROOT/'.aippt/template-index/index.sqlite3')
    paths = {k:v['name'] for k,v in state['completed'].items()}
    def location(row):
        return paths.get(row['parent'],'ppt')+'/'+row['filename']
    assets = {row['parent'] for row in files.values() if row['ext'] not in DECK|IMAGE}
    assets.update(row['parent'] for row in folders.values() if re.search('字体|素材|音频|音乐|视频|配套|fonts',row['filename'],re.I))
    db.executescript('''
        CREATE TABLE IF NOT EXISTS organization(
            snapshot INTEGER, resource_id TEXT, path TEXT, suggested TEXT, topic TEXT, style TEXT, tags TEXT,
            evidence TEXT, status TEXT, planned INTEGER, PRIMARY KEY(snapshot,resource_id),
            FOREIGN KEY(snapshot,resource_id) REFERENCES originals(snapshot,resource_id));
        CREATE TABLE IF NOT EXISTS images(
            snapshot INTEGER, image_id TEXT, path TEXT, preview_ref TEXT, bytes INTEGER, PRIMARY KEY(snapshot,image_id));
        CREATE TABLE IF NOT EXISTS preview_links(
            snapshot INTEGER, resource_id TEXT, image_id TEXT, basis TEXT,
            PRIMARY KEY(snapshot,resource_id,image_id),
            FOREIGN KEY(snapshot,image_id) REFERENCES images(snapshot,image_id),
            FOREIGN KEY(snapshot,resource_id) REFERENCES originals(snapshot,resource_id));
    ''')
    ensure_schema(db)
    index, view, manifest, stems = {}, [], [], set()
    frozen = {rid:(title,topic,style,tags,evidence,planned) for rid,title,topic,style,tags,evidence,planned in db.execute(
        'SELECT resource_id,suggested,topic,style,tags,evidence,planned FROM organization WHERE snapshot=?',(snapshot,))}
    current = archive_locations(db, snapshot, listing)
    if current and task:
        raise ValueError('该快照已有归档记录。新整理任务需要从当前目录重新清点。')
    with db:
        db.execute('PRAGMA foreign_keys=ON')
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='unlinked_images'").fetchone():
            db.execute('DELETE FROM unlinked_images WHERE snapshot=?',(snapshot,))
        for table in ('preview_links','images','organization'):
            db.execute(f'DELETE FROM {table} WHERE snapshot=?',(snapshot,))
        db.executemany('INSERT INTO images(snapshot,image_id,path,preview_ref,bytes,updated_ms,cloud_hash) VALUES(?,?,?,?,?,?,?)',
            ((snapshot,resource_id('quark:'+row['fid']),location(row),'quark:'+row['fid'],row.get('size'),
              row.get('updated_at'),row.get('content_hash')) for row in images.values()))
        for key,row in decks.items():
            ref = 'quark:'+row['fid']
            rid = resource_id(ref)
            image,reason = links.get(key,(None,''))
            cached_key, thumbnail, visual = cache.get(rid,(None,'',[]))
            if not image or cached_key != image:
                thumbnail, visual = '', []
            topic,style,tags,title = classify(row,folders,rid,visual)
            if title.casefold() in stems:
                raise ValueError('建议名冲突，请扩展编号')
            stems.add(title.casefold())
            options = [image] if image else sorted(uncertain.get(key,()))
            status = '已关联' if image else '待核对' if options else '未找到配图'
            planned = bool(image and row['parent'] not in assets and topic!='用途待审')
            origin = location(row)
            evidence = '已有预览标签和文件线索' if visual else '文件名与目录'
            if current and rid in frozen:
                # Newly returned visual labels cannot rewrite the approved archive names.
                saved,topic,style,terms,evidence,planned=frozen[rid]
                title,tags=Path(saved).stem,json.loads(terms)
            db.execute('INSERT INTO organization VALUES(?,?,?,?,?,?,?,?,?,?)',
                (snapshot,rid,origin,title+Path(origin).suffix,topic,style,json.dumps(tags,ensure_ascii=False),evidence,status,planned))
            for k in options:
                db.execute('INSERT INTO preview_links VALUES(?,?,?,?)',
                    (snapshot,rid,resource_id('quark:'+images[k]['fid']),reason or '待核对'))
            current_deck = current.get(rid)
            current_preview = None
            if image:
                image_ref = 'quark:'+images[image]['fid']
                current_preview = current.get(resource_id(image_ref))
                manifest.append(dict(title=title,pptRef=current_deck['ref'] if current_deck else ref,
                                     previewRef=current_preview['ref'] if current_preview else image_ref,
                                     folder=current_deck['folder'] if current_deck else row['parent'],source='quark',matchBasis=reason))
            index[key]=dict(topic=topic,style=style,title=title,planned=planned,image=image)
            view.append(dict(_rid=rid,title=title+Path(origin).suffix,origin=origin,topic=topic,style=style,tags=tags,
                             status=status,reason=reason,planned=planned,preview=[location(images[k]) for k in options],
                             thumbnail=thumbnail,evidence=evidence,
                             current=current_deck['path'] if current_deck else '',
                             currentPreview=current_preview['path'] if current_preview else ''))
        build_review_queue(db,snapshot,folders,files)
        # Preserve automatic matches as evidence. Only overlay approved pairs on local exports.
        reviews=decisions(db,snapshot)
        published = published_images(db)
        exported = {resource_id(i['pptRef']) for i in manifest}
        for item in manifest:
            rid = resource_id(item['pptRef'])
            if rid in published:
                item.update(previewRef=published[rid]['imageRef'], matchBasis='原件重导')
        image_refs={iid:ref for iid,ref in db.execute('SELECT image_id,preview_ref FROM images WHERE snapshot=?',(snapshot,))}
        for record in view:
            rid=record.pop('_rid')
            if rid in published:
                live = published[rid]
                iid, thumbnail, _ = cache.get(rid, (None, '', []))
                record.update(status='已关联',reason='原件重导', preview=[live['picture']], currentPreview=live['picture'],
                              thumbnail=thumbnail if iid == ident(live['imageRef'][6:]) else '')
                if rid not in exported:
                    ref, folder = db.execute('SELECT ppt_ref,folder FROM originals WHERE snapshot=? AND resource_id=?',(snapshot,rid)).fetchone()
                    manifest.append(dict(title=Path(record['title']).stem,pptRef=ref,previewRef=live['imageRef'],
                                         folder=folder,source='quark',matchBasis='原件重导'))
                continue
            choices=reviews.get(rid,[])
            manual=selected(choices)
            if manual:
                record.update(status='已关联',reason='人工确认',preview=[manual['path']],reviewImage=manual['picture'])
                ref,folder=db.execute('SELECT ppt_ref,folder FROM originals WHERE snapshot=? AND resource_id=?',(snapshot,rid)).fetchone()
                manifest.append(dict(title=Path(record['title']).stem,pptRef=ref,previewRef=image_refs[manual['id']],
                                     folder=folder,source='quark',matchBasis='人工确认'))
            elif choices and all(c['decision']=='rejected' for c in choices):
                record.update(status='未找到配图',reason='已排除',preview=[])
    write_review_report(db,snapshot,catalog.parent)
    if task:
        if task.resolve() != Path(state['seed']).resolve().parent.parent or not task.name.startswith('organize-'):
            raise ValueError('整理草案应保存在对应的官方任务目录内')
        anchor = next(records(state['seed']))['parent_fid']
        for field in ('topic','style'):
            plan(task,index,files,anchor,field)
    dest = catalog.parent/f'paired-{snapshot}.jsonl'
    with dest.open('w',encoding='utf8',newline='\n') as output:
        for item in manifest:
            output.write(json.dumps(item,ensure_ascii=False)+'\n')
    view.sort(key=lambda i:(not i['thumbnail'],not i['planned'],i['topic'],i['title']))
    page = Path(__file__).with_name('quark-catalog.html').read_text('utf8')
    data = json.dumps(view,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
    (catalog.parent/'quark-library.html').write_text(page.replace('/*RECORDS*/[]',data),encoding='utf8')
    print('snapshot',snapshot,'images',len(images),'pairs',len(manifest),'cache',sum(bool(i['thumbnail']) for i in view),
        'counts',Counter(i['status'] for i in view),'planned',sum(i['planned'] for i in view),
        'evidence',Counter(i['evidence'] for i in view))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inventory-state',type=Path,required=True)
    parser.add_argument('--db',type=Path,default=ROOT/'.aippt/quark-client/template-catalog.sqlite3')
    parser.add_argument('--draft-dir',type=Path,help='可选，仅将两份未执行草案写入相应的官方整理任务目录')
    parser.add_argument('--locations',type=Path,help='当前归档目录路径到官方完整清单的 JSON 映射，按原件标识关联')
    args = parser.parse_args()
    state = json.loads(args.inventory_state.read_text('utf-8-sig'))
    with closing(sqlite3.connect(args.db.resolve().as_uri()+'?mode=rw',uri=True)) as db:
        listing = json.loads(args.locations.read_text('utf-8-sig')) if args.locations else None
        organize(state, db, args.db, args.draft_dir, listing)


if __name__ == '__main__':
    main()
