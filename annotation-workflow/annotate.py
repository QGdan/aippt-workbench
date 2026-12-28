"""CLI for visual annotation staging only. Does not call an AI, open Quark, or import into production."""
import argparse,json,sys
from pathlib import Path
from collections import Counter
import catalog,models
from catalog import HOME,CAT,CACHE,js,sha,digest,require,dump,jload,freeze
from staging import (conn,find,get_family,crop,evidence,claim,submit,finish,progress,status,packet,template,ranges,handoff,
                     valid_name,run_dir,exclusive)
from exporting import export_rows
def strict_load(s):
    def fields(pairs):
        o={}
        for k,v in pairs:require(k not in o,"同一 JSON 对象重复字段："+k);o[k]=v
        return o
    return json.loads(s,object_pairs_hook=fields,parse_constant=lambda v:(_ for _ in ()).throw(ValueError("非标准 JSON "+v)))
def read_rows(p):return [strict_load(l) for l in Path(p).read_text(encoding="utf-8-sig").splitlines() if l.strip()]
def verify_map(run,db=CAT):
    summ=jload(Path(run)/"summary.json");snap=summ["snapshot"]
    cat=catalog.dbopen(db)
    try:
        expected=dict(cat.execute("""select r.source_hash,r.page_count from rendered_overviews r join published_overviews p
            on p.snapshot=r.snapshot and p.resource_id=r.resource_id where r.snapshot=? and not exists
            (select 1 from dedup_exclusions x where x.snapshot=r.snapshot and x.resource_id=r.resource_id)""",(snap,)))
    finally:cat.close()
    families=read_rows(Path(run)/"manifest.jsonl");shards=read_rows(Path(run)/"shards.jsonl");assigned={};want={};coh=Counter()
    for r in shards:
        total=0
        for src in r["sources"]:
            require(src not in assigned and src in expected,"分片重复/越范围")
            assigned[src]=(r["cohort"],r["shard"]);total+=expected[src]
        require(total==r["pages"],"分片页数不符")
    hs=__import__("hashlib").sha256(js([snap,summ["snapshot_manifest_sha256"],models.VERSION,models.PROTOCOL,catalog.fingerprint(),shards]).encode())
    segs=0;pages=0
    with conn(run) as c:
        for f in families:
            co,sh=f.pop("cohort"),f.pop("shard");src=f["source_sha256"];coh[co]+=1
            require(src not in want and assigned.get(src)==(co,sh),"分片与套系清单不符")
            real=find(c,src);require((real["cohort"],real["shard"],json.loads(real["payload"]))==(co,sh,f),"领取索引与清单不符")
            pnums=[]
            for s in f["segments"]:
                segs+=1;pnums.extend(range(s["first"],s["first"]+len(s["boxes"])))
            require(pnums==list(range(1,expected.get(src,-1)+1)) and len(pnums)==f["page_count"],"缺页、重页或不在原稿范围")
            want[src]=len(pnums);pages+=len(pnums);hs.update(js(f).encode());hs.update(b"\n")
        require(c.execute("select count(*) from families").fetchone()[0]==len(expected),"领取索引有额外套系")
    require(want==expected and set(assigned)==set(expected),"未覆盖全部正式主源")
    require((len(want),pages,segs,len(shards),hs.hexdigest())==(summ["families"],summ["pages"],summ["segments"],summ["shards"],summ["manifest_id"]),"总数或冻结指纹不符")
    return dict(manifest_id=hs.hexdigest(),families=len(want),pages=pages,segments=segs,shards=len(shards),missing_pages=0,duplicate_pages=0,
        wrong_family=0,cohorts=dict(coh),complete=True,scope="structural-only",jpeg_bytes_verified_at_freeze=summ["byte_hash_verified"])
def docs():
    out=HOME/"schemas";out.mkdir(exist_ok=True)
    for k,m in (("family",models.FamilyRow),("page",models.PageRow)):
        schema=m.model_json_schema();schema["$schema"]="https://json-schema.org/draft/2020-12/schema"
        exclusive(out/(k+".schema.json"),(json.dumps(schema,ensure_ascii=False,indent=2)+"\n").encode())
    vocab=dict(version=models.VERSION,protocol=models.PROTOCOL,family_fields=models.FD,page_fields=models.PD,values=models.V,
        statuses=["observed","inferred","needs-review","unobservable"],native_queue_fields=models.NATIVE,
        module_eligible_from_overview=False,authority="project staging vocabulary v1, not production DB schema")
    exclusive(out/"vocabulary.json",(json.dumps(vocab,ensure_ascii=False,indent=2)+"\n").encode())
    return dict(schemas=str(out),schema_hash=catalog.fingerprint())
