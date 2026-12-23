"""从夸克官方检索或目录清单建立本机原件目录，保留无预览的 PPT 和 PPTX。"""
import argparse
from contextlib import closing
from hashlib import file_digest, sha256
import html
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'app/src'))
from pptflow.template_index import resource_id
from pptflow.template_inventory import quark_identity

DEFAULT_DB = ROOT / '.aippt/quark-client/template-catalog.sqlite3'
SCHEMA = '''
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY, manifest_sha256 TEXT UNIQUE NOT NULL,
    artifacts TEXT NOT NULL, imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS originals (
    snapshot INTEGER NOT NULL REFERENCES snapshots(id), resource_id TEXT NOT NULL,
    filename TEXT NOT NULL, bytes INTEGER, folder TEXT, updated_ms INTEGER,
    ppt_ref TEXT NOT NULL, path_metadata TEXT, cloud_hash TEXT,
    PRIMARY KEY (snapshot, resource_id)
);
CREATE VIEW IF NOT EXISTS candidates AS
    SELECT snapshot, resource_id, filename, bytes, folder, updated_ms,
           CASE WHEN bytes IS NOT NULL THEN count(*) OVER (PARTITION BY snapshot, filename, bytes) END AS name_size_count,
           CASE WHEN bytes IS NOT NULL THEN count(*) OVER (PARTITION BY snapshot, bytes) END AS size_count
    FROM originals;
'''


def load_snapshot(db, paths):
    # One invocation represents one scope. Do not infer removals from a different search.
    files = {}
    for path in paths:
        with path.open('rb') as source:
            files[file_digest(source, 'sha256').hexdigest()] = path
    digest = sha256(''.join(sorted(files)).encode()).hexdigest()
    previous = db.execute('SELECT id FROM snapshots WHERE manifest_sha256=?', (digest,)).fetchone()
    if previous:
        return previous[0]
    artifacts = json.dumps({key: path.name for key, path in files.items()}, ensure_ascii=False)
    snapshot = db.execute('INSERT INTO snapshots(manifest_sha256, artifacts) VALUES (?, ?)',
                          (digest, artifacts)).lastrowid
    for key in sorted(files):
        path = files[key]
        with path.open(encoding='utf-8-sig') as source:
            for line_number, line in enumerate(source, 1):
                if not line.strip():
                    continue
                row = json.loads(line)
                name = row.get('filename')
                if not name or not row.get('fid'):
                    raise ValueError(f'{path.name} 第 {line_number} 行缺少原始文件名或引用，请使用官方完整清单')
                if str(row.get('file_type')) == '0' or row.get('category') == 0:
                    continue
                if Path(name).suffix.lower() not in ('.ppt', '.pptx'):
                    continue
                ref = 'quark:' + row['fid']
                folder = quark_identity(row['parent_fid']) if row.get('parent_fid') else None
                metadata = json.dumps(row.get('full_path'), ensure_ascii=False)
                db.execute('''INSERT INTO originals VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(snapshot, resource_id) DO UPDATE SET filename=excluded.filename,
                    bytes=excluded.bytes, folder=excluded.folder, updated_ms=excluded.updated_ms,
                    ppt_ref=excluded.ppt_ref, path_metadata=excluded.path_metadata, cloud_hash=excluded.cloud_hash
                    WHERE coalesce(excluded.updated_ms, -1) >= coalesce(originals.updated_ms, -1)''',
                    (snapshot, resource_id(ref), name, row.get('size'), folder, row.get('updated_at'),
                     ref, metadata, row.get('content_hash')))
    return snapshot


def summarize(db, snapshot):
    return dict(db.execute('''SELECT count(*) AS files, count(DISTINCT folder) AS folders,
        count(DISTINCT filename) AS names, sum(bytes) AS knownBytes, count(bytes) AS sized,
        count(CASE WHEN size_count > 1 THEN 1 END) AS sameSizeFiles,
        count(CASE WHEN name_size_count > 1 THEN 1 END) AS sameNameSizeFiles,
        (SELECT count(*) FROM (SELECT 1 FROM originals WHERE snapshot=? AND bytes IS NOT NULL
            GROUP BY filename, bytes HAVING count(*)>1)) AS sameNameSizeGroups
        FROM candidates WHERE snapshot=?''', (snapshot, snapshot)).fetchone())


def write_report(db, snapshot, stats, path):
    def cell(value):
        text = html.escape(str(value)).replace('\r', ' ').replace('\n', ' ')
        for char in r'\|[]*`_~':
            text = text.replace(char, f'&#{ord(char)};')
        return text

    lines = [f'# 夸克演示文稿原件目录 · 快照 {snapshot}', '',
             f"共 {stats['files']} 份文件，{stats['folders']} 个已知父目录，{stats['names']} 种文件名。"
             f"其中 {stats['sameNameSizeGroups']} 组同名同大小，共 {stats['sameNameSizeFiles']} 份。", '',
             '仅列出导入清单中的演示文稿。目录编号仅用于本快照内区分来源。可按文件名查找。', '',
             '同名同大小和仅同大小都只是核对线索。尚未核验原件内容、使用许可和可编辑性。', '',
             '| 文件名 | 字节 | 目录编号 | 待核对 | 本机索引 ID |', '|---|---:|---:|---|---|']
    for row in db.execute('''SELECT *, dense_rank() OVER (ORDER BY folder) AS folder_no
            FROM candidates WHERE snapshot=? ORDER BY name_size_count>1 DESC, filename, bytes, folder''', (snapshot,)):
        match = '同名同大小' if (row['name_size_count'] or 0) > 1 else '仅同大小' if (row['size_count'] or 0) > 1 else ''
        folder = row['folder_no'] if row['folder'] else '未知'
        size = f"{row['bytes']:,}" if row['bytes'] is not None else '未知'
        lines.append(f"| {cell(row['filename'])} | {size} | {folder} | {match} | `{row['resource_id']}` |")
    path.write_text('\n'.join(lines)+'\n', encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('artifacts', type=Path, nargs='*', help='同一范围的官方 search / browse JSONL，可一次传入多个文件')
    parser.add_argument('--inventory-state', type=Path, help='读取 inventory-quark-templates.py 完成的目录清点记录')
    parser.add_argument('--db', type=Path, default=DEFAULT_DB)
    args = parser.parse_args()
    if bool(args.artifacts) == bool(args.inventory_state):
        parser.error('请提供官方 JSONL 清单或 --inventory-state，二选一')
    if args.inventory_state:
        state = json.loads(args.inventory_state.read_text(encoding='utf-8-sig'))
        if not state.get('initialized') or state['pending']:
            parser.error('目录清点尚未完成，请继续原断点，或用单独的 JSONL 建立局部快照')
        args.artifacts = [Path(state['seed']), *(Path(item['artifact']) for item in state['completed'].values())]
    args.db.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(args.db)) as db:
        db.row_factory = sqlite3.Row
        db.executescript(SCHEMA)
        with db:
            snapshot = load_snapshot(db, args.artifacts)
        stats = summarize(db, snapshot)
        report = args.db.with_name(f'{args.db.stem}-{snapshot}.md')
        write_report(db, snapshot, stats, report)
        print(json.dumps(dict(snapshot=snapshot, **stats, db=str(args.db), report=str(report)), ensure_ascii=False))


if __name__ == '__main__':
    main()
