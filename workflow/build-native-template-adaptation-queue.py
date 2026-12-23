# Build the private staged queue of unique Quark originals for native template adaptation.
import argparse,json,sqlite3
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
STORE=ROOT/'.aippt/quark-client';CATALOG=STORE/'template-catalog.sqlite3';ERRORS=STORE/'preview-publications/source-errors.json'
OUTPUT=ROOT/'.aippt/template-packs/adaptation-queue.json'
LABELS=('快闪','轮播','动态')

def build(snapshot=None):
    errors=json.loads(ERRORS.read_text('utf-8-sig')) if ERRORS.is_file() else {}
    with sqlite3.connect(CATALOG) as db:
        db.row_factory=sqlite3.Row
        snapshot=snapshot or db.execute('select max(snapshot) from organization').fetchone()[0]
        native={r['resource_id']:r['pack_id'] for r in db.execute('''select s.resource_id,f.pack_id from family_sources s join deck_families f using(family_id) where s.snapshot=?''',(snapshot,))}
        published={r['resource_id'] for r in db.execute('select resource_id from published_overviews where snapshot=?',(snapshot,))}
        rendered={r['resource_id']:r['page_count'] for r in db.execute('select resource_id,page_count from rendered_overviews where snapshot=?',(snapshot,))}
        rows=db.execute('''select o.resource_id,o.path,o.suggested,o.topic,o.style,o.tags,r.bytes,o.status,a.path current_path
          from organization o join originals r using(snapshot,resource_id)
          left join archive_locations a on a.snapshot=o.snapshot and a.asset_id=o.resource_id
          where o.snapshot=? and not exists(select 1 from dedup_exclusions d where d.snapshot=o.snapshot and d.resource_id=o.resource_id)
          order by o.topic,o.style,o.resource_id''',(snapshot,)).fetchall()
    queue=[];excluded=Counter();label_counts=Counter();source_bytes=0
    for row in rows:
        tags=json.loads(row['tags'] or '[]');name=row['path'] or '';size=row['bytes'] or 0
        explicit=[v for v in LABELS if v in name or v in tags]
        bad=row['resource_id'] in errors
        large=size>50_000_000
        ext=Path(name).suffix.lower()
        if large:excluded['over_50mb']+=1
        if explicit:
            excluded['explicit_label']+=1
            for v in explicit:label_counts[v]+=1
        if bad:excluded['source_error_manifest']+=1
        if ext not in ('.ppt','.pptx'):excluded['unsupported_extension']+=1
        if large or explicit or bad or ext not in ('.ppt','.pptx'):continue
        rid=row['resource_id'];code='Q'+rid[:10].upper()
        queue.append(dict(resourceId=rid,code=code,title=row['suggested'],sourcePath=name,currentPath=row['current_path'],
            topic=row['topic'],style=row['style'],tags=tags,bytes=size,extension=ext,pageCount=rendered.get(rid),
            overviewPublished=rid in published,nativePack=native.get(rid),status='source-associated' if rid in native else 'pending-native-adaptation'))
        source_bytes+=size
    return dict(snapshot=snapshot,generatedFrom='template-catalog.sqlite3',uniqueOriginals=len(rows),queueCount=len(queue),
        alreadyAssociated=sum(bool(r['nativePack']) for r in queue),pending=sum(not r['nativePack'] for r in queue),
        sourceBytes=source_bytes,excluded=dict(excluded),excludedLabelCounts=dict(label_counts),items=queue)

def main():
    p=argparse.ArgumentParser(description='Create private native adaptation intake queue.');p.add_argument('--snapshot',type=int);p.add_argument('--output',type=Path,default=OUTPUT);a=p.parse_args()
    result=build(a.snapshot);a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('snapshot','uniqueOriginals','queueCount','alreadyAssociated','pending','sourceBytes','excluded','excludedLabelCounts')},ensure_ascii=False))
if __name__=='__main__':main()
