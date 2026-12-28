"""Offline contract tests. Everything under a TemporaryDirectory; no project DB or original files."""
import hashlib, json, sqlite3, tempfile, unittest
from contextlib import closing
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        try:
            import annotate as api
        except ModuleNotFoundError as e:
            self.fail(f"annotation tool missing: {e}")
        self.a=api
        sandbox=Path(__file__).resolve().parent/"test-work";sandbox.mkdir(exist_ok=True)
        self.tmp=tempfile.TemporaryDirectory(dir=sandbox)
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name); self.cache=self.root/"cache"; self.cache.mkdir()
        self.cat=self.root/"catalog.db"; self.run=self.root/"run"
        c=sqlite3.connect(self.cat)
        c.executescript("""CREATE TABLE originals(snapshot,resource_id,filename);
        CREATE TABLE rendered_overviews(snapshot,resource_id,source_hash,page_count,profile_revision,sheets);
        CREATE TABLE published_overviews(snapshot,resource_id,sheet_hash);
        CREATE TABLE published_sheets(snapshot,resource_id,position,sheet_hash,bytes);
        CREATE TABLE dedup_exclusions(snapshot,resource_id,canonical_resource_id,source_hash);
        CREATE TABLE snapshots(id,manifest_sha256);""")
        c.execute("insert into snapshots values(2,?)",("a"*64,))
        self.keys=[]; self.ids=[]
        for k in range(2):
            rid=f"{k+1:032x}"; source=hashlib.sha256(f"source{k}".encode()).hexdigest()
            self.keys.append(source);self.ids.append(rid); parts=[]
            for pos,first,bxs in [(1,1,[[0,0,18,9],[0,10,6,3],[6,10,6,3],[12,10,6,3]]),(2,5,[[0,0,6,3],[6,0,6,3]])]:
                fn=f"{rid}-{pos}.jpg"; path=self.cache/fn
                im=Image.new("RGB",(18,13),(20,30,45)); im.paste((220,40+20*k,65),(0,0,6,3)); im.save(path,quality=98)
                h=hashlib.sha256(path.read_bytes()).hexdigest()
                parts.append(dict(path=fn,hash=h,first=first,width=18,height=13,boxes=bxs))
                c.execute("insert into published_sheets values(?,?,?,?,?)",(2,rid,pos,h,path.stat().st_size))
            c.execute("insert into originals values(2,?,?)",(rid,f"d{k}.pptx"))
            c.execute("insert into rendered_overviews values(2,?,?,?,?,?)",(rid,source,6,7,json.dumps(parts)))
            c.execute("insert into published_overviews values(2,?,?)",(rid,parts[0]["hash"]))
        c.commit();c.close()
        self.a.freeze(self.cat,self.cache,self.run,2,True)
    def claim(self):
        return self.a.claim(self.run,"worker-a",source=self.keys[0])
    def row(self,page=1):
        from models import FD,PD,V
        r=self.a.template(self.run,self.keys[0],page)
        for k in (PD if page else FD):
            r["labels"][k].update(status="inferred" if k in ("audience","scene") else "observed",values=[V[k][0]],pages=[e["source_page"] for e in r["evidence"]],reason="synthetic fixture only")
        return r
    def test_complete_ranges_and_second_segment_not_cover(self):
        f=self.a.get_family(self.run,self.keys[0]); self.assertEqual(6,f["page_count"])
        b=self.a.evidence(f,5)
        self.assertEqual((5,2,[0,0,6,3]),(b["source_page"],b["sheet_position"],b["bbox_xywh_px"]))
        self.assertEqual((2,12,4),tuple(self.a.status(self.run)[k] for k in ("families","pages","segments")))
    def test_resume_and_concurrent_exclusivity(self):
        with ThreadPoolExecutor(2) as ex:
            results=list(ex.map(lambda w:self.a.claim(self.run,w,source=self.keys[0]),["alice","bob"]))
        got=[x for x in results if x];self.assertEqual(1,len(got))
        self.assertEqual(got[0]["token"],self.a.claim(self.run,got[0]["worker"],source=self.keys[0])["token"])
    def test_duplicate_conflict_and_checkpoint(self):
        tok=self.claim()["token"]; row=self.row()
        v=self.a.submit(self.run,"worker-a",tok,[row]); self.assertEqual(1,v["new"])
        self.assertEqual(1,self.a.submit(self.run,"worker-a",tok,[row])["identical"])
        changed=json.loads(json.dumps(row));changed["labels"]["role"]["values"]=["content"]
        with self.assertRaises(ValueError):self.a.submit(self.run,"worker-a",tok,[changed])
        self.assertEqual([2,3,4,5,6],self.a.progress(self.run,self.keys[0])["missing_pages"])
        with self.assertRaises(ValueError): self.a.finish(self.run,"worker-a",tok)
    def test_cross_source_and_cross_page_and_wrong_bbox(self):
        tok=self.claim()["token"]
        for edit in (lambda r:r.update(source_sha256=self.keys[1]),lambda r:r.update(source_page=2),
                     lambda r:r["evidence"][0].update(bbox_xywh_px=[0,1,6,3]),
                     lambda r:r["evidence"][0].update(sheet_sha256="0"*64)):
            r=self.row();edit(r)
            with self.assertRaises(ValueError):self.a.submit(self.run,"worker-a",tok,[r])
    def test_native_rights_empty_evidence_and_bad_schema_rejected(self):
        tok=self.claim()["token"]
        for edit in (lambda r:r.update(editable=True),lambda r:r["native"].update(status="verified"),
                     lambda r:r.update(rights="commercial"),lambda r:r.update(evidence=[]),
                     lambda r:r["labels"]["role"].update(values=["???"]),lambda r:r["labels"].pop("relation"),
                     lambda r:r["labels"]["role"].update(status="unobservable"),lambda r:r.update(schema_version="old"),
                     lambda r:r["labels"]["objects"].update(reason="确认为可编辑原生图表")):
            r=self.row();edit(r)
            with self.assertRaises(ValueError):self.a.submit(self.run,"worker-a",tok,[r])
    def test_transaction_and_wrong_owner(self):
        tok=self.claim()["token"];r=self.row();bad=self.row(2);bad["source_page"]=1
        with self.assertRaises(ValueError):self.a.submit(self.run,"other",tok,[r])
        with self.assertRaises(ValueError):self.a.submit(self.run,"worker-a",tok,[r,bad])
        self.assertEqual(list(range(1,7)),self.a.progress(self.run,self.keys[0])["missing_pages"])
    def test_complete_family_export_is_idempotent_and_aggregates_pages(self):
        tok=self.claim()["token"]; self.a.submit(self.run,"worker-a",tok,[self.row(p) for p in range(1,7)])
        self.a.submit(self.run,"worker-a",tok,[self.row(0)])
        self.a.finish(self.run,"worker-a",tok)
        a=self.a.export_rows(self.run);b=self.a.export_rows(self.run)
        self.assertEqual(a["digest"],b["digest"])
        fam=json.loads((Path(a["directory"])/"families.jsonl").read_text(encoding="utf-8"))
        self.assertEqual(list(range(1,7)),fam["pageRoleCoverage"]["cover"])
        self.assertEqual([1,2,3,4,5,6],[r["source_page"] for r in map(json.loads,(Path(a["directory"])/"pages.jsonl").read_text(encoding="utf-8").splitlines())])
        self.assertFalse(fam["production_approved"])
    def test_hash_corruption_and_overlapping_intervals_rejected(self):
        path=next(self.cache.glob("*.jpg")); old=path.read_bytes();path.write_bytes(old[:-1]+bytes([old[-1]^1]))
        with self.assertRaises(ValueError):self.a.freeze(self.cat,self.cache,self.root/"bad",2,True)
        path.write_bytes(old)
        with closing(sqlite3.connect(self.cat)) as c,c:
            rid=self.ids[0];s=json.loads(c.execute("select sheets from rendered_overviews where resource_id=?",(rid,)).fetchone()[0]);s[1]["first"]=4
            c.execute("update rendered_overviews set sheets=? where resource_id=?",(json.dumps(s),rid))
        with self.assertRaises(ValueError):self.a.freeze(self.cat,self.cache,self.root/"bad2",2,True)
    def test_alias_head_without_own_segment_is_not_a_second_task(self):
        with closing(sqlite3.connect(self.cat)) as c,c:
            alias="f"*32;c.execute("insert into dedup_exclusions values(2,?,?,?)",(alias,self.ids[0],self.keys[0]))
            c.execute("insert into published_overviews values(2,?,?)",(alias,"2"*64))
        out=self.a.freeze(self.cat,self.cache,self.root/"alias-run",2,True)
        self.assertEqual(2,out["families"]);self.assertEqual([alias],self.a.get_family(self.root/"alias-run",self.keys[0])["alias_resource_ids"])
    def test_handoff_invalidates_previous_worker_and_preserves_revision_history(self):
        cli=self.claim();t=cli["token"];r=self.row();self.a.submit(self.run,"worker-a",t,[r]);old=self.a.progress(self.run,self.keys[0])["row_hashes"][1]
        new=self.a.handoff(self.run,"worker-a",t,"worker-b","manual-review-2")["token"]
        with self.assertRaises(ValueError):self.a.submit(self.run,"worker-a",t,[self.row(2)])
        r["labels"]["role"]["values"]=["content"]
        self.assertEqual(1,self.a.submit(self.run,"worker-b",new,[r],replace=old,reason="synthetic correction")["revised"])
        with closing(sqlite3.connect(self.run/"stage.sqlite3")) as c:
            d=json.loads(c.execute("select detail from history where action='revise'").fetchone()[0]);self.assertEqual("cover",d["prior_record"]["labels"]["role"]["values"][0])
    def test_blank_template_and_missing_role_evidence_and_source_version_fail(self):
        t=self.claim()["token"]
        bad=self.a.template(self.run,self.keys[0],1)
        with self.assertRaises(ValueError):self.a.submit(self.run,"worker-a",t,[bad])
        r=self.row();r["manifest_id"]="f"*64
        with self.assertRaises(ValueError):self.a.submit(self.run,"worker-a",t,[r])
        r=self.row(0);r["labels"]["style"]["pages"]=[1]
        with self.assertRaises(ValueError):self.a.submit(self.run,"worker-a",t,[r])
    def test_worker_cli_full_cycle_on_isolated_synthetic_catalog(self):
        import io
        from contextlib import redirect_stdout
        from unittest.mock import patch
        def call(*v):
            out=io.StringIO()
            with redirect_stdout(out),patch.object(self.a,"run_dir",return_value=self.run):self.assertEqual(0,self.a.cli(list(v)))
            return json.loads(out.getvalue())
        j=call("claim","--worker","cli-a","--source",self.keys[0],"--method","synthetic-cli");t=j["token"]
        self.assertEqual(6,call("packet","--worker","cli-a","--source",self.keys[0])["page_count"])
        draft=call("draft","--worker","cli-a","--source",self.keys[0],"--pages","1-2");self.assertTrue(Path(draft["template"]).is_file())
        path=Path(j["drafts_directory"])/"test.jsonl";path.write_text("".join(json.dumps(self.row(i))+"\n" for i in [1,2,3,4,5,6,0]),encoding="utf-8")
        opts=("--worker","cli-a","--token",t,"--file",str(path))
        self.assertTrue(call("validate",*opts)["dry_run"]);self.assertEqual(7,call("submit",*opts)["new"]);self.assertEqual(7,call("submit",*opts)["identical"])
        call("finish","--worker","cli-a","--token",t);result=call("export");self.assertTrue(result["partial"]);self.assertEqual(1,result["rows"]["families"])
    def test_real_crop_and_proof(self):
        got=self.a.crop(self.run,self.keys[0],5,self.root/"crop")
        im=Image.open(got["file"]);self.assertEqual((6,3),im.size)
        with Image.open(self.cache/(self.ids[0]+"-2.jpg")) as src:self.assertEqual(src.crop((0,0,6,3)).tobytes(),im.tobytes())
        self.assertEqual(hashlib.sha256(Path(got["file"]).read_bytes()).hexdigest(),got["crop_sha256"])

if __name__=="__main__":unittest.main(verbosity=2)
