"""Check the package, embedded data, Office evidence, and a hash-bound visual review."""
from copy import deepcopy
from io import BytesIO
from hashlib import sha256 as hash_bytes
from pathlib import Path, PurePosixPath
import re
import posixpath
import zipfile
from lxml import etree as E
from openpyxl import load_workbook
from PIL import Image
from ..contracts import Project, contained
from ..compiler import NS, find_build, edit_plan, relationships
from ..runtime import read_json, write_json, sha256
from ..agent.mutation import project_write

NS={**NS,"c":"http://schemas.openxmlformats.org/drawingml/2006/chart"}

def require(condition, message):
    if not condition: raise ValueError(message)


def drawing_text(body):
    if body is None:return ''
    paragraphs=[]
    for paragraph in body.findall('a:p',NS):
        paragraphs.append(''.join((node.text or '') if node.tag=='{'+NS['a']+'}t' else '\n' if node.tag=='{'+NS['a']+'}br' else '' for node in paragraph.iter()))
    return '\n'.join(paragraphs).replace('\r\n','\n').replace('\r','\n')

def chart_data(archive, part, dataset):
    root=E.fromstring(archive.read(part))
    series=root.findall(".//c:ser",NS)
    require(len(series)==len(dataset["series"]),part+": series count mismatch")
    for item,expected in zip(series,dataset["series"]):
        categories=item.findall("c:cat//c:lvl/c:pt/c:v",NS) or item.findall("c:cat//c:strCache/c:pt/c:v",NS)
        values=item.findall("c:val//c:numCache/c:pt/c:v",NS)
        names=item.findall("c:tx//c:v",NS)
        require([v.text for v in categories]==dataset["categories"],part+": category cache mismatch")
        require([float(v.text) for v in values]==expected["values"],part+": numeric cache mismatch")
        require(names and names[0].text==expected["name"],part+": series name mismatch")
    external=root.find("c:externalData",NS)
    require(external is not None,part+": missing data workbook")
    workbook_part=relationships(archive,part)[external.get("{"+NS["r"]+"}id")]
    wb=load_workbook(BytesIO(archive.read(workbook_part)),data_only=True)
    sheet=wb.active
    require([sheet.cell(i+2,1).value for i in range(len(dataset["categories"]))]==dataset["categories"],part+": workbook categories mismatch")
    for column,item in enumerate(dataset["series"],2):
        require(sheet.cell(1,column).value==item["name"],part+": workbook series name mismatch")
        require([sheet.cell(i+2,column).value for i in range(len(item["values"]))]==item["values"],part+": workbook/cache mismatch")
    wb.close()
    return {"chartPart":part,"workbookPart":workbook_part,"series":len(series),"categories":len(dataset["categories"])}

