"""基于已验证 PPTX 源哈希建立夸克模板去重表并隐藏重复记录。"""
import argparse, json, shutil, sqlite3, time
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
STORE=ROOT/'.aippt/quark-client'; DB=STORE/'template-catalog.sqlite3'; ARCHIVE=STORE/'preview-publications/archive'; MANIFEST=ARCHIVE/'dedup-v1.json'
SCHEMA='CREATE TABLE IF NOT EXISTS dedup_exclusions (snapshot INTEGER NOT NULL, resource_id TEXT NOT NULL, canonical_resource_id TEXT NOT NULL, source_hash TEXT NOT NULL, reason TEXT NOT NULL, archived_path TEXT, PRIMARY KEY(snapshot, resource_id)); CREATE INDEX IF NOT EXISTS idx_dedup_canonical ON dedup_exclusions(snapshot, canonical_resource_id);'
def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--apply',action='store_true'); args=ap.parse_args()
 with sqlite3.connect(DB) as db:
  db.row_factory=sqlite3.Row; snap=db.execute('select max(snapshot) from organization').fetchone()[0]
  db.executescript(SCHEMA)
  archived={r['resource_id']:r['archived_path'] for r in db.execute('select resource_id,archived_path from dedup_exclusions where snapshot=?',(snap,))}
  old_manifest={}
  if MANIFEST.is_file():
   try: old_manifest=json.loads(MANIFEST.read_text(encoding='utf-8-sig'))
   except (OSError,ValueError): old_manifest={}
  query='select o.resource_id,o.path,o.suggested,o.topic,o.style,a.path current,a.ref current_ref,r.ppt_ref,r.bytes,o.status from organization o join originals r using(snapshot,resource_id) left join archive_locations a on a.snapshot=o.snapshot and a.asset_id=o.resource_id where o.snapshot=?'
  rows={r['resource_id']:dict(r) for r in db.execute(query,(snap,))}
  hashes=defaultdict(list)
  for r in db.execute('select resource_id,source_hash from rendered_overviews where snapshot=? and source_hash is not null and source_hash<>""',(snap,)): hashes[r['source_hash']].append(r['resource_id'])
  groups={h:ids for h,ids in hashes.items() if len(ids)>1}; published={r['resource_id']:dict(r) for r in db.execute('select resource_id,path,ref,bytes from published_overviews where snapshot=?',(snap,))}
  def score(rid):
   r=rows[rid]; return (bool(r.get('current')),bool(rid in published),bool(r.get('current_ref')),rid)
  exclusions=[]; manifest_groups=[]
  for h,ids in sorted(groups.items()):
   keep=max(ids,key=score); group=[]
   for rid in sorted(ids):
    r=rows[rid]; item=dict(resourceId=rid,originalPath=r['path'],currentPath=r['current'],suggested=r['suggested'],topic=r['topic'],style=r['style'],pptRef=r['ppt_ref'],currentRef=r['current_ref'],preview=published.get(rid),archivedPath=archived.get(rid))
    if rid!=keep: exclusions.append((snap,rid,keep,h,'same_source_sha256',None)); item['duplicateOf']=keep
    else: item['canonical']=True
    group.append(item)
   manifest_groups.append(dict(sourceHash=h,canonical=keep,items=group))
  ARCHIVE.mkdir(parents=True,exist_ok=True); out=dict(version=1,snapshot=snap,createdAt=time.strftime('%Y-%m-%d %H:%M:%S'),groups=len(groups),duplicateResources=len(exclusions),canonicalResources=len(groups),groupsData=manifest_groups,archivedResources=sum(bool(archived.get(row['resource_id'])) for row in db.execute('select resource_id from dedup_exclusions where snapshot=?',(snap,))),archiveRoot=old_manifest.get('archiveRoot','ppt/模板重复归档_20261219'),imageArchive=old_manifest.get('imageArchive','ppt/模板重复归档_20261219/重复总览图'),archiveReceiptDir=old_manifest.get('archiveReceiptDir'))
  if args.apply:
   backup=ARCHIVE/f'template-catalog-pre-dedup-{time.strftime("%Y%m%d-%H%M%S")}.sqlite3'; db.commit(); shutil.copy2(DB,backup); db.executescript(SCHEMA); db.executemany('insert into dedup_exclusions(snapshot,resource_id,canonical_resource_id,source_hash,reason,archived_path) values(?,?,?,?,?,?) on conflict(snapshot,resource_id) do update set canonical_resource_id=excluded.canonical_resource_id,source_hash=excluded.source_hash,reason=excluded.reason',exclusions); db.commit(); out['backup']=str(backup); out['applied']=True
  MANIFEST.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8'); print(json.dumps(dict(snapshot=snap,groups=len(groups),duplicateResources=len(exclusions),canonicalResources=len(groups),manifest=str(MANIFEST),applied=args.apply,backup=out.get('backup')),ensure_ascii=False))
if __name__=='__main__': main()
