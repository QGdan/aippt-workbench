"""整理 Dot 已完成快照。默认检查可复原的重复导出，--duplicates 只归档落选稿的独立工位文件。"""
import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile


ROOT = Path(__file__).resolve().parents[1]
DOT = ROOT/'annotation-workflow'
RUN = DOT/'runs/snapshot2-v1'
EXPORTS = RUN/'exports'
ARCHIVE = DOT/'archive/snapshot2-v1-partial-exports'
FILES = ('families','pages','native-queue','review-queue','audit-events')


def require(value, message):
    if not value:
        raise ValueError(message)


def check_path(path, parent):
    require(path.resolve()==path and path.parent==parent and path.is_relative_to(ROOT), f'路径异常 {path.name}')
    return path


def receipt(folder):
    check_path(folder, EXPORTS)
    require(re.fullmatch('[a-f0-9]{64}',folder.name), '导出编号无效')
    raw = check_path(folder/'receipt.json',folder).read_bytes()
    info = json.loads(raw)
    sums = info['files_sha256']
    key = json.dumps([info['manifest_id'],sums],sort_keys=True,separators=(',',':')).encode()
    require(info['digest']==folder.name==sha256(key).hexdigest() and set(sums)==set(FILES),
            f'导出回执不一致 {folder.name}')
    return raw,info


def current():
    bases = {json.loads(p.read_bytes())['base_digest'] for p in (RUN/'closeout-derived').glob('*/receipt.json')}
    require(len(bases)==1,'收尾修正未指向唯一完整底稿')
    folder = EXPORTS/bases.pop()
    _,info = receipt(folder)
    require(info['partial'] is False,'收尾底稿不完整')
    tables = {}
    for name in FILES:
        data = check_path(folder/(name+'.jsonl'),folder).read_bytes()
        require(sha256(data).hexdigest()==info['files_sha256'][name],f'完整底稿已变更 {name}')
        lines = data.splitlines(keepends=True)
        require(len(lines)==info['rows'][name],f'完整底稿行数异常 {name}')
        tables[name] = lines
    return info,tables


def ranges(path, positions, info, name):
    chunks = []
    digest = sha256()
    count = 0
    with path.open('rb') as source:
        for line in source:
            pos = positions.get(line)
            if pos is None:
                return None
            digest.update(line)
            count += 1
            if chunks and chunks[-1][1]==pos:
                chunks[-1][1] += 1
            else:
                chunks.append([pos,pos+1])
    require(count==info['rows'][name] and digest.hexdigest()==info['files_sha256'][name],
            f'分批回执与文件不符 {info["digest"]} / {name}')
    return chunks


def reproduce(record, base, tables, output=None):
    info = json.loads(record['receipt'])
    require(record['base']==base['digest'] and info['manifest_id']==base['manifest_id']
            and info['partial'] is True, '归档与完整底稿不匹配')
    for name in FILES:
        data = b''.join(line for start,end in record['ranges'][name] for line in tables[name][start:end])
        require(sha256(data).hexdigest()==info['files_sha256'][name],f'复原摘要不符 {name}')
        if output:
            (output/(name+'.jsonl')).write_bytes(data)
    if output:
        (output/'receipt.json').write_bytes(record['receipt'].encode('utf-8'))


def compact(run, base, tables):
    lookup = {k:{line:i for i,line in enumerate(v)} for k,v in tables.items()}
    count = size = kept = 0
    expected = {'receipt.json',*(name+'.jsonl' for name in FILES)}
    for folder in sorted(EXPORTS.iterdir()):
        if not re.fullmatch('[a-f0-9]{64}',folder.name) or folder.name==base['digest']:
            continue
        raw,info = receipt(folder)
        if (info['manifest_id']!=base['manifest_id'] or info['partial'] is not True or
                {p.name for p in folder.iterdir()}!=expected):
            kept += 1
            continue
        files = {k:check_path(folder/(k+'.jsonl'),folder) for k in FILES}
        stats = {k:f.stat() for k,f in files.items()}
        chunks = {k:ranges(f,lookup[k],info,k) for k,f in files.items()}
        if any(v is None for v in chunks.values()):
            kept += 1
            continue
        record = dict(base=base['digest'],receipt=raw.decode('utf-8'),ranges=chunks)
        if run:
            ARCHIVE.mkdir(exist_ok=True,parents=True)
            dest = check_path(ARCHIVE/(folder.name+'.json'),ARCHIVE)
            if not dest.exists():
                temporary = dest.with_suffix('.partial')
                temporary.write_text(json.dumps(record,separators=(',',':')),encoding='utf-8')
                temporary.replace(dest)
            saved = json.loads(dest.read_bytes())
            require(saved==record, '已有复原索引内容不同')
            reproduce(saved,base,tables)
            require(receipt(folder)[0]==raw and all(
                (p.stat().st_mtime_ns,p.stat().st_size)==(stats[k].st_mtime_ns,stats[k].st_size)
                for k,p in files.items()),'核验期间分批包被修改')
            for path in files.values():
                path.unlink()
            (folder/'receipt.json').unlink()
            folder.rmdir()
        count += 1
        size += sum(s.st_size for s in stats.values())
        if count%50==0:
            print(f'已逐行核对 {count} 份重复导出',flush=True)
    print(json.dumps(dict(applied=run,identicalSubsets=count,bytes=size,unchanged=kept)))