def scope_worker(run,w):return Path(run)/"work"/valid_name(w)
def perform(a):
    run=run_dir(a.run);cmd=a.command
    if cmd=="schemas":return docs()
    if cmd=="freeze":return freeze(CAT,CACHE,run,a.snapshot,not a.metadata_only)
    if cmd=="verify":return verify_map(run)
    if cmd=="status":return status(run)
    if cmd=="list":
        with conn(run) as c:
            rows=c.execute("select f.source,f.resource_id,f.n,f.shard,j.worker,j.done from families f left join jobs j on f.source=j.source where f.cohort=? order by f.shard,f.source limit ? offset ?",(a.cohort,a.limit,a.offset))
            return [dict(r) for r in rows]
    if cmd=="claim":
        result=claim(run,a.worker,a.source,None if a.shard else a.cohort,a.shard,a.method)
        if result:
            dst=scope_worker(run,a.worker)/"drafts";dst.mkdir(parents=True,exist_ok=True)
            result.update(progress=progress(run,result["source"]),drafts_directory=str(dst))
        return result or {"available":False}
    if cmd=="handoff":return handoff(run,a.worker,a.token,a.to,a.method)
    if cmd=="progress":return progress(run,a.source)
    if cmd=="packet":
        r=packet(run,a.source);dest=scope_worker(run,a.worker)/"evidence"/r["source_sha256"]/"packet.json";exclusive(dest,(js(r)+"\n").encode())
        return dict(file=str(dest.resolve()),source_sha256=r["source_sha256"],page_count=r["page_count"],sheets=[{k:v for k,v in s.items() if k!="boxes_xywh_px"} for s in r["segments"]])
    if cmd=="crop":
        root=scope_worker(run,a.worker)/"crops";return [crop(run,a.source,i,root) for i in ranges(a.pages)]
    if cmd=="draft":
        require(bool(a.family)!=bool(a.pages),"选择 --family 或 --pages 之一")
        require(not a.reference_pages or a.family,"--reference-pages 仅限套级")
        if a.family:rows=[template(run,a.source,0,ranges(a.reference_pages) if a.reference_pages else None)];name="family"
        else:
            pp=ranges(a.pages);rows=[template(run,a.source,i) for i in pp];name="pages-"+"-".join(map(str,pp))
        dest=scope_worker(run,a.worker)/"templates"/rows[0]["source_sha256"]/(name+".jsonl");exclusive(dest,("".join(js(r)+"\n" for r in rows)).encode())
        return dict(template=str(dest.resolve()),rows=len(rows),editable_drafts=str(scope_worker(run,a.worker)/"drafts"),ready_to_submit=False)
    if cmd in ("validate","submit"):
        r=scope_worker(run,a.worker)/"drafts";p=Path(a.file).resolve()
        require(p.is_relative_to(r.resolve()) and p.is_file(),"仅接收该 worker 私有 drafts/ 内的 JSONL")
        return submit(run,a.worker,a.token,read_rows(p),a.replace,a.reason,dry=cmd=="validate")
    if cmd=="finish":return finish(run,a.worker,a.token)
    if cmd=="export":return export_rows(run,a.require_all)
def cli(args=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--run",default="snapshot2-v1",help="independent run name; use before subcommand")
    sp=p.add_subparsers(dest="command",required=True)
    for name in ("schemas","freeze","verify","status","list","claim","progress","packet","crop","draft","validate","submit","finish","handoff","export"):
        t=sp.add_parser(name)
        if name in ("list","claim"):
            t.add_argument("--cohort",choices=("pilot6","blind18","canary100","remainder"),default="pilot6")
        if name in ("packet","crop","draft","progress"):t.add_argument("--source",required=True,help="full source SHA-256, resource ID or unique Q... display ID")
        if name in ("claim","packet","crop","draft","validate","submit","finish","handoff"):t.add_argument("--worker",required=True)
        if name in ("validate","submit","finish","handoff"):t.add_argument("--token",required=True)
        if name in ("claim","handoff"):t.add_argument("--method",required=True,help="actual agent/model + prompt revision or human reviewer version")
        if name=="freeze":t.add_argument("--snapshot",type=int,default=2);t.add_argument("--metadata-only",action="store_true",help="NOT claimable")
        if name=="list":t.add_argument("--limit",type=int,default=20,choices=range(1,251),metavar="1..250");t.add_argument("--offset",type=int,default=0)
        if name=="claim":t.add_argument("--source");t.add_argument("--shard")
        if name=="crop":t.add_argument("--pages",required=True)
        if name=="draft":t.add_argument("--pages");t.add_argument("--family",action="store_true");t.add_argument("--reference-pages")
        if name in ("validate","submit"):t.add_argument("--file",required=True);t.add_argument("--replace");t.add_argument("--reason")
        if name=="export":t.add_argument("--require-all",action="store_true")
        if name=="handoff":t.add_argument("--to",required=True)
    a=p.parse_args(args)
    try:print(json.dumps(perform(a),ensure_ascii=False,indent=2));return 0
    except (ValueError,OSError,__import__("sqlite3").Error,KeyError) as e:print("BLOCKED: "+str(e),file=sys.stderr);return 2
if __name__=="__main__":raise SystemExit(cli())
