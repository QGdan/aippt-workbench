"""Compile native objects, bind connectors, and commit isolated build records."""
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from hashlib import sha256 as hash_bytes
import posixpath
import shutil
import subprocess
import uuid
import zipfile
from lxml import etree as E
from PIL import Image
from .contracts import load_project, BuildManifest, contained
from .runtime import APP, read_json, write_json, sha256, run
from .adapters.pptx_import import freeze_modules, import_modules
from .agent.mutation import project_write, operation, office_write, EnvironmentBusy

NS = {"p":"http://schemas.openxmlformats.org/presentationml/2006/main",
      "a":"http://schemas.openxmlformats.org/drawingml/2006/main",
      "r":"http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
def tag(prefix, name):
    return "{"+NS[prefix]+"}"+name
def now():
    return datetime.now(timezone.utc).isoformat()

def relationships(archive, part):
    path=PurePosixPath(part)
    relpart=str(path.parent/"_rels"/(path.name+".rels"))
    if relpart not in archive.namelist(): return {}
    root=E.fromstring(archive.read(relpart))
    return {r.get("Id"):posixpath.normpath(posixpath.join(str(path.parent),r.get("Target"))).lstrip("/")
            for r in root if r.get("TargetMode")!="External"}

def related_part(archive,part,kind):
    """Resolve a typed relationship; imported part numbers need not match slides."""
    path=PurePosixPath(part);relpart=str(path.parent/'_rels'/(path.name+'.rels'))
    if relpart not in archive.namelist():return ''
    targets=relationships(archive,part)
    return next((targets[r.get('Id')] for r in E.fromstring(archive.read(relpart))
        if r.get('Type','').endswith('/'+kind) and r.get('Id') in targets),'')

def connector_geometry(slide, item):
    elements={e.id:e for e in slide.elements}
    a=elements[item.sourceElementId].boxPt;b=elements[item.targetElementId].boxPt
    dx=b.x+b.w/2-a.x-a.w/2;dy=b.y+b.h/2-a.y-a.h/2
    if abs(dx)>=abs(dy):
        return {"x1":a.x+(a.w if dx>=0 else 0),"y1":a.y+a.h/2,
                "x2":b.x+(0 if dx>=0 else b.w),"y2":b.y+b.h/2,
                "startSite":3 if dx>=0 else 1,"endSite":1 if dx>=0 else 3}
    return {"x1":a.x+a.w/2,"y1":a.y+(a.h if dy>=0 else 0),
            "x2":b.x+b.w/2,"y2":b.y+(0 if dy>=0 else b.h),
            "startSite":2 if dy>=0 else 0,"endSite":0 if dy>=0 else 2}

def bind_and_map(file, spec):
    mapped = {"schemaVersion":1, "deckId":spec.deck.deckId, "revision":spec.deck.revision,"slides":[]}
    temporary = file.with_suffix(".binding.pptx")
    with zipfile.ZipFile(file) as zin, zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as zout:
        replacements = {}
        for index, page in enumerate(spec.deck.slides, 1):
            part = f"ppt/slides/slide{index}.xml"
            root = E.fromstring(zin.read(part))
            tree = root.find("p:cSld/p:spTree", NS)
            named = {}
            # PptxGenJS can assign colliding IDs to tables; assign unique IDs to every object.
            for number, nv in enumerate(tree.findall(".//p:cNvPr", NS),1):
                nv.set("id", str(number))
                if nv.get("name") in named:
                    raise ValueError("Duplicate compiler object name: " + nv.get("name"))
                named[nv.get("name")] = nv
            entries = {}
            rels=relationships(zin,part)
            for item in page.elements:
                nv = named.get(item.id)
                if nv is None:
                    raise ValueError(f"Missing compiled object: {page.slideId}/{item.id}")
                if item.type == "connector":
                    shape = nv.getparent().getparent()
                    if shape.tag not in (tag("p","sp"),tag("p","cxnSp")):
                        raise ValueError("Expected line shape before connector binding")
                    shape.tag = tag("p","cxnSp")
                    for body in shape.findall("p:txBody", NS):
                        shape.remove(body)
                    nvprops = nv.getparent()
                    nvprops.tag = tag("p","nvCxnSpPr")
                    cnv = nvprops.find("p:cNvSpPr",NS)
                    if cnv is not None:
                        nvprops.remove(cnv)
                    cnv = nvprops.find("p:cNvCxnSpPr",NS)
                    if cnv is not None:
                        nvprops.remove(cnv)
                    cnv = E.Element(tag("p","cNvCxnSpPr"))
                    nvprops.insert(1,cnv)
                    geometry=connector_geometry(page,item)
                    E.SubElement(cnv, tag("a","stCxn"), id=named[item.sourceElementId].get("id"), idx=str(geometry["startSite"]))
                    E.SubElement(cnv, tag("a","endCxn"), id=named[item.targetElementId].get("id"), idx=str(geometry["endSite"]))
                shape = nv.getparent().getparent()
                entries[item.id] = {"name":item.id,"shapeId":int(nv.get("id")),"type":item.type,
                    "relationships":[{"attribute":E.QName(k).localname,"id":v,"targetPart":rels[v]}
                        for child in shape.iter() for k,v in child.attrib.items() if k.startswith("{"+NS["r"]+"}")]}
                if item.id+"__text" in named:
                    entries[item.id]["labelShapeId"]=int(named[item.id+"__text"].get("id"))
            mapped["slides"].append({"slideId":page.slideId,"part":part,"elements":entries})
            replacements[part]=E.tostring(root,xml_declaration=True,encoding="utf-8",standalone=True)
        # Chart XML otherwise specifies Latin fonts only; Chinese silently falls back to a different face.
        for part in zin.namelist():
            if part.startswith(("ppt/charts/","ppt/theme/")) and part.endswith(".xml"):
                root=E.fromstring(zin.read(part))
                for latin in root.findall(".//a:latin",NS):
                    parent=latin.getparent();ea=parent.find("a:ea",NS)
                    if ea is None:
                        ea=E.Element(tag("a","ea"));parent.insert(list(parent).index(latin)+1,ea)
                    ea.set("typeface",latin.get('typeface') or spec.theme.fontFamily)
                replacements[part]=E.tostring(root,xml_declaration=True,encoding="utf-8",standalone=True)
        for item in zin.infolist():
            zout.writestr(item, replacements.get(item.filename,zin.read(item.filename)))
    temporary.replace(file)
    return mapped

@project_write
def build_project(project, config):
    project = Path(project).resolve()
    spec = load_project(project)
    project_manifest = read_json(project / "manifest.json")
    build_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:8]
    dest = project / "builds" / build_id
    dest.mkdir(parents=True, exist_ok=False)
    snapshot = spec.model_dump(mode="json")
    # Node resolves assets relative to the project via an explicit snapshot field-free base path.
    input_file = dest / "project.json"
    write_json(input_file, snapshot)
    manifest = BuildManifest(buildId=build_id,deckId=spec.deck.deckId,revision=spec.deck.revision,
                             status="running",inputSha256=sha256(input_file),startedAt=now())
    write_json(dest / "build.json", manifest.model_dump())
    if operation.get():
        write_json(dest/'task.json',dict(operation=operation.get()))
    project_manifest["builds"].append(build_id)
    write_json(project / "manifest.json",project_manifest)
    try:
        resources = []
        for asset in spec.assetManifest.assets:
            source = project / asset.path
            target = dest / "resources" / asset.assetId / Path(asset.path).name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source,target)
            resources.append({"kind":"asset","id":asset.assetId,"path":str(target.relative_to(dest)),"sha256":sha256(target)})
        for source in spec.sources:
            target = dest / "resources" / "sources" / source.sourceId / Path(source.path).name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(project/source.path,target)
            resources.append({"kind":"source","id":source.sourceId,"path":str(target.relative_to(dest)),"sha256":sha256(target)})
        modules=freeze_modules(project,dest,spec,resources)
        write_json(dest/"resources.json",resources)
        node_input = dict(snapshot)
        node_input["imageMetrics"]={}
        node_input["connectorGeometry"]={s.slideId:{e.id:connector_geometry(s,e) for e in s.elements if e.type=="connector"} for s in spec.deck.slides}
        for asset in spec.assetManifest.assets:
            if asset.kind=="image":
                with Image.open(dest/"resources"/asset.assetId/Path(asset.path).name) as image:
                    node_input["imageMetrics"][asset.assetId]={"width":image.width,"height":image.height}
        # Compiler input stores explicit build-frozen absolute asset paths separately from the public schema.
        # Resource paths are rewritten inside the validated snapshot to paths relative to the project.
        node_input["assetManifest"]={"schemaVersion":1,"assets":[
            dict(a, path=str((dest/"resources"/a["assetId"]/Path(a["path"]).name).relative_to(project)))
            for a in snapshot["assetManifest"]["assets"]]}
        write_json(dest / "compiler-input.json",node_input)
        if spec.officeSource:
            from .office_bridge import build_office
            mapping=build_office(project,snapshot,dest,resources)
            write_json(dest/'resources.json',resources)
        else:
            result = run([config["node"], APP/"node/compiler/build.cjs",dest/"compiler-input.json",dest/"deck.pptx"],cwd=APP,timeout=120)
            (dest/"compiler.log").write_text(result.stdout+result.stderr,encoding="utf-8")
            mapping = bind_and_map(dest/"deck.pptx",spec)
            mapping = import_modules(dest/"deck.pptx",spec,mapping,modules)
        write_json(dest/"object-map.json",mapping)
        manifest.status="built"
        manifest.outputSha256=sha256(dest/"deck.pptx")
        manifest.files={"pptx":"deck.pptx","spec":"project.json","objects":"object-map.json","log":"compiler.log","resources":"resources.json"}
        write_json(dest/"environment.json",{
            "node":config["node"],"python":config["python"],"fontFamily":spec.theme.fontFamily,
            "pptxgenjs":"4.0.1","compilerSha256":sha256(APP/"node/compiler/build.cjs"),
            "binderSha256":sha256(Path(__file__)),"importerSha256":sha256(APP/"src/pptflow/adapters/pptx_import/__init__.py"),
            "packageLockSha256":sha256(APP/"package-lock.json")})
        manifest.files["environment"]="environment.json"
        manifest.fileHashes={name:sha256(dest/name) for name in ("compiler-input.json","object-map.json","resources.json","environment.json")}
    except Exception as exc:
        manifest.status="failed"
        manifest.error=str(exc)
        if isinstance(exc,subprocess.CalledProcessError):
            (dest/"compiler.log").write_text((exc.stdout or "")+(exc.stderr or ""),encoding="utf-8")
        raise
    finally:
        manifest.finishedAt=now()
        write_json(dest/"build.json",manifest.model_dump())
    return {"status":manifest.status,"buildId":build_id,"file":str(dest/"deck.pptx")}