def inspect_package(file, spec, mapping):
    if spec.get('officeSource'):
        from ..office_bridge import inspect_office_package
        return inspect_office_package(file,spec,mapping)
    checks={"slides":[],"charts":[],"counts":{}}
    with zipfile.ZipFile(file) as archive:
        require(archive.testzip() is None,"Corrupt ZIP entry")
        parts=set(archive.namelist())
        for part in parts:
            if part.endswith((".xml",".rels")): E.fromstring(archive.read(part))
            if part.endswith(".rels"):
                p=PurePosixPath(part)
                base=str(p.parent.parent) if part!="_rels/.rels" else ""
                for rel in E.fromstring(archive.read(part)):
                    if rel.get("TargetMode")=="External": continue
                    target=posixpath.normpath(posixpath.join(base,rel.get("Target"))).lstrip("/")
                    require(target in parts,part+": missing relationship target "+target)
        require(len([p for p in parts if re.fullmatch(r"ppt/slides/slide\d+\.xml",p)])==len(spec["deck"]["slides"]),"Slide count mismatch")
        datasets={d["datasetId"]:d for d in spec["datasets"]}
        for i,slide in enumerate(spec["deck"]["slides"],1):
            part=f"ppt/slides/slide{i}.xml"
            root=E.fromstring(archive.read(part))
            nodes=root.findall(".//p:cNvPr",NS)
            ids=[n.get("id") for n in nodes]
            require(len(ids)==len(set(ids)),part+": duplicate shape ID")
            names={n.get("name"):n for n in nodes}
            require(len(names)==len(nodes),part+": duplicate object name")
            mapped=mapping["slides"][i-1]
            require(mapped["slideId"]==slide["slideId"],"Slide mapping mismatch")
            require(set(mapped["elements"])=={e["id"] for e in slide["elements"]},"Element mapping mismatch")
            rels=relationships(archive,part)
            if file.name=="deck.pptx":
                ordered=[n.get("name") for obj in root.find("p:cSld/p:spTree",NS)
                         if obj.tag not in ("{"+NS["p"]+"}nvGrpSpPr","{"+NS["p"]+"}grpSpPr")
                         if (n:=obj.find(".//p:cNvPr",NS)) is not None]
                require(ordered==[e["id"] for e in slide["elements"]],part+": z-order differs from specification")
            for item in slide["elements"]:
                name=item["id"];kind=item["type"];at=part+"/"+name
                require(name in names,at+": missing object")
                nv=names[name];shape=nv.getparent().getparent()
                require(int(nv.get("id"))==mapped["elements"][name]["shapeId"],at+": shape ID differs from map")
                if file.name=="deck.pptx":
                    for rel in mapped["elements"][name]["relationships"]:
                        require(rels.get(rel["id"])==rel["targetPart"],at+": relationship differs from object map")
                checks["counts"][kind]=checks["counts"].get(kind,0)+1
                if kind in ("text","shape"):
                    require(shape.tag=="{"+NS["p"]+"}sp",at+": expected native shape/text")
                    text=drawing_text(shape.find('p:txBody',NS))
                    expected=slide["headline"] if item.get("textFrom") else (item.get("text") or "")
                    require(text==expected.replace('\r\n','\n').replace('\r','\n'),at+": native text mismatch")
                elif kind=="table":
                    table=shape.find(".//a:tbl",NS);require(table is not None,at+": expected native table")
                    rows=[[drawing_text(cell.find('a:txBody',NS)) for cell in row.findall("a:tc",NS)] for row in table.findall("a:tr",NS)]
                    require(rows==[[str(v).replace('\r\n','\n').replace('\r','\n') for v in row] for row in item["rows"]],at+": table cell mismatch")
                elif kind=="chart":
                    chart=shape.find(".//c:chart",NS);require(chart is not None,at+": expected native chart")
                    checks["charts"].append(chart_data(archive,rels[chart.get("{"+NS["r"]+"}id")],datasets[item["dataRef"]]))
                elif kind=="image":
                    require(shape.tag=="{"+NS["p"]+"}pic",at+": expected independent image")
                elif kind=="svg":
                    entry=mapped["elements"][name]
                    require(shape.tag=="{"+NS["p"]+"}grpSp",at+": expected editable group")
                    child_nodes=shape.findall(".//p:cNvPr",NS)[1:]
                    require({n.get("name") for n in child_nodes}=={c["name"] for c in entry["children"]},at+": module child mapping mismatch")
                    for child in entry["children"]:
                        cnv=names[child["name"]];obj=cnv.getparent().getparent()
                        require(int(cnv.get("id"))==child["shapeId"],at+": module child ID mismatch")
                        if child["kind"]=="text":
                            require("".join(obj.xpath(".//a:t/text()",namespaces=NS))==child["text"],at+": module text mismatch")
                        elif child["kind"]=="path":
                            require(obj.find("p:spPr/a:custGeom",NS) is not None,at+": module path is not native")
                        elif child["kind"]=="image":
                            require(obj.tag=="{"+NS["p"]+"}pic",at+": module image is not independent")
                        checks["counts"]["svg-"+child["kind"]]=checks["counts"].get("svg-"+child["kind"],0)+1
                    if file.name=="deck.pptx":
                        transform={E.QName(c).localname:dict(c.attrib) for c in shape.find("p:grpSpPr/a:xfrm",NS)}
                        require(transform==entry["groupTransform"],at+": module placement differs from map")
                        for rel in entry["relationships"]:
                            require(hash_bytes(archive.read(rel["targetPart"])).hexdigest()==rel["sha256"],at+": imported image differs from module")
                elif kind=="connector":
                    require(shape.tag=="{"+NS["p"]+"}cxnSp",at+": expected bound connector")
                    require(shape.find("p:txBody",NS) is None,at+": connector has forbidden text body")
                    for side,key in (("stCxn","sourceElementId"),("endCxn","targetElementId")):
                        endpoint=shape.find("p:nvCxnSpPr/p:cNvCxnSpPr/a:"+side,NS)
                        require(endpoint is not None and endpoint.get("id")==names[item[key]].get("id"),at+": unbound endpoint")
            notespart=next((target for target in rels.values() if target.startswith("ppt/notesSlides/notesSlide")),None)
            require(notespart is not None,part+": missing notes")
            notes=E.fromstring(archive.read(notespart))
            normalize_notes=lambda value:value.replace("\r","").replace("\n","")
            require(normalize_notes(slide.get("notes","")) in normalize_notes("".join(notes.xpath(".//a:t/text()",namespaces=NS))),part+": notes mismatch")
            checks["slides"].append({"slideId":slide["slideId"],"objects":len(slide["elements"]),"uniqueIds":True})
    return checks

