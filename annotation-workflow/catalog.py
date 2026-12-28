"""Freeze an immutable local evidence map. No network access or production writes."""
import hashlib,json,os,re,shutil,sqlite3,tempfile
from pathlib import Path
from collections import Counter,defaultdict
from PIL import Image
from models import VERSION,PROTOCOL,FamilyRow,PageRow
HOME=Path(__file__).resolve().parent
PROJECT=HOME.parent
CAT=PROJECT/".aippt/quark-client/template-catalog.sqlite3"
CACHE=PROJECT/".aippt/quark-client/exported-previews"
def js(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def require(test,msg):
    if not test:raise ValueError(msg)
def jload(p):return json.loads(Path(p).read_text(encoding="utf-8-sig"))
def dump(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
@__import__("functools").lru_cache(maxsize=1)
def fingerprint():return sha(js([VERSION,PROTOCOL,FamilyRow.model_json_schema(),PageRow.model_json_schema()]).encode())
def safe(root,rel):
    p=(Path(root)/rel).resolve()
    require(not Path(rel).is_absolute() and p.is_relative_to(Path(root).resolve()) and p!=Path(root).resolve(),"路径不在证据目录")
    return p
def canonical_ref(f):return "Q"+f["resource_id"][:10].upper()
def grid_matches(s,pos):
    # Check the actual exporter's normal 2048/3 layout, never synthesize a missing box.
    boxes=s["boxes"]; start=1 if pos==1 else 0
    width=s["width"]-48
    if start and (boxes[0][0:3]!=[24,24,width]):return False
    body=boxes[start:]
    if not body:return True
    w=(width-32)//3; h=body[0][3]
    top=(24+boxes[0][3]+16) if start else 24
    return all(b==[24+(i%3)*(w+16),top+(i//3)*(h+16),w,h] for i,b in enumerate(body))
def dbopen(p):
    c=sqlite3.connect(Path(p).resolve().as_uri()+"?mode=ro",uri=True)
    c.row_factory=sqlite3.Row;c.execute("pragma query_only=on");c.execute("begin");return c
def families(c,cache,snapshot,byte_hash):
    heads=dict(c.execute("select resource_id,sheet_hash from published_overviews where snapshot=?",(snapshot,)))
    require(heads,"没有正式发布的总览")
    pub=defaultdict(dict)
    for rid,pos,h,n in c.execute("select resource_id,position,sheet_hash,bytes from published_sheets where snapshot=?",(snapshot,)):
        require(pos not in pub[rid],"发布分段位置重复");pub[rid][pos]=(h,n)
    excluded=set();aliases=defaultdict(list)
    for r,canon,h in c.execute("select resource_id,canonical_resource_id,source_hash from dedup_exclusions where snapshot=?",(snapshot,)):
        excluded.add(r);aliases[canon].append((r,h))
    heads={rid:h for rid,h in heads.items() if rid not in excluded}
    pub={rid:parts for rid,parts in pub.items() if rid not in excluded}
    require(set(pub)==set(heads),"主资源的发布主表与分段资源集合不一致")
    seen=set(); emitted=set()
    for r in c.execute("""select r.resource_id,r.source_hash,r.page_count,r.profile_revision,r.sheets,o.filename
        from rendered_overviews r join originals o on o.snapshot=r.snapshot and o.resource_id=r.resource_id
        where r.snapshot=? order by r.source_hash,r.resource_id""",(snapshot,)):
        rid,src,n,profile,serialized,filename=r
        if rid not in heads:continue
        require(rid not in excluded and rid not in emitted and src not in seen,"正式资源含别名、重复源或编号")
        require(bool(re.fullmatch("[a-f0-9]{32}",rid)) and bool(re.fullmatch("[a-f0-9]{64}",src)),"源身份格式错")
        seen.add(src);emitted.add(rid)
        require(all(h==src for _,h in aliases[rid]),"别名与主版本源不一致")
        nxt=1;ss=[];files=json.loads(serialized)
        require(len(files)==len(pub[rid]) and files and files[0]["hash"]==heads[rid],"分段或首图发布证据冲突")
        for pos,s in enumerate(files,1):
            h=s["hash"];expected=pub[rid].get(pos);rel=s["path"]
            require(expected and h==expected[0] and re.fullmatch("[a-f0-9]{64}",h),"发布/渲染分段哈希不符")
            file=safe(cache,rel);require(file.is_file() and file.stat().st_size==expected[1],"缺图或字节数不符 "+rid)
            if byte_hash:require(digest(file)==h,"总览 JPEG 字节 SHA 不符 "+rid)
            with Image.open(file) as im:
                require(im.format=="JPEG" and list(im.size)==[s["width"],s["height"]],"JPEG格式或像素尺寸不符")
            require(type(s["first"])==int and s["first"]==nxt,"分段页码断裂或重复")
            boxes=s["boxes"];require(isinstance(boxes,list) and boxes,"分段没有有效页框")
            used=set(); prev_y=-1; prev_x=-1; right=0;row_bottom=0
            for b in boxes:
                require(type(b)==list and len(b)==4 and all(type(v) is int for v in b),"无效页框")
                x,y,w,hg=b;require(x>=0 and y>=0 and w>0 and hg>0 and x+w<=im.width and y+hg<=im.height,"页框越界")
                require(tuple(b) not in used,"重复页框");used.add(tuple(b))
                if y==prev_y:require(x>=right,"同排页框重叠／乱序");row_bottom=max(row_bottom,y+hg)
                else:require(y>=row_bottom,"纵向页框重叠／乱序");row_bottom=y+hg
                prev_y=y;right=x+w
            ss.append(dict(path=rel,hash=h,first=nxt,width=s["width"],height=s["height"],bytes=expected[1],boxes=boxes,grid3=grid_matches(s,pos)))
            nxt+=len(boxes)
        require(type(n)==int and nxt==n+1,"原件登记页数与段框数不一致")
        yield dict(source_sha256=src,resource_id=rid,filename=filename,page_count=n,profile_revision=profile,
            alias_resource_ids=sorted(a for a,_ in aliases[rid]),segments=ss)
    require(emitted==set(heads),"有正式预览但无渲染或原件登记")
def stratum(f):
    n=f["page_count"];return 0 if n<=10 else 1 if n<=30 else 2 if n<=60 else 3
def assign(rows):
    # Seed/order independent, strata + diversity in the calibration/holdout; tasks never split a deck.
    groups={};left={f["source_sha256"]:f for f in rows}
    def take(label,quotas):
        seen=set()
        for s,quota in enumerate(quotas):
            cand=[k for k,f in left.items() if stratum(f)==s]
            for _ in range(min(len(cand),quota)):
                def features(k):
                    f=left[k];g=f["segments"][0]["boxes"][0]; ratio=g[2]/g[3]
                    return {x for active,x in [(f["filename"].lower().endswith(".ppt"),"ppt"),(len(f["segments"])>1,"split"),(abs(ratio-16/9)>.08,"non169"),(bool(f["alias_resource_ids"]),"aliased")] if active}
                k=min(cand,key=lambda a:(-len(features(a)-seen),sha((label+a).encode())))
                seen|=features(k);groups[k]=label;cand.remove(k);del left[k]
    take("pilot6",[1,3,1,1]);take("blind18",[5,7,3,3]);take("canary100",[5,70,18,7])
    groups.update(dict.fromkeys(left,"remainder"))
    shards=[]
    for label in ("pilot6","blind18","canary100","remainder"):
        part=[];pages=0;idx=0
        def flush():
            nonlocal idx,part,pages
            if part:
                idx+=1;shards.append(dict(shard=f"{label}-{idx:04d}",cohort=label,sources=part,pages=pages))
            part=[];pages=0
        for f in rows:
            h=f["source_sha256"];n=f["page_count"]
            if groups[h]!=label:continue
            if part and (len(part)>=12 or pages+n>300):flush()
            part.append(h);pages+=n
        flush()
    return shards
SCHEMA="""
CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);
CREATE TABLE families(source TEXT PRIMARY KEY,resource_id TEXT UNIQUE NOT NULL,cohort TEXT NOT NULL,shard TEXT NOT NULL,n INTEGER NOT NULL,payload TEXT NOT NULL);
CREATE TABLE jobs(source TEXT PRIMARY KEY,worker TEXT NOT NULL,token TEXT UNIQUE NOT NULL,method TEXT NOT NULL,done INTEGER NOT NULL DEFAULT 0);
CREATE UNIQUE INDEX one_open ON jobs(worker) WHERE done=0;
CREATE TABLE staged(source TEXT NOT NULL,p INTEGER NOT NULL,row_hash TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(source,p));
CREATE TABLE history(seq INTEGER PRIMARY KEY,ts TEXT DEFAULT CURRENT_TIMESTAMP,source TEXT,action TEXT,worker TEXT,detail TEXT);
"""
def freeze(cat,cache,dest,snapshot=2,byte_hash=True):
    dest=Path(dest).resolve();cache=Path(cache).resolve();cat=Path(cat).resolve()
    c=dbopen(cat)
    try:
        snap=c.execute("select manifest_sha256 from snapshots where id=?",(snapshot,)).fetchone()
        require(snap is not None,"未知快照")
        rows=list(families(c,cache,snapshot,byte_hash))
    finally:c.close()
    shards=assign(rows)
    lookup={src:(sh["cohort"],sh["shard"]) for sh in shards for src in sh["sources"]}
    require(len(lookup)==len(rows) and sum(len(s["sources"]) for s in shards)==len(rows),"分片遗漏/重复")
    require(sum(sh["pages"] for sh in shards)==sum(r["page_count"] for r in rows),"分片页数不符")
    h=hashlib.sha256(js([snapshot,snap[0],VERSION,PROTOCOL,fingerprint(),shards]).encode())
    for f in rows:h.update(js(f).encode());h.update(b"\n")
    fid=h.hexdigest();segs=[s for f in rows for s in f["segments"]]
    summary=dict(manifest_id=fid,schema_hash=fingerprint(),schema_version=VERSION,protocol=PROTOCOL,
        snapshot=snapshot,snapshot_manifest_sha256=snap[0],families=len(rows),pages=sum(f["page_count"] for f in rows),
        segments=len(segs),shards=len(shards),byte_hash_verified=byte_hash,jpeg_bytes=sum(s["bytes"] for s in segs),
        standard_first_cover=sum(f["segments"][0]["grid3"] for f in rows),grid3_segments=sum(s["grid3"] for s in segs),
        continuation_segments=len(segs)-len(rows),cohorts=dict(Counter(lookup[f["source_sha256"]][0] for f in rows)),
        mixed_formats=dict(Counter(Path(f["filename"]).suffix.lower() for f in rows)),
        single_oversize_deck_shards=sum(s["pages"]>300 and len(s["sources"])==1 for s in shards))
    if dest.exists():
        prev=jload(dest/"summary.json")
        require(prev==summary,"运行目录已冻结为不同清单或校验级别；请另起 run，不能覆盖")
        return summary
    dest.parent.mkdir(parents=True,exist_ok=True)
    build=Path(tempfile.mkdtemp(prefix=dest.name+"-building-",dir=dest.parent))
    try:
        d=sqlite3.connect(build/"stage.sqlite3");d.executescript(SCHEMA)
        try:
            for k,v in dict(manifest_id=fid,snapshot=str(snapshot),cache=str(cache),schema_hash=fingerprint(),byte_hash="1" if byte_hash else "0").items():d.execute("insert into meta values(?,?)",(k,v))
            with (build/"manifest.jsonl").open("w",encoding="utf-8",newline="\n") as out:
                for f in rows:
                    src=f["source_sha256"];co,sh=lookup[src];payload=js(f)
                    d.execute("insert into families values(?,?,?,?,?,?)",(src,f["resource_id"],co,sh,f["page_count"],payload))
                    out.write(js(dict(**f,cohort=co,shard=sh))+"\n")
            d.commit()
        finally:d.close()
        (build/"shards.jsonl").write_text("".join(js(s)+"\n" for s in shards),encoding="utf-8")
        dump(build/"summary.json",summary)
        build.rename(dest)
    finally:
        if build.exists() and build.is_relative_to(dest.parent) and build.name.startswith(dest.name+"-building-"):shutil.rmtree(build)
    return summary