def find_build(project, build_id=None):
    project=Path(project).resolve()
    state=read_json(project/"manifest.json")
    if build_id is None:
        if not state["builds"]: raise ValueError("No builds in project")
        build_id=state["builds"][-1]
    if build_id not in state["builds"]:
        raise ValueError("Unknown build ID: "+build_id)
    dest=project/"builds"/build_id
    if not dest.resolve().is_relative_to((project/"builds").resolve()):
        raise ValueError("Invalid build path")
    return dest

@project_write
@office_write
def render_project(project, config, build_id=None, edit_probe=False, *, measure_groups=False):
    dest=find_build(project,build_id)
    manifest=read_json(dest/"build.json")
    if manifest["status"] not in ("built","rendered","audited"):
        raise ValueError("Render requires a successful build")
    if sha256(dest/"deck.pptx")!=manifest["outputSha256"]:
        raise ValueError("Build PPTX changed; create a new build for this input")
    def publish_render(render_dir):
        manifest['status']='rendered'
        manifest['files']['render']=str((render_dir/'office-result.json').relative_to(dest))
        manifest['files'].pop('review',None)
        write_json(dest/'build.json',manifest)
        return dict(status='rendered',buildId=dest.name,render=str(render_dir),officeReport=manifest['files']['render'])
    receipt=None
    if operation.get():
        receipt=dest/'render-operations'/(hash_bytes(operation.get().encode()).hexdigest()+'.json')
        if receipt.is_file():
            saved=read_json(receipt)
            if saved['operation']!=operation.get() or saved['pptxSha256']!=manifest['outputSha256']:
                raise ValueError('Office operation does not match the current PPTX')
            report=contained(dest,saved['report'])
            if report.is_file() and read_json(report).get('status')=='completed':
                from .audit import inspect_office
                inspect_office(dest,report)
                return publish_render(report.parent)
    render_dir=dest/"render"/(datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")+"-"+uuid.uuid4().hex[:6])
    if receipt:
        write_json(receipt,dict(operation=operation.get(),pptxSha256=manifest['outputSha256'],
            report=str((render_dir/'office-result.json').relative_to(dest))))
    plan = edit_plan(read_json(dest/"project.json"),read_json(dest/"object-map.json")) if edit_probe else []
    plan_file=dest/"edit-plan.json"
    write_json(plan_file,plan)
    command=[config["powershell"],"-NoProfile","-File",APP/"scripts/render-office.ps1",
             "-InputPptx",dest/"deck.pptx","-OutputDir",render_dir,"-PlanFile",plan_file,"-MapFile",dest/"object-map.json"]
    if measure_groups:command.append('-MeasureGroups')
    try:
        result=run(command,timeout=180)
        (render_dir/"command.log").write_text(result.stdout+result.stderr,encoding="utf-8")
    except subprocess.CalledProcessError as exc:
        render_dir.mkdir(parents=True,exist_ok=True)
        (render_dir/"command.log").write_text((exc.stdout or "")+(exc.stderr or ""),encoding="utf-8")
        report=render_dir/'office-result.json'
        if report.is_file() and str(read_json(report).get('error','')).startswith(('Existing PowerPoint session','Existing Excel session')):
            raise EnvironmentBusy('PowerPoint 或 Excel 正被使用，已保留现有会话；关闭后可继续导图') from exc
        raise ValueError("Office rendering failed; see "+str(render_dir/"command.log")) from exc
    return publish_render(render_dir)

def edit_plan(spec, mapping=None):
    """Discover edit targets from this deck, never from sample-specific phrases or names."""
    plan=[]
    for kind in ("text","table","chart","connector","image","shape"):
        matches=[(i,e,s) for i,s in enumerate(spec["deck"]["slides"],1) for e in s["elements"] if e["type"]==kind]
        if kind not in ("chart","connector"): matches=matches[:1]
        for page,e,slide in matches:
            op={"kind":kind,"slide":page,"name":e["id"]}
            if kind=="text": op["value"]=(slide["headline"] if e.get("textFrom") else e["text"])+" · 复核"
            elif kind=="table": op.update(row=2,column=len(e["rows"][0]),value="编辑回读通过")
            elif kind=="chart":
                data=next(d for d in spec["datasets"] if d["datasetId"]==e["dataRef"])
                op.update(values=[s["values"][0]+i+1 for i,s in enumerate(data["series"])],rows=len(data["categories"])+1,columns=len(data["series"])+1)
            elif kind=="connector":
                op.update(target=e["targetElementId"],delta=24,
                    related=[c["id"] for c in slide["elements"] if c["type"]=="connector" and e["targetElementId"] in (c["sourceElementId"],c["targetElementId"])])
            elif kind=="shape": op["color"]=int("8ED1C0",16)
            elif kind=="image": op["delta"]=2
            plan.append(op)
    if mapping:
        for op in plan:
            entry=mapping['slides'][op['slide']-1]['elements'].get(op['name'])
            if entry:
                # Office shape names can repeat across native groups. Keep the project key for audit.
                if op['name']!=entry['name']:
                    op['elementId']=op['name']
                op['name']=entry['name']
                if entry.get('path'):op['path']=entry['path']
        selected=set();group_moves=[]
        for page,slide in enumerate(mapping["slides"],1):
            for entry in slide["elements"].values():
                if entry["type"]!="svg": continue
                group_moves.append({"kind":"svg-group","slide":page,"name":entry["name"],"delta":3,
                             "anchorName":entry["children"][-1]["name"]})
                for child in entry["children"]:
                    kind=child["kind"]
                    if kind in selected: continue
                    # A filled 2D freeform can safely exercise Nodes.SetPosition.
                    if kind=="path" and not child.get("editable2dPath"): continue
                    op={"kind":"svg-"+kind,"slide":page,"name":entry["name"],"targetName":child["name"]}
                    if kind=="text": op["value"]=child["text"]+" · 编辑"
                    elif kind=="image": op["delta"]=2
                    elif kind=="path": op.update(delta=.75,color=int("CC8822",16))
                    else: continue
                    plan.append(op);selected.add(kind)
        # Move groups after all child edits, so even a one-child module has an anchor.
        plan.extend(group_moves)
    return plan
