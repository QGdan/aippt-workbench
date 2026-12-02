"""Versioned, traceable SVG conversion; conversion alone is not visual approval."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import subprocess
import uuid
from ...runtime import APP, read_json, write_json, sha256, run
from ...contracts import load_project, contained
from ...agent.mutation import project_write, office_write

ADAPTER_VERSION = "0.1.0"
HERE = Path(__file__).resolve().parent

def verify_vendor(vendor):
    lock = read_json(APP / "config/svg-vendor.lock.json")
    actual = {p.relative_to(vendor).as_posix(): sha256(p) for p in vendor.rglob("*")
              if p.is_file() and (p.suffix == ".py" or p.name in ("LICENSE", "requirements.txt"))}
    if actual != lock["files"]:
        raise ValueError("SVG vendor differs from pinned snapshot; restore it before conversion")
    return {"repository": lock["repository"], "commit": lock["commit"],
            "lockSha256": sha256(APP / "config/svg-vendor.lock.json")}

@project_write
def convert_svg(project, asset_id, config):
    project = Path(project).resolve()
    spec = load_project(project)
    asset = next((a for a in spec.assetManifest.assets if a.assetId == asset_id), None)
    if not asset or asset.kind != "svg":
        raise ValueError("convert-svg requires a registered SVG asset: " + asset_id)
    source = contained(project, asset.path)
    vendor = Path(config["svgVendor"])
    upstream = verify_vendor(vendor)
    asset_root = project / "assets" / asset_id
    if not asset_root.resolve().is_relative_to(project):
        raise ValueError("Asset output must stay inside project")
    conversion_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:8]
    dest = asset_root / "conversions" / conversion_id
    dest.mkdir(parents=True, exist_ok=False)
    record = {"schemaVersion": 1, "conversionId": conversion_id, "assetId": asset_id,
              "adapterVersion": ADAPTER_VERSION, "upstream": upstream, "status": "running",
              "adapterFiles": {p.relative_to(APP).as_posix():sha256(p) for p in
                               (HERE/"__init__.py",HERE/"vendor_worker.py",APP/"node/svg/normalize.cjs",APP/"node/svg/capture.cjs")},
              "source": {"path": asset.path, "sha256": sha256(source), "provenance": asset.provenance},
              "visualReview": "pending", "files": {}, "limitations": []}
    try:
        shutil.copy2(source, dest / "source.svg")
        node_config = {"source": str(dest / "source.svg"), "destination": str(dest),
                       "edge": config["edge"], "fontFamily": config["fontFamily"],
                       "nodeModules": config.get("nodeModules")}
        write_json(dest / "browser-input.json", node_config)
        result = run([config["node"], APP / "node/svg/normalize.cjs", dest / "browser-input.json"],
                     cwd=APP, timeout=120)
        (dest / "browser.log").write_text(result.stdout + result.stderr, encoding="utf-8")
        measured = read_json(dest / "measured.json")
        record["limitations"] = measured["issues"]
        # Geometry normalization and the vendor live in a fresh process to avoid import cache leakage.
        result = run([config["python"], HERE / "vendor_worker.py", dest, vendor], timeout=180)
        (dest / "converter.log").write_text(result.stdout + result.stderr, encoding="utf-8")
        worker = read_json(dest / "worker-result.json")
        record.update(worker)
        node_config.update(source=str(dest / "normalized.svg"), destination=str(dest / "normalized-browser.png"))
        write_json(dest / "capture-input.json", node_config)
        run([config["node"], APP / "node/svg/capture.cjs", dest / "capture-input.json"], cwd=APP, timeout=60)
        record["environment"] = measured["environment"]
        if sha256(source) != record["source"]["sha256"]:
            raise ValueError("SVG source changed during conversion")
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        record.update(status="failed", error=str(exc))
        if isinstance(exc, subprocess.CalledProcessError):
            (dest / "failure.log").write_text((exc.stdout or "") + (exc.stderr or ""), encoding="utf-8")
    record["files"] = {p.relative_to(dest).as_posix(): sha256(p) for p in dest.rglob("*")
                       if p.is_file() and p.name != "conversion.json"}
    write_json(dest / "conversion.json", record)
    if record["status"] == "converted":
        # A failed attempt never replaces the latest usable conversion pointer.
        write_json(asset_root / "conversion.json", {"conversionId": conversion_id,
                   "path": str((dest / "conversion.json").relative_to(project).as_posix()),
                   "sha256": sha256(dest / "conversion.json"), "status": "converted",
                   "visualReview": "pending"})
    return {"status": record["status"], "conversionId": conversion_id,
            "directory": str(dest), "report": str(dest / "conversion.json"),
            "error": record.get("error"), "limitations": record["limitations"]}

@project_write
@office_write
def render_svg(project, asset_id, config, edit_probe=False):
    project=Path(project).resolve()
    spec=load_project(project)
    if not any(a.assetId==asset_id and a.kind=="svg" for a in spec.assetManifest.assets):
        raise ValueError("Unknown SVG asset: " + asset_id)
    pointer=read_json(project/"assets"/asset_id/"conversion.json")
    report_path=contained(project,pointer["path"])
    if sha256(report_path)!=pointer["sha256"]:
        raise ValueError("SVG conversion report hash mismatch")
    record=read_json(report_path);dest=report_path.parent
    for name,expected in record["files"].items():
        if sha256(contained(dest,name))!=expected:
            raise ValueError("SVG conversion file hash mismatch: " + name)
    render_id=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")+"-"+uuid.uuid4().hex[:6]
    output=dest/"render"/render_id;output.mkdir(parents=True,exist_ok=False)
    objects=read_json(dest/"object-map.json")["objects"]
    text=next((r for r in reversed(objects) if r.get("sourceId")=="mixed" and r["kind"]=="text"),None)
    text=text or next((r for r in objects if r["kind"]=="text"),None)
    shape=next((r for r in objects if r.get("sourceId")=="rotated-stage"),None)
    measured={i["normalizedId"]:i for i in read_json(dest/"measured.json")["items"]}
    shape=shape or next((r for r in objects if r["kind"]=="path" and r.get("sourceId")!="paper"
                        and measured[r["normalizedId"]].get("style",{}).get("fill") not in (None,"none")),None)
    image=next((r for r in objects if r["kind"]=="image"),None)
    plan={"pptx":str(dest/"module.pptx"),"output":str(output),"editProbe":edit_probe,
          "conversionReportSha256":sha256(report_path),
          "rendererScriptSha256":sha256(APP/"scripts/render-svg-office.ps1"),
          "expected":objects,"targets":{kind:row["name"] for kind,row in (("text",text),("path",shape),("image",image)) if row}}
    write_json(output/"office-input.json",plan)
    try:
        result=run([config["powershell"],"-NoProfile","-File",APP/"scripts/render-svg-office.ps1",
                    "-Plan",output/"office-input.json"],timeout=180)
        (output/"office.log").write_text(result.stdout+result.stderr,encoding="utf-8")
    except subprocess.SubprocessError as exc:
        if isinstance(exc,subprocess.CalledProcessError):
            (output/"office.log").write_text((exc.stdout or "")+(exc.stderr or ""),encoding="utf-8")
        if isinstance(exc,subprocess.CalledProcessError) and (output/"office-result.json").is_file():
            error=read_json(output/"office-result.json").get("error",str(exc))
        else: error=str(exc)
        return {"status":"failed","directory":str(output),"error":error}
    report=read_json(output/"office-result.json")
    if report.get("officeProcessId"):
        # Wait only for this renderer's process; never terminate a user's Office session.
        try:
            run([config["powershell"],"-NoProfile","-Command",
                 f"Get-Process -Id {int(report['officeProcessId'])} -ErrorAction SilentlyContinue | Wait-Process -Timeout 10"],timeout=15)
        except subprocess.SubprocessError:
            report["cleanupNote"]="Office process still exiting; retry after it exits"
    return {"status":report["status"],"directory":str(output),"report":str(output/"office-result.json")}
