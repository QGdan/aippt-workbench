"""Local staging API: only callers with a task's current token may commit; no production paths."""
import io, sqlite3, tempfile, uuid, re, json
from pathlib import Path
from contextlib import contextmanager
from collections import defaultdict
from PIL import Image
import models
from catalog import HOME,js,sha,digest,require,jload,dump,safe,canonical_ref,freeze,fingerprint
def valid_name(x):
    require(isinstance(x,str) and bool(re.fullmatch("[A-Za-z0-9][A-Za-z0-9_-]{0,60}",x)),"只允许 1–61 位英数、下划线、连字符名称");return x
def run_dir(name):return HOME/"runs"/valid_name(name)
@contextmanager
def conn(run,write=False):
    path=Path(run)/"stage.sqlite3";require(path.is_file(),"未冻结运行目录")
    c=sqlite3.connect(path.resolve().as_uri()+("?mode=rw" if write else "?mode=ro"),uri=True,timeout=25)
    c.row_factory=sqlite3.Row
    try:
        if not write:c.execute("pragma query_only=on")
        c.execute("begin immediate" if write else "begin")
        require(meta(c,"schema_hash")==fingerprint(),"schema 版本与冻结运行不符；请另起运行")
        if write:require(meta(c,"byte_hash")=="1","仅元数据 dry-run 禁止领取或暂存")
        yield c
        if write:c.commit()
    except Exception:
        c.rollback();raise
    finally:c.close()
def meta(c,key):return c.execute("select v from meta where k=?",(key,)).fetchone()[0]
def find(c,key):
    if isinstance(key,str) and re.fullmatch(r"Q[0-9a-fA-F]{10}",key):rows=c.execute("select * from families where resource_id like ?",(key[1:].lower()+"%",)).fetchall()
    else:rows=c.execute("select * from families where source=? or resource_id=?",(key,key)).fetchall()
    require(len(rows)==1,"非本冻结清单或显示编号有歧义；使用完整源 SHA")
    return rows[0]
def family_row(c,key):
    r=find(c,key);return json.loads(r["payload"])
def get_family(run,key):
    with conn(run) as c:return family_row(c,key)
def evidence(f,p):
    require(type(p)==int and 1<=p<=f["page_count"],"原页不在本套范围")
    for i,s in enumerate(f["segments"],1):
        j=p-s["first"]
        if 0<=j<len(s["boxes"]):
            return dict(source_page=p,sheet_position=i,sheet_sha256=s["hash"],bbox_xywh_px=s["boxes"][j])
    raise ValueError("原页没有总览位置")
def claim(run,worker,source=None,cohort="pilot6",shard=None,method="manual/unspecified"):
    valid_name(worker);require(1<=len(method.strip())<=100,"method 长度非法")
    with conn(run,True) as c:
        key=find(c,source)["source"] if source else None
        prior=c.execute("select * from jobs where worker=? and done=0",(worker,)).fetchone()
        if prior:
            require(not key or prior["source"]==key,"该 worker 已有另一未完成任务")
            if shard: require(find(c,prior["source"])["shard"]==shard,"worker 已有其他分片任务")
            return dict(prior)
        cond=["j.source is null"];v=[]
        if key:cond.append("f.source=?");v.append(key)
        else:
            if cohort:cond.append("f.cohort=?");v.append(cohort)
            if shard:cond.append("f.shard=?");v.append(shard)
        row=c.execute("select f.source from families f left join jobs j on f.source=j.source where "+" and ".join(cond)+" order by f.shard,f.source limit 1",v).fetchone()
        if not row:return None
        tok=uuid.uuid4().hex;c.execute("insert into jobs(source,worker,token,method) values(?,?,?,?)",(row[0],worker,tok,method))
        c.execute("insert into history(source,action,worker,detail) values(?,?,?,?)",(row[0],"claim",worker,js({"method":method})))
        return dict(source=row[0],worker=worker,token=tok,method=method,done=0)
def owned(c,worker,tok):
    valid_name(worker); j=c.execute("select * from jobs where worker=? and token=?",(worker,tok)).fetchone();require(j is not None,"任务 token 或 worker 不符");return j
def handoff(run,worker,tok,new_worker,method):
    valid_name(new_worker);require(new_worker!=worker and 1<=len(method.strip())<=100,"交接信息不合法")
    with conn(run,True) as c:
        j=owned(c,worker,tok);require(not j["done"],"已完成任务不能交接")
        require(not c.execute("select 1 from jobs where worker=? and done=0",(new_worker,)).fetchone(),"接收方已有任务")
        nt=uuid.uuid4().hex
        c.execute("update jobs set worker=?,token=?,method=? where source=?",(new_worker,nt,method,j["source"]))
        c.execute("insert into history(source,action,worker,detail) values(?,?,?,?)",(j["source"],"handoff",worker,js({"to":new_worker,"method":method})))
        return dict(source=j["source"],worker=new_worker,token=nt,method=method,done=0)
