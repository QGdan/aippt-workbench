"""按正式库已确认的重复关系，归档夸克副本及其总览。默认只读本地计划，不操作同文件历史归档。"""
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from pathlib import Path
import argparse
import json
import runpy
import sys
import time

from library_visual import read_only,check

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT/'.aippt/quark-client'
LIBRARY = STORE.parent/'resource-library/library.sqlite3'
LOG = STORE/'preview-publications/archive'
sys.path.insert(0,str(ROOT/'app/src'))
from pptflow.template_inventory import quark_identity as identity
from pptflow.template_index import resource_id


def read(path):
    return json.loads(Path(path).read_bytes())


def known_paths():
    tree = read(STORE/'ppt-tree-20261215.json')
    listings = defaultdict(list)
    for entry in tree['completed'].values():
        listings[entry['name']].append(Path(entry['artifact']))
    for name,path in read(STORE/'topic-locations-20261215.json').items():
        listings[name].append(Path(path))
    with Path(tree['seed']).open(encoding='utf-8-sig') as f:
        parent = json.loads(f.readline())['parent_fid']
    return parent,listings


def plan():
    parent,listings = known_paths()
    files,folders,keep,move = {},{},set(),set()
    with closing(read_only(LIBRARY)) as db,closing(read_only(STORE/'template-catalog.sqlite3')) as raw:
        meta = {k:json.loads(v) for k,v in db.execute('SELECT key,value FROM metadata')}
        snap = meta['snapshot']
        links = [dict(r) for r in db.execute("""
            SELECT a.rid,a.code,a.source_hash,a.duplicate_basis,b.rid AS winner,b.code AS retained,
                   b.source_hash AS kept_hash,d.page_count,d.selection_reason
            FROM sources a JOIN sources b ON b.rid=a.winner_rid JOIN decks d ON d.rid=b.rid
            WHERE a.state='duplicate' AND b.state='published' ORDER BY a.code""")]
        check(len(links)==meta['counts']['duplicates'],'重复关系缺少胜出原件')
        for r in links:
            check(r['duplicate_basis'] and r['selection_reason'] and r['kept_hash']!=r['source_hash'],
                  '重复关系缺少可复查的选留理由')
            keep.add(r['winner'])
            move.add(r['rid'])
        check(not move.intersection(keep) and len(move)==len(links),'同一编号不得同时保留、归档')
        saved = {}
        for rid in sorted(keep | move):
            path,ref,size,sha = raw.execute("""
                SELECT coalesce(a.path,g.path),coalesce(a.ref,o.ppt_ref),o.bytes,r.source_hash
                FROM originals o JOIN organization g USING(snapshot,resource_id)
                JOIN rendered_overviews r USING(snapshot,resource_id)
                LEFT JOIN archive_locations a ON a.snapshot=o.snapshot AND a.asset_id=o.resource_id
                WHERE o.snapshot=? AND o.resource_id=?""",(snap,rid)).fetchone()
            check(resource_id(ref)==rid and Path(path).suffix.lower() in ('.ppt','.pptx')
                  and sha==db.execute('SELECT source_hash FROM sources WHERE rid=?',(rid,)).fetchone()[0],
                  '原件登记已变化')
            folder = Path(path).parent.as_posix()
            check(folder.startswith('ppt/') and '模板重复归档_' not in folder,'原位置异常')
            if folder not in saved:
                saved[folder] = {}
                for listing in listings[folder]:
                    with listing.open(encoding='utf-8-sig') as src:
                        for line in src:
                            item = json.loads(line)
                            saved[folder][identity(item['fid'])] = item
            original = saved[folder][identity(ref.removeprefix('quark:'))]
            check((original['filename'],original['size'])==(Path(path).name,size),'导出清单与原件不一致')
            f = original['parent_fid']
            check(identity(f)==identity(folders.setdefault(folder,f)),'相同路径存在多个源目录')
            pictures = raw.execute("""SELECT path,ref,bytes FROM published_sheets
                                    WHERE snapshot=? AND resource_id=? ORDER BY position""",(snap,rid)).fetchall()
            check(pictures and all(Path(p[0]).parent.as_posix()==folder and
                  Path(p[0]).suffix.lower() in ('.jpg','.jpeg') for p in pictures),'总览不在同一目录')
            for i,(name,ref,size) in enumerate([(path,ref,size),*pictures]):
                key = identity(ref.removeprefix('quark:'))
                check(key not in files,'不同版本共用同一云端文件，不能归档')
                files[key] = dict(rid=rid,kind='preview' if i else 'ppt',source=folder,
                                  name=Path(name).name,size=size,updated=None if i else original['updated_at'],
                                  archive=rid in move)
    return meta,parent,links,files,folders


