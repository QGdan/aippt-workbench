"""Snapshot export for the independent reviewer. Writes only immutable staging bundles."""
import hashlib,json,shutil,tempfile
from pathlib import Path
from collections import defaultdict
from staging import conn,meta
from catalog import js,sha,digest,dump,jload,require
def export_rows(run,require_all=False):
    root=Path(run)/"exports";root.mkdir(exist_ok=True)
    temp=Path(tempfile.mkdtemp(prefix="building-",dir=root))
    files=("families","pages","native-queue","review-queue","audit-events");counts={k:0 for k in files}
    w={k:(temp/(k+".jsonl")).open("w",encoding="utf-8",newline="\n") for k in files}
    def add(k,row):w[k].write(js(row)+"\n");counts[k]+=1
    try:
        with conn(run) as c:
            fid=meta(c,"manifest_id");total=c.execute("select count(*) from families").fetchone()[0]
            jobs=c.execute("select f.source,f.payload,f.n,j.worker,j.method from families f join jobs j on j.source=f.source where j.done=1 order by f.source").fetchall()
            if require_all:require(len(jobs)==total,"全量未齐：部分导出不是完整库")
            for src,payload,n,worker,method in jobs:
                family=json.loads(payload);coverage=defaultdict(list);fam=None;seen=0
                for p,rh,item in c.execute("select p,row_hash,payload from staged where source=? order by p",(src,)):
                    r=json.loads(item);require(sha(js(r).encode())==rh,"暂存行校验失败")
                    out={**r,"staged_row_sha256":rh,"production_approved":False}
                    if p:
                        seen+=1;require(p==seen,"已封存套系出现错页")
                        roles=r["labels"]["role"]["values"];coverage[roles[0] if roles else "unresolved"].append(p)
                        add("pages",out)
                    else:fam=out
                    unknown=[k for k,v in r["labels"].items() if v["status"] in ("unobservable","needs-review")]
                    quality=r["labels"].get("qualityEvidence",{}).get("values",[])
                    flags=[v for v in quality if v in ("blur","blocked","visible-clipping","tiny-text","low-contrast")]
                    if unknown or flags:
                        add("review-queue",dict(source_sha256=src,resource_id=r["resource_id"],source_page=p or None,unknown_fields=unknown,quality_flags=flags,staged_row_sha256=rh))
                    if r["native"]["status"]!="not-checked":
                        add("native-queue",dict(source_sha256=src,resource_id=r["resource_id"],source_page=p or None,request=r["native"],staged_row_sha256=rh))
                require(fam is not None and seen==n,"封存缺页或缺套记录")
                fam.update(pageRoleCoverage=dict(coverage),provenance=dict(snapshot=fam["snapshot"],source_sha256=src,
                    resource_id=family["resource_id"],original_filename=family["filename"],alias_resource_ids=family["alias_resource_ids"],
                    rights="not-verified",native="not-certified",page_count=n,segments=[{k:s[k] for k in ("first","hash","width","height")} for s in family["segments"]]))
                add("families",fam)
                for ts,a,op,detail in c.execute("select ts,action,worker,detail from history where source=? order by seq",(src,)):
                    add("audit-events",dict(ts=ts,source_sha256=src,action=a,worker=op,detail=json.loads(detail)))
        for io in w.values():io.close()
        sums={k:digest(temp/(k+".jsonl")) for k in files}
        ident=sha(js([fid,sums]).encode()); dest=root/ident
        receipt=dict(digest=ident,manifest_id=fid,rows=counts,files_sha256=sums,partial=counts["families"]<total,production_approved=False,scope="sealed-visual-staging-only")
        dump(temp/"receipt.json",receipt)
        if dest.exists():
            require(jload(dest/"receipt.json")==receipt and all(digest(dest/(k+".jsonl"))==sums[k] for k in files),"既有导出包已损坏，不能重用")
        else:
            try:temp.rename(dest)
            except FileExistsError:require(jload(dest/"receipt.json")==receipt,"同时导出的内容发生冲突")
        return dict(**receipt,directory=str(dest.resolve()))
    finally:
        for io in w.values():io.close()
        if temp.exists() and temp.is_relative_to(root) and temp.name.startswith("building-"):shutil.rmtree(temp)