def uses(f,cache,positions):
    paths=[]
    for i in sorted(set(positions)):
        require(1<=i<=len(f["segments"]),"总览段越界")
        s=f["segments"][i-1];p=safe(cache,s["path"]);require(p.is_file() and digest(p)==s["hash"],"总览文件变更／丢失，不能继续")
        paths.append(dict(sheet_position=i,first=s["first"],last=s["first"]+len(s["boxes"])-1,file=str(p),sheet_sha256=s["hash"],width=s["width"],height=s["height"]))
    return paths
def packet(run,key):
    with conn(run) as c:
        f=family_row(c,key); paths=uses(f,meta(c,"cache"),range(1,len(f["segments"])+1))
        for p,s in zip(paths,f["segments"]):p["boxes_xywh_px"]=s["boxes"]
        return dict(manifest_id=meta(c,"manifest_id"),snapshot=int(meta(c,"snapshot")),schema_version=models.VERSION,display_id=canonical_ref(f),
            source_sha256=f["source_sha256"],resource_id=f["resource_id"],filename=f["filename"],page_count=f["page_count"],segments=paths)
def exclusive(p,data):
    # Write-once file via completed sibling then atomic hard link (same filesystem NTFS).
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():
        require(p.read_bytes()==data,"目标已存在且内容不同，不覆盖 "+str(p));return
    with tempfile.NamedTemporaryFile(dir=p.parent,prefix=".pending-",delete=False) as h:
        h.write(data);tmp=Path(h.name)
    try:
        try:__import__("os").link(tmp,p)
        except FileExistsError:require(p.read_bytes()==data,"同名不同内容，拒绝覆盖")
    finally:tmp.unlink(missing_ok=True)
def crop(run,key,p,out):
    with conn(run) as c:
        f=family_row(c,key);ev=evidence(f,p);s=f["segments"][ev["sheet_position"]-1]
        fbytes=safe(meta(c,"cache"),s["path"]).read_bytes()
        require(sha(fbytes)==ev["sheet_sha256"],"JPEG SHA 不匹配，请隔离")
        with Image.open(io.BytesIO(fbytes)) as im:
            require([im.width,im.height]==[s["width"],s["height"]],"图片尺寸不符")
            x,y,w,h=ev["bbox_xywh_px"];buf=io.BytesIO()
            im.crop((x,y,x+w,y+h)).save(buf,format="PNG")
        path=Path(out)/f["source_sha256"]/f"p{p:04d}.png";data=buf.getvalue();exclusive(path,data)
        receipt=dict(manifest_id=meta(c,"manifest_id"),snapshot=int(meta(c,"snapshot")),source_sha256=f["source_sha256"],resource_id=f["resource_id"],**ev,crop_sha256=sha(data),file=str(path.resolve()))
        exclusive(path.with_suffix(".json"),(js(receipt)+"\n").encode());return receipt
def ranges(x):
    out=[]
    for t in x.split(","):
        m=re.fullmatch(r"([1-9]\d*)(?:-([1-9]\d*))?",t.strip())
        require(m,"页表达式形如 1,3-6");first=int(m[1]);last=int(m[2] or m[1])
        require(first<=last and last-first<50 and len(out)+last-first+1<=50,"每个工作块至多50页；不能反向")
        out.extend(range(first,last+1))
    require(len(set(out))==len(out),"页码重复");return out
