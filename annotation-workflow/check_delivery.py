"""Recheck nine *unlabelled* geometry receipts independently against source catalog rows and JPEG pixels."""
import hashlib,json,sqlite3,sys
from pathlib import Path
from PIL import Image,ImageChops
import annotate,catalog
from staging import run_dir,exclusive
def main():
    run=run_dir("snapshot2-v1");v=annotate.verify_map(run);st=annotate.status(run)
    cat=catalog.dbopen(catalog.CAT)
    tests=[];wanted={"6c613ed82550409f7a13b6b49e7727df":[1,2,3,4,9],"3187ae20e5529af65aca9d8c9731bb3b":[208,209,210,288]}
    try:
        for rid,pages in wanted.items():
            src,ss=cat.execute("select source_hash,sheets from rendered_overviews where snapshot=2 and resource_id=?",(rid,)).fetchone()
            for page in pages:
                pos,s=next((i,s) for i,s in enumerate(json.loads(ss),1) if s["first"]<=page<s["first"]+len(s["boxes"]))
                xywh=s["boxes"][page-s["first"]];x,y,w,h=xywh
                path=run/"work"/"geometry-check"/"crops"/src/f"p{page:04d}.png";r=catalog.jload(path.with_suffix(".json"))
                assert (r["resource_id"],r["source_sha256"],r["source_page"],r["sheet_position"],r["sheet_sha256"],r["bbox_xywh_px"])==(rid,src,page,pos,s["hash"],xywh)
                original=catalog.safe(catalog.CACHE,s["path"])
                assert catalog.digest(original)==s["hash"]
                with Image.open(original) as jpg,Image.open(path) as crop:
                    want=jpg.crop((x,y,x+w,y+h)).convert("RGB")
                    assert crop.size==want.size and ImageChops.difference(want,crop.convert("RGB")).getbbox() is None
                assert catalog.digest(path)==r["crop_sha256"]
                tests.append(dict(resource_id=rid,source_sha256=src,page=page,position=pos,bbox=xywh,sheet_sha256=s["hash"],crop_sha256=r["crop_sha256"],pixels_identical=True))
    finally:cat.close()
    report=dict(coverage=v,grid_all_first_cover=st["standard_first_cover"],all_grid3_segments=st["grid3_segments"],total_jpeg_bytes_hashed=st["jpeg_bytes"],samples=tests,
        staged_counts={k:st[k] for k in ("jobs_claimed","families_sealed","family_labels_staged","page_labels_staged")},production_approved=False)
    print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