def inspect_structure(dest):
    """Check frozen build evidence without Office, publication or file writes."""
    dest = Path(dest).resolve()
    manifest = read_json(dest/'build.json')
    require(manifest['status'] in ('built','rendered','audited'), 'Build did not succeed')
    require(sha256(dest/'project.json') == manifest['inputSha256'], 'Spec snapshot hash mismatch')
    require(sha256(dest/'deck.pptx') == manifest['outputSha256'], 'PPTX hash mismatch')
    for name, expected in manifest.get('fileHashes',{}).items():
        target = (dest/name).resolve()
        require(target.is_relative_to(dest), 'Build metadata path escapes build')
        require(sha256(target) == expected, 'Build metadata hash mismatch: '+name)
    spec = read_json(dest/'project.json'); Project.model_validate(spec)
    for resource in read_json(dest/'resources.json'):
        target = (dest/resource['path']).resolve()
        require(target.is_relative_to(dest) and sha256(target) == resource['sha256'], 'Build resource hash mismatch')
    mapping = read_json(dest/'object-map.json')
    return spec, mapping, inspect_package(dest/'deck.pptx',spec,mapping)


def text_overflows(text,cell_margins=None):
    x,y,w,h=text['frame'];bx,by,bw,bh=text['bound']
    if text.get('coordinateSpace')=='cell-local-size-only':
        left,top,right,bottom=text.get('margins') or (cell_margins or {}).get((text['slide'],text['name']),(9,9,9,9))
        return bw>w-left-right+2 or bh>h-top-bottom+2
    return bx<x-2 or by<y-2 or bx+bw>x+w+2 or by+bh>y+h+2


def inspect_office(dest, result_path=None):
    """Validate existing Office evidence without rendering or publishing an audit."""
    dest=Path(dest).resolve();manifest=read_json(dest/'build.json')
    require(sha256(dest/'project.json')==manifest['inputSha256'],'Spec snapshot hash mismatch')
    require(sha256(dest/'deck.pptx')==manifest['outputSha256'],'PPTX hash mismatch')
    spec=read_json(dest/'project.json');Project.model_validate(spec)
    if result_path is None:
        require('render' in manifest['files'],'Office rendering has not run')
        result_path=contained(dest,manifest['files']['render'])
    result_path=Path(result_path).resolve()
    require(result_path.is_relative_to(dest),'Office report path escapes build')
    render=result_path.parent;office=read_json(result_path)
    require(office['status']=='completed' and not office.get('cleanupError'),'Office did not finish cleanly')
    require(office['sourceSha256']==manifest['outputSha256'] and office['sourceUnchanged'],'Office evidence is for a different PPTX')
    require(office['slideCount']==len(spec['deck']['slides']),'Office slide count mismatch')
    names=[a['file'] for a in office['artifacts']]
    require(len(names)==len(set(names)),'Duplicate Office artifact')
    required={'deck.pdf',*(f'slide-{i:03}.png' for i in range(1,office['slideCount']+1))}
    require(required<=set(names),'Office report is missing PDF or page artifacts')
    for artifact in office['artifacts']:
        require(sha256(contained(render,artifact['file']))==artifact['sha256'],'Office artifact hash mismatch: '+artifact['file'])
    for i in range(1,office['slideCount']+1):
        with Image.open(render/f'slide-{i:03}.png') as image:
            require(image.width==1600 and image.height>0,'Invalid Office PNG')
    require((render/'deck.pdf').read_bytes().startswith(b'%PDF'),'Missing actual PDF')
    overflow=[];cell_margins={}
    if any(t.get('coordinateSpace')=='cell-local-size-only' and not t.get('margins') for t in office['textBounds']):
        from pptx import Presentation
        def walk(shapes,number):
            for shape in shapes:
                if shape.shape_type==6:walk(shape.shapes,number)
                elif shape.has_table:
                    for r,row in enumerate(shape.table.rows,1):
                        for c,cell in enumerate(row.cells,1):
                            cell_margins[number,f'{shape.name}/cell-{r}-{c}']=[v.pt for v in (cell.margin_left,cell.margin_top,cell.margin_right,cell.margin_bottom)]
        for number,slide in enumerate(Presentation(dest/'deck.pptx').slides,1):walk(slide.shapes,number)
    overflow.extend(text for text in office['textBounds'] if text_overflows(text,cell_margins))
    return result_path,office,overflow