def inventory(client,folders):
    def fetch(entry):
        name,fid = entry
        return name,{identity(v['fid']):v for v in client.browse(fid)}
    with ThreadPoolExecutor(3) as pool:
        return dict(pool.map(fetch,folders.items()))


def verify(v,entry):
    check(v and v['filename']==entry['name'] and v['size']==entry['size'] and
          (entry['updated'] is None or v['updated_at']==entry['updated']),
          f"夸克文件位置或版本不符 Q{entry['rid'][:10].upper()} / {entry['kind']}")


def apply(meta,parent,links,files,folders,prompt,date):
    api = runpy.run_path(str(ROOT/'workflow/publish-quark-previews.py'))
    client,folder = api['Client'](prompt),api['folder']
    name = '模板重复归档_'+date
    root = folder(client,name,parent)
    dest = {name:root,name+'/重复总览图':folder(client,'重复总览图',root)}
    counts = Counter((e['kind'],e['name'].casefold()) for e in files.values() if e['archive'])
    for item in files.values():
        if not item['archive']:
            continue
        folder_name = name if item['kind']=='ppt' else name+'/重复总览图'
        if counts[item['kind'],item['name'].casefold()]>1:
            suffix = 'Q'+item['rid'][:10].upper()
            dest[folder_name+'/'+suffix] = folder(client,suffix,dest[folder_name])
            folder_name += '/'+suffix
        item['target'] = folder_name
    live = inventory(client,{**folders,**dest})
    pending = defaultdict(list)
    for key,item in files.items():
        src = live[item['source']].get(key)
        if item['archive']:
            target = live[item['target']]
            if key in target:
                check(src is None,'归档与来源同时包含该版本')
                verify(target[key],dict(item,updated=None))
                continue
            check(all(r['filename'].casefold()!=item['name'].casefold() for r in target.values()),
                  '目标位置已有不同的同名文件')
            verify(src,item)
            pending[item['target']].append(src['fid'])
        else:
            verify(src,item)
    LOG.mkdir(parents=True,exist_ok=True)
    path = LOG/('library-duplicates-'+date+'.json')
    entry = dict(snapshot=meta['snapshot'],algorithm=meta['algorithm'],inputDigest=meta['inputDigest'],
                 root='ppt/'+name,links=links,files=files,verified=False)
    receipts = LOG/('library-moves-'+str(time.time_ns()))
    receipts.mkdir()
    api['write_json'](receipts/'plan.json',entry)
    moved = 0
    for folder_name,ids in pending.items():
        for start in range(0,len(ids),50):
            group = ids[start:start+50]
            response = client.call('move',*group,'--target-fid',dest[folder_name],
                                    receipt=receipts/f'move-{moved:04d}.json')
            check({identity(v) for v in response['fids']}=={identity(v) for v in group}
                  and identity(response['targetFid'])==identity(dest[folder_name]),'移动回执不符，须重新看目录')
            moved += len(group)
            print('已收到归档回执',moved,flush=True)
    if moved:
        live = inventory(client,{**folders,**dest})
    for key,item in files.items():
        if item['archive']:
            check(key not in live[item['source']],'来源目录仍包含副本')
            verify(live[item['target']].get(key),dict(item,updated=None))
        else:
            verify(live[item['source']].get(key),item)
    entry.update(verified=True,receipts=receipts.name,verifiedAt=datetime.now().astimezone().isoformat())
    api['write_json'](path,entry)
    print('已核对来源和归档，新增移动',moved,'项，归档目录',entry['root'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',action='store_true')
    p.add_argument('--date',default=datetime.now().strftime('%Y%m%d'),help='归档日期；续核同批时传原日期')
    p.add_argument('--session-input',help='执行云端操作时传入本次用户原话')
    opt = p.parse_args()
    datetime.strptime(opt.date,'%Y%m%d')
    meta,parent,links,files,folders = plan()
    stats = Counter(e['kind'] for e in files.values() if e['archive'])
    print('涉及目录',len(folders),'待核对副本',dict(stats),'保留原件',len({r['winner'] for r in links}),flush=True)
    if opt.run and links:
        if not opt.session_input:
            p.error('缺少夸克会话输入')
        apply(meta,parent,links,files,folders,opt.session_input,opt.date)


if __name__=='__main__':
    main()