def template(run,key,p=0,pages=None):
    with conn(run) as c:
        f=family_row(c,key);n=f["page_count"];ispage=p!=0
        basis=[p] if ispage else (pages or sorted({1,max(1,(n+1)//2),n}))
        require(len(set(basis))==len(basis) and 1<=len(basis)<=40,"套级证据页数 1–40")
        ev=[evidence(f,i) for i in basis]
        fields=models.PD if ispage else models.FD
        # Deliberately invalid until each field was inspected: cannot stage a blank template.
        return dict(schema_version=models.VERSION,protocol=models.PROTOCOL,manifest_id=meta(c,"manifest_id"),
            snapshot=int(meta(c,"snapshot")),resource_id=f["resource_id"],source_sha256=f["source_sha256"],kind="page" if ispage else "family",
            source_page=p if ispage else None,reading="crop" if ispage else "sheet",evidence=ev,
            native=dict(status="not-checked",requested_fields=[],reason=""),
            labels={k:dict(status="UNREVIEWED",values=[],pages=[basis[0]],reason="") for k in fields})
def _check(c,f,row):
    r=models.check(row)
    require(r["source_sha256"]==f["source_sha256"] and r["resource_id"]==f["resource_id"] and r["manifest_id"]==meta(c,"manifest_id") and r["snapshot"]==int(meta(c,"snapshot")),"错套、错误来源版本或运行")
    for e in r["evidence"]:require(e==evidence(f,e["source_page"]),"错页：证据段、哈希或像素框不符")
    if r["kind"]=="family":
        ids={e["source_page"] for e in r["evidence"]};n=f["page_count"]
        require({1,n}<=ids and (n<3 or any(1<i<n for i in ids)),"套级最少须见首、尾及真实内页")
        for k in ("style","palette","visualGrammar","typography","quality"):
            q=r["labels"][k]
            if q["values"] and n>1:require(len(set(q["pages"]))>=2,k+" 不能只据封面推到整套")
    return r
def submit(run,worker,tok,rows,replace=None,reason=None,dry=False):
    require(isinstance(rows,list) and 1<=len(rows)<=500,"每包应有1–500条")
    require(not replace or (len(rows)==1 and bool(re.fullmatch("[a-f0-9]{64}",replace)) and isinstance(reason,str) and 2<=len(reason.strip())<=300),"更正须单行、旧行SHA和原因")
    with conn(run,not dry) as c:
        j=owned(c,worker,tok);f=family_row(c,j["source"]);new=identical=revised=0;seen={}
        for row in rows:
            r=_check(c,f,row);p=r["source_page"] or 0;payload=js(r);rh=sha(payload.encode())
            if p in seen:
                require(seen[p]==rh,"同包同页冲突");identical+=1;continue
            seen[p]=rh;old=c.execute("select row_hash,payload from staged where source=? and p=?",(j["source"],p)).fetchone()
            if old and rh==old[0]:identical+=1;continue
            require(not j["done"],"已封存，不能新增／更改")
            if old:
                require(replace==old[0],"同页异文冲突：拒绝覆盖；更正需显式引用旧行 SHA");revised+=1
            else:require(not replace,"指定更正的旧记录不存在");new+=1
            if dry:continue
            c.execute("insert into staged values(?,?,?,?) on conflict(source,p) do update set row_hash=excluded.row_hash,payload=excluded.payload",(j["source"],p,rh,payload))
            detail={"page":p or None,"new":rh,"method":j["method"]}
            if old:detail.update(old=old[0],prior_record=json.loads(old[1]),reason=reason)
            c.execute("insert into history(source,action,worker,detail) values(?,?,?,?)",(j["source"],"revise" if old else "stage",worker,js(detail)))
        return dict(new=new,identical=identical,revised=revised,dry_run=dry,production_approved=False)
def _progress(c,source):
    f=find(c,source);n=f["n"]
    keys=dict(c.execute("select p,row_hash from staged where source=? order by p",(f["source"],)))
    job=c.execute("select worker,method,done from jobs where source=?",(f["source"],)).fetchone()
    return dict(source_sha256=f["source"],cohort=f["cohort"],shard=f["shard"],page_count=n,job=dict(job) if job else None,
        family_staged=0 in keys,missing_pages=[p for p in range(1,n+1) if p not in keys],row_hashes=keys)
def progress(run,source):
    with conn(run) as c:return _progress(c,source)
def finish(run,worker,tok):
    with conn(run,True) as c:
        j=owned(c,worker,tok);p=_progress(c,j["source"])
        require(p["family_staged"] and not p["missing_pages"],"缺页或缺套级记录，禁止封存")
        if not j["done"]:
            c.execute("update jobs set done=1 where source=?",(j["source"],))
            c.execute("insert into history(source,action,worker,detail) values(?,?,?,?)",(j["source"],"seal",worker,"{}"))
        return dict(sealed=j["source"],production_approved=False)
def status(run):
    result=dict(jload(Path(run)/"summary.json"))
    with conn(run) as c:
        result.update(jobs_claimed=c.execute("select count(*) from jobs").fetchone()[0],families_sealed=c.execute("select count(*) from jobs where done=1").fetchone()[0],
            family_labels_staged=c.execute("select count(*) from staged where p=0").fetchone()[0],page_labels_staged=c.execute("select count(*) from staged where p>0").fetchone()[0],production_approved=False)
    return result