@project_write
def audit_project(project, build_id=None):
    project=Path(project).resolve();dest=find_build(project,build_id)
    manifest=read_json(dest/"build.json")
    report={"status":"failed","buildId":dest.name,"errors":[],"visual":"unverified"}
    try:
        spec,mapping,report['package']=inspect_structure(dest)
        result_path,office,overflow=inspect_office(dest);render=result_path.parent
        report["textOverflow"]=overflow
        require(not overflow,"Office text exceeds its frame: "+", ".join(t["name"] for t in overflow))
        svg_expected=[(i,e,c) for i,s in enumerate(mapping["slides"],1) for e in s["elements"].values()
                      if e["type"]=="svg" for c in e["children"]]
        actual={(r["slide"],r["name"]):r for r in office.get("svgObjects",[])}
        require(set(actual)=={(i,c["name"]) for i,e,c in svg_expected},"Office module object readback incomplete")
        for i,e,c in svg_expected:
            row=actual[(i,c["name"])]
            require(row["shapeId"]==c["shapeId"],"Office module child ID mismatch")
            if c["kind"]=="text": require(row["text"]==c["text"],"Office module native text mismatch")
        planned=edit_plan(spec,mapping)
        require({(o["slide"],o["kind"],o["name"]) for o in planned}=={(o["slide"],o["kind"],o["name"]) for o in office["edits"]},"Run render --edit-probe to verify objects used by this deck")
        require(all(e["passed"] for e in office["edits"]),"Save/reopen edit verification failed")
        edited=deepcopy(spec)
        edited_mapping=deepcopy(mapping)
        for op in planned:
            key=op.get('elementId',op['name'])
            element=next(e for e in edited["deck"]["slides"][op["slide"]-1]["elements"] if e["id"]==key)
            if op["kind"]=="text": element.update(text=op["value"],textFrom=None)
            if op["kind"]=="table": element["rows"][op["row"]-1][op["column"]-1]=op["value"]
            if op["kind"]=="chart":
                # Office edits one embedded workbook; another chart may share its original dataRef.
                data=deepcopy(next(d for d in spec["datasets"] if d["datasetId"]==element["dataRef"]))
                data["datasetId"]=f"edited-{op['slide']}-{op['name']}"
                element["dataRef"]=data["datasetId"];edited["datasets"].append(data)
                for series,value in zip(data["series"],op["values"]): series["values"][0]=value
            if op["kind"]=="svg-text":
                child=next(c for c in edited_mapping["slides"][op["slide"]-1]["elements"][key]["children"] if c["name"]==op["targetName"])
                child["text"]=op["value"]
        report["editedPackage"]=inspect_package(render/"edited.pptx",edited,edited_mapping)
        report["office"]={"version":office["version"],"build":office["build"],"edits":office["edits"],"report":str(result_path.relative_to(dest))}
        visual_path=dest/"visual-review.json"
        if visual_path.is_file():
            visual=read_json(visual_path)
            require(visual.get("pptxSha256")==manifest["outputSha256"] and visual.get("renderReportSha256")==sha256(result_path),"Visual review refers to older artifacts")
            require(visual.get("status")=="passed" and sorted(visual.get("pages",[]))==list(range(1,office["slideCount"]+1)),"Visual review has unresolved pages")
            report["visual"]="passed"
            report["status"]="passed"
        else: report["status"]="needs_visual_review"
    except (ValueError,OSError,KeyError,zipfile.BadZipFile,E.XMLSyntaxError) as exc:
        report["errors"].append(str(exc))
    write_json(dest/"review.json",report)
    if report["status"]=="passed":
        manifest["status"]="audited";manifest["files"]["review"]="review.json"
        write_json(dest/"build.json",manifest)
        state=read_json(project/"manifest.json");state["currentBuild"]=dest.name;write_json(project/"manifest.json",state)
    return report
