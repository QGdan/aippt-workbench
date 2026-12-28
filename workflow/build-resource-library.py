"""本机三库的唯一构建入口。默认只读；--run 校验总览并发布，--sync-visual 只增量同步封存记录。"""
import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'app/src'))
os.environ.setdefault('OPENBLAS_NUM_THREADS','3')

from pptflow.resource_library import location, update_counts, sync, save_report
from pptflow.resource_labels import STAGE, refresh
from library_visual import read_only, published, scan, check
from library_database import identify, populate, remove_nonproduction
from library_dedup import group, REVISION
from library_reexports import load_verified
from library_assets import reviewed_pages


def build(catalog, root, snapshot, decks, destination, workers):
    from pptflow.resource_native import available_packs, ingest
    out = destination.parent
    scan(root,decks,out,workers)
    by_hash,selected = available_packs(decks)
    records = identify(root,catalog,snapshot,decks,by_hash)
    verified,review = load_verified(decks,snapshot,out/'reexport-review.json',
                                  (root/'exported-previews').resolve(),workers)
    winners,selection = group(decks,snapshot,verified=verified)
    selection.update(review)
    print(f'按整套相似度去重，共清除 {len(decks)-len(winners)} 个重复版本。',flush=True)
    fd,name = tempfile.mkstemp(prefix='build-',suffix='.sqlite3',dir=out)
    os.close(fd)
    tmp = Path(name)
    try:
        with closing(sqlite3.connect(tmp)) as db:
            db.execute('PRAGMA cache_size=-98304')
            issues = reviewed_pages(out/'page-quality.json',decks,snapshot)
            populate(db,snapshot,records,decks,winners,REVISION,selection,issues)
            if STAGE.is_file():
                print('只读同步本快照已封存的检索字段和收尾修正。',flush=True)
                refresh(db)
            remove_nonproduction(db,winners)
            print('正在按保留版本核对原生能力。',flush=True)
            from contextlib import nullcontext
            with closing(read_only(destination)) if destination.is_file() else nullcontext() as previous:
                ingest(db,catalog,snapshot,winners,[entry for entry in selected if entry[0] in winners],previous)
            stats = update_counts(db)
            check(stats['pages']==sum(d['count'] for d in winners.values()) and
                  stats['retained']==len(winners) and stats['versions']==len(decks),'入库套数或页数不符')
            check(db.execute('PRAGMA foreign_key_check').fetchone() is None,'资源关联不完整')
            check(db.execute('PRAGMA quick_check').fetchone()[0]=='ok','资源数据库未通过 SQLite 完整性检查')
            db.execute('ANALYZE')
            db.commit()
        # Windows may briefly keep the old read-only handle open during a preview.
        for attempt in range(10):
            try:
                tmp.replace(destination)
                return stats
            except PermissionError:
                if attempt==9:
                    raise
                time.sleep(.25)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true',help='实际写入本地资源库')
    parser.add_argument('--sync-visual',action='store_true',help='只读接收新增和修订的封存记录')
    parser.add_argument('--workers',type=int,default=4,choices=range(1,9),help='同时解码的本地总览数')
    options = parser.parse_args()
    destination = location()
    root = destination.parent.parent/'quark-client'
    if options.sync_visual and options.run:
        result = sync()
    else:
        with closing(read_only(root/'template-catalog.sqlite3')) as catalog:
            snapshot = catalog.execute('SELECT max(snapshot) FROM organization').fetchone()[0]
            decks = published(catalog,snapshot)
            if options.run:
                result = build(catalog,root,snapshot,decks,destination,options.workers)
                notice = save_report()
                if notice:
                    print(notice,file=sys.stderr)
            else:
                result = dict(preview=True,snapshot=snapshot,versions=len(decks),
                              pages=sum(d['count'] for d in decks.values()),
                              operation='sync-visual' if options.sync_visual else 'build',
                              stageAvailable=STAGE.is_file(),indexAvailable=destination.is_file())
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