def duplicate_work(run):
    """Never edit the sealed inputs. Leave shared, mixed-source and unknown files in place."""
    from library_visual import read_only
    work = check_path(RUN/'work',RUN)
    dest = DOT/'archive/snapshot2-v1-duplicates'
    with closing(read_only(ROOT/'.aippt/resource-library/library.sqlite3')) as db, \
            closing(read_only(RUN/'stage.sqlite3')) as stage:
        meta = {k:json.loads(v) for k,v in db.execute('SELECT key,value FROM metadata')}
        require(meta['snapshot']==2 and meta['manifest']==stage.execute(
                "SELECT v FROM meta WHERE k='manifest_id'").fetchone()[0] and
                meta['stageRevision']==stage.execute('SELECT max(seq) FROM history').fetchone()[0],
                '标注清单或封存水位已变化')
        by_hash = dict(stage.execute('SELECT source,resource_id FROM families'))
        lost = {src:dict(code=q,retained=k) for src,rid,q,k in db.execute("""
            SELECT a.source_hash,a.rid,a.code,b.code FROM sources a
            JOIN sources b ON a.winner_rid=b.rid JOIN decks d ON d.rid=b.rid
            WHERE a.state='duplicate' AND b.state='published' AND a.duplicate_basis!=''
            AND a.source_hash!=b.source_hash""") if by_hash.get(src)==rid}
        require(len(lost)==meta['counts']['duplicates'],'正式库与工位来源不一致')
    prefixes = {}
    for key in by_hash:
        for n in (8,10,12,14,16,64):
            prefix = key[:n]
            prefixes[prefix] = key if prefix not in prefixes else None
    moves = []
    for worker in work.iterdir():
        if not worker.is_dir():
            continue
        check_path(worker,work)
        for part in ('templates','crops','evidence','drafts'):
            folder = check_path(worker/part,worker)
            if not folder.is_dir():
                continue
            for path in folder.iterdir():
                tokens = re.findall(r'(?<![0-9a-f])[0-9a-f]{8,64}(?![0-9a-f])',path.name)
                key = prefixes.get(tokens[0]) if len(tokens)==1 else None
                if tokens and key not in lost:
                    continue
                check_path(path,folder)
                if part=='drafts' and ('.jsonl' in path.name or path.suffix=='.json'):
                    try:
                        if path.suffix=='.json':
                            row = json.loads(path.read_bytes())
                            rows = row.get('sources',[row]) if isinstance(row,dict) else []
                        else:
                            rows = [json.loads(b) for b in path.read_bytes().splitlines() if b.strip()]
                        ids = {(r['source_sha256'],r['resource_id']) for r in rows}
                    except (ValueError,KeyError,TypeError):
                        continue
                    if len(ids)!=1:
                        continue
                    src,rid = ids.pop()
                    if src not in lost or by_hash[src]!=rid or (tokens and src!=key):
                        continue
                    key = src
                elif key not in lost or not (path.name==key or
                        (path.suffix.lower() in ('.jpg','.png') and len(tokens[0])>=10)):
                    continue
                relative = path.relative_to(work)
                target = dest/'work'/relative
                require(target.resolve()==target and target.is_relative_to(ROOT) and not target.exists(),
                        '归档已有同名项或路径异常')
                moves.append((key,path,target))
    print('可归档独立工位文件或目录',len(moves),'涉及落选稿',len({s for s,_,_ in moves}),
          dict(Counter(p.parent.name for _,p,_ in moves)),flush=True)
    if run and moves:
        dest.mkdir(parents=True,exist_ok=True)
        check_path(dest,DOT/'archive')
        with tempfile.NamedTemporaryFile('w',dir=dest,encoding='utf-8',prefix='mapping-',suffix='.json',
                                         delete=False) as log:
            json.dump(dict(manifest=meta['manifest'],revision=meta['stageRevision'],sources=lost,
                           paths={p.relative_to(work).as_posix():s for s,p,t in moves}),log,ensure_ascii=False,indent=2)
        for _,path,target in moves:
            target.parent.mkdir(parents=True,exist_ok=True)
            check_path(path,path.parent).rename(check_path(target,target.parent))
        require(all(t.exists() and not p.exists() for _,p,t in moves),'工位归档后核对未通过')
        print('已逐项回读归档位置',dest.relative_to(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true',help='实际清理或恢复；默认仅核对')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--restore',metavar='DIGEST',help='按原回执恢复指定的一份分批导出')
    mode.add_argument('--duplicates',action='store_true',help='按正式库映射归档落选稿的独立工位文件')
    args = parser.parse_args()
    if args.duplicates:
        duplicate_work(args.run)
        return
    base,tables = current()
    if not args.restore:
        compact(args.run,base,tables)
        return
    require(re.fullmatch('[a-f0-9]{64}',args.restore),'需要完整分批导出编号')
    record = json.loads(check_path(ARCHIVE/(args.restore+'.json'),ARCHIVE).read_bytes())
    require(json.loads(record['receipt'])['digest']==args.restore,'索引编号不符')
    dest = check_path(EXPORTS/args.restore,EXPORTS)
    if args.run:
        require(not dest.exists(),'原位置已有版本')
        with tempfile.TemporaryDirectory(dir=EXPORTS) as tmp:
            bundle = Path(tmp)/'bundle'
            bundle.mkdir()
            reproduce(record,base,tables,bundle)
            require(bundle.resolve().is_relative_to(EXPORTS),'还原位置异常')
            bundle.rename(dest)
    else:
        reproduce(record,base,tables)
    print('全部文件 SHA-256 与历史回执一致。')


if __name__=='__main__':
    main()
