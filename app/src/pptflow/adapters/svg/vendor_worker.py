"""Fresh-process entry point for the pinned SVG engine. Never patches upstream files."""
from pathlib import Path
import json
import math
import sys
import zipfile
from lxml import etree as E

SVG = "http://www.w3.org/2000/svg"
NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}

def transformed_path(d, matrix):
    from svg_to_pptx.drawingml_paths import parse_svg_path, svg_path_to_absolute, normalize_path_commands
    commands = normalize_path_commands(svg_path_to_absolute(parse_svg_path(d)))
    a,b,c,e,tx,ty = matrix
    result = []
    for command in commands:
        if command.cmd not in ("M", "L", "C", "Z"):
            raise ValueError("Unnormalized path command: " + command.cmd)
        args = []
        for i in range(0,len(command.args),2):
            x,y = command.args[i:i+2]
            args.extend((a*x+c*y+tx, b*x+e*y+ty))
        if not all(math.isfinite(v) for v in args):
            raise ValueError("Nonfinite path coordinate")
        result.append(command.cmd + " ".join(format(v,".9g") for v in args))
    return " ".join(result)

def normalize(measured, dest):
    root = E.Element(f"{{{SVG}}}svg", nsmap={None:SVG}, width="1280", height="720", viewBox="0 0 1280 720")
    E.SubElement(root,f"{{{SVG}}}rect", width="1280", height="720", fill="#FFFFFF", id="pptflow-background")
    for item in measured["items"]:
        attrs = {"id": item["normalizedId"]}
        attrs.update(item.get("style",{}))
        if item["kind"] == "path":
            attrs["d"] = transformed_path(item["d"], item["matrix"])
            if attrs.get("fill-rule")=="evenodd" and attrs.get("fill")!="none":
                if not convex_polygon(attrs["d"]):
                    # The upstream uses nonzero winding. Retain the path, require actual visual review.
                    measured["issues"].append({"sourceId":item["sourceId"],"feature":"evenodd-converted-with-nonzero-needs-visual-review","severity":"warning"})
            tag="path"
        elif item["kind"] == "text":
            tag="text"
            attrs.update({"x":str(item["x"]), "y":str(item["y"]), "font-family":item["fontFamily"],
                          "font-size":str(item["fontSize"]), "font-weight":item["fontWeight"],
                          "font-style":item["fontStyle"], "text-anchor":"start"})
            if item.get("letterSpacing"):
                attrs["letter-spacing"]=str(item["letterSpacing"])
            if abs(item["angle"]) > 1e-7:
                attrs["transform"] = f"rotate({item['angle']} {item['x']} {item['y']})"
        else:
            tag="image"
            attrs.update({k:str(item[k]) for k in ("x","y","width","height","href","preserveAspectRatio")})
        el=E.SubElement(root,f"{{{SVG}}}{tag}",**attrs)
        if tag=="text":
            el.text=item["text"]
            el.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    (dest/"normalized.svg").write_bytes(E.tostring(root,encoding="UTF-8",xml_declaration=True))

def convex_polygon(d):
    """Only this evenodd case is mathematically identical to the vendor's nonzero fill."""
    from svg_to_pptx.drawingml_paths import parse_svg_path
    commands=parse_svg_path(d)
    if sum(c.cmd=="M" for c in commands)!=1 or any(c.cmd not in ("M","L","Z") for c in commands):return False
    points=[c.args for c in commands if c.cmd in ("M","L")]
    if len(points)>1 and points[-1]==points[0]:points.pop()
    if len(points)<3:return False
    crosses=[]
    for i in range(len(points)):
        a,b,c=(points[(i+j)%len(points)] for j in range(3))
        crosses.append((b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0]))
    # Restrict to triangles/quadrilaterals; uniform turn alone is insufficient for star polygons.
    return len(points)<=4 and (all(v>=0 for v in crosses) or all(v<=0 for v in crosses))

def restore_names(dest, measured):
    trace=json.loads((dest/"upstream-trace.json").read_text(encoding="utf-8"))
    events=trace["slides"][0]["events"]
    shapes={e["id"]:e["shape_id"] for e in events if e.get("id") and e.get("shape_id") and e["decision"]=="native"}
    missing=[i["normalizedId"] for i in measured["items"] if i["normalizedId"] not in shapes]
    if missing:
        raise ValueError("Vendor did not emit normalized objects: " + ", ".join(missing[:20]))
    rows=[]
    for item in measured["items"]:
        name=(item["sourceId"] or "svg")+"/"+item["normalizedId"]
        rows.append({"sourceId":item["sourceId"],"ancestorIds":item["ancestorIds"],
                     "normalizedId":item["normalizedId"],"shapeId":shapes[item["normalizedId"]],
                     "part":"ppt/slides/slide1.xml","name":name,"kind":item["kind"],
                     **({"fallback":item["fallback"]} if item.get("fallback") else {}),
                     **({"text":item["text"]} if item["kind"]=="text" else {})})
    by_id={str(r["shapeId"]):r for r in rows}
    with zipfile.ZipFile(dest/"upstream.pptx") as zin, zipfile.ZipFile(dest/"module.pptx","w",zipfile.ZIP_DEFLATED) as zout:
        for entry in zin.infolist():
            blob=zin.read(entry.filename)
            if entry.filename=="ppt/slides/slide1.xml":
                xml=E.fromstring(blob)
                for prop in xml.findall(".//p:cNvPr",NS):
                    row=by_id.get(prop.get("id"))
                    if row:
                        prop.set("name",row["name"])
                        if row["kind"]=="text":
                            # Check a:t only; indentation in the upstream XML is not slide content.
                            actual="".join(prop.getparent().getparent().xpath(".//a:t/text()",namespaces=NS))
                            if actual!=row["text"]:
                                raise ValueError(f"Native text differs: {row['name']}: {actual!r} != {row['text']!r}")
                blob=E.tostring(xml,encoding="UTF-8",xml_declaration=True,standalone=True)
            zout.writestr(entry,blob)
    (dest/"object-map.json").write_text(json.dumps({"schemaVersion":1,"objects":rows},ensure_ascii=False,indent=2),encoding="utf-8")
    return rows

def main(dest, vendor):
    sys.path.insert(0,str(vendor/"scripts"))
    measured=json.loads((dest/"measured.json").read_text(encoding="utf-8"))
    normalize(measured,dest)
    if any(i["severity"]=="error" for i in measured["issues"]):
        result={"status":"blocked","error":"Unsupported features; see limitations and source-browser.png"}
    elif not measured["items"]:
        result={"status":"blocked","error":"SVG contains no supported visible objects"}
    else:
        from svg_to_pptx.pptx_builder import create_pptx_with_native_svg
        ok=create_pptx_with_native_svg([dest/"normalized.svg"],dest/"upstream.pptx",use_native_shapes=True,
              transition=None,animation=None,enable_notes=False,workers=1,merge_paragraphs=False,
              conversion_trace_path=dest/"upstream-trace.json")
        if not ok: raise ValueError("PPT Master conversion failed")
        rows=restore_names(dest,measured)
        result={"status":"converted","counts":{kind:sum(r["kind"]==kind for r in rows) for kind in ("text","path","image")},
                "editability":{"text":"native text boxes; measured runs remain independently editable",
                               "path":"native freeform nodes and fill; source grouping recorded in map",
                               "image":"independent bitmap picture; pixels are not editable paths"}}
    result["limitations"]=measured["issues"]
    (dest/"worker-result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")

if __name__=="__main__": main(Path(sys.argv[1]),Path(sys.argv[2]))
