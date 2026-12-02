"""Import pinned WF05 modules as editable groups; never merge slide masters."""
from copy import deepcopy
from hashlib import sha256 as hash_bytes
from pathlib import PurePosixPath
import math
import posixpath
import shutil
import zipfile
from lxml import etree as E
from ...contracts import contained
from ...runtime import read_json, sha256

NS = {"p":"http://schemas.openxmlformats.org/presentationml/2006/main",
      "a":"http://schemas.openxmlformats.org/drawingml/2006/main",
      "r":"http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
REL="http://schemas.openxmlformats.org/package/2006/relationships"
CT="http://schemas.openxmlformats.org/package/2006/content-types"
def q(prefix,name): return "{"+NS[prefix]+"}"+name
def xml(root): return E.tostring(root,xml_declaration=True,encoding="utf-8",standalone=True)

def scale_object(shape, scale, origin=(0,0)):
    """Bake a uniform scale into flat WF05 objects, including text metrics.

    PowerPoint applies group xfrm to geometry but keeps text point sizes when it
    normalizes imported groups. Keep group child units 1:1 with slide units.
    Custom path coordinates remain local: xfrm ext already scales their geometry.
    """
    offset=shape.find("p:spPr/a:xfrm/a:off",NS)
    if offset is not None:
        for key,value in zip(("x","y"),origin):offset.set(key,str(round(int(offset.get(key))-value)))
    for node in shape.findall("p:spPr/a:xfrm/*",NS):
        for key in ("x","y","cx","cy"):
            if key in node.attrib:node.set(key,str(round(int(node.get(key))*scale)))
    for node in shape.iter():
        name=E.QName(node).localname
        keys=[]
        if name in ("rPr","defRPr","endParaRPr","buSzPts"):keys.append("sz" if name!="buSzPts" else "val")
        if name=="rPr":keys.extend(("kern","spc"))
        if name=="bodyPr":keys.extend(("lIns","rIns","tIns","bIns","spcCol"))
        if name=="pPr":keys.extend(("marL","marR","indent","defTabSz"))
        if name=="spcPts":keys.append("val")
        if name=="tab":keys.append("pos")
        if name=="ln":keys.append("w")
        for key in keys:
            if key in node.attrib:
                value=round(int(node.get(key))*scale)
                if key=="sz" and value<100:raise ValueError("SVG slot makes text smaller than PowerPoint's 1 pt minimum")
                node.set(key,str(value))


def source_viewport(directory, cw, ch):
    """Remove the measurement canvas's framing margin, retaining the authored viewBox."""
    measured=read_json(directory/'measured.json')
    canvas=measured['canvas'];view=measured['sourceViewBox'];a,b,c,d,e,f=measured['fit']
    if not (all(math.isfinite(v) for v in (a,b,c,d,e,f)) and a>0 and d>0 and b==0 and c==0):
        raise ValueError('Invalid normalized SVG viewport transform')
    x=(e+a*view['x'])*cw/canvas['width'];y=(f+d*view['y'])*ch/canvas['height']
    w=a*view['width']*cw/canvas['width'];h=d*view['height']*ch/canvas['height']
    if not (w>0 and h>0 and x>=-1 and y>=-1 and x+w<=cw+1 and y+h<=ch+1):
        raise ValueError('SVG source viewport falls outside the normalized module canvas')
    return x,y,w,h

def freeze_modules(project, dest, spec, resources):
    """Resolve explicit report references, verify conversion hashes and freeze dependencies."""
    modules={}
    assets={a.assetId:a for a in spec.assetManifest.assets}
    for page in spec.deck.slides:
        for item in page.elements:
            if item.type!="svg": continue
            key=(item.conversionRef.path,item.conversionRef.sha256.lower())
            if key not in modules:
                report_path=contained(project,key[0])
                if sha256(report_path)!=key[1]: raise ValueError("SVG conversion report hash mismatch")
                report=read_json(report_path)
                if report.get("status")!="converted" or report.get("assetId")!=item.assetRef:
                    raise ValueError("SVG requires a converted report for the referenced asset")
                if report["source"]["sha256"]!=sha256(contained(project,assets[item.assetRef].path)):
                    raise ValueError("SVG source differs from pinned conversion")
                files=report["files"]
                if not {"module.pptx","object-map.json","source.svg"}<=files.keys():
                    raise ValueError("SVG conversion is missing required files")
                if files["source.svg"]!=report["source"]["sha256"]:
                    raise ValueError("SVG report source hash is inconsistent")
                # Validate all before publishing frozen module paths to the compiler.
                for name,expected in files.items():
                    if sha256(contained(report_path.parent,name))!=expected:
                        raise ValueError("SVG conversion file hash mismatch: "+name)
                root=dest/"resources"/"svg"/item.assetRef/key[1][:16]
                for name,expected in {**files,"conversion.json":key[1]}.items():
                    source=contained(report_path.parent,name)
                    target=root/name
                    if not target.resolve().is_relative_to(root.resolve()): raise ValueError("Invalid SVG output path")
                    target.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,target)
                    if sha256(target)!=expected: raise ValueError("SVG changed while freezing: "+name)
                    resources.append({"kind":"svg-conversion","id":item.assetRef,
                                      "path":str(target.relative_to(dest)),"sha256":expected})
                modules[key]={"directory":root,"assetId":item.assetRef,"conversionId":report["conversionId"],
                              "reportSha256":key[1],"moduleSha256":files["module.pptx"],
                              "limitations":report.get("limitations",[])}
            elif modules[key]["assetId"]!=item.assetRef:
                raise ValueError("SVG conversion asset mismatch")
    return modules

def import_modules(file, spec, mapping, modules):
    if not modules: return mapping
    with zipfile.ZipFile(file) as zin:
        package={name:zin.read(name) for name in zin.namelist()}
    types=E.fromstring(package["[Content_Types].xml"])
    for page_index,page in enumerate(spec.deck.slides,1):
        part=f"ppt/slides/slide{page_index}.xml"
        relpart=f"ppt/slides/_rels/slide{page_index}.xml.rels"
        root=E.fromstring(package[part]);tree=root.find("p:cSld/p:spTree",NS)
        rels=E.fromstring(package[relpart])
        next_id=max(int(n.get("id")) for n in root.findall(".//p:cNvPr",NS))+1
        for item in page.elements:
            if item.type!="svg": continue
            frozen=modules[(item.conversionRef.path,item.conversionRef.sha256.lower())]
            source_map=read_json(frozen["directory"]/"object-map.json")["objects"]
            with zipfile.ZipFile(frozen["directory"]/"module.pptx") as module:
                pres=E.fromstring(module.read("ppt/presentation.xml"))
                if len(pres.findall("p:sldIdLst/p:sldId",NS))!=1: raise ValueError("SVG module must have one slide")
                size=pres.find("p:sldSz",NS);cw=int(size.get("cx"));ch=int(size.get("cy"))
                if cw<=0 or ch<=0: raise ValueError("Invalid SVG canvas")
                src=E.fromstring(module.read("ppt/slides/slide1.xml"))
                src_tree=src.find("p:cSld/p:spTree",NS)
                objects=[deepcopy(n) for n in src_tree if n.tag not in (q("p","nvGrpSpPr"),q("p","grpSpPr"))]
                indexed={str(o["shapeId"]):o for o in source_map}
                if len(indexed)!=len(source_map): raise ValueError("Duplicate SVG object-map ID")
                # WF05's converter adds one unmapped white canvas rectangle. SVG-authored
                # backgrounds remain normal, mapped content and are deliberately retained.
                kept=[];removed=[]
                for shape in objects:
                    nv=shape.find(".//p:cNvPr",NS)
                    if nv is None: raise ValueError("SVG object lacks nonvisual properties")
                    if nv.get("id") not in indexed:
                        x=shape.find("p:spPr/a:xfrm",NS)
                        if (nv.get("id")=="2" and shape.tag==q("p","sp") and x is not None
                            and x.find("a:off",NS).attrib=={"x":"0","y":"0"}
                            and x.find("a:ext",NS).attrib=={"cx":str(cw),"cy":str(ch)}
                            and shape.find("p:spPr/a:prstGeom",NS) is not None
                            and shape.find("p:spPr/a:prstGeom",NS).get("prst")=="rect"
                            and shape.find("p:spPr/a:solidFill/a:srgbClr",NS) is not None
                            and shape.find("p:spPr/a:solidFill/a:srgbClr",NS).get("val")=="FFFFFF"
                            and shape.find("p:txBody",NS) is None):
                            removed.append(int(nv.get("id")));continue
                        raise ValueError("Unmapped SVG object; refusing silent content loss")
                    if shape.tag not in (q("p","sp"),q("p","pic"),q("p","cxnSp")):
                        raise ValueError("Unsupported module object; use a flat WF05 conversion")
                    kept.append(shape)
                nvs=[n for shape in kept for n in shape.findall(".//p:cNvPr",NS)]
                if len(nvs)!=len(indexed) or {n.get("id") for n in nvs}!=indexed.keys():
                    raise ValueError("SVG object map does not match module")
                ids={};children=[]
                for nv in nvs:
                    old=nv.get("id");entry=indexed[old]
                    if nv.get("name")!=entry["name"]: raise ValueError("SVG object name mismatch")
                    ids[old]=str(next_id);nv.set("id",str(next_id));next_id+=1
                    name=item.id+"/"+entry["name"];nv.set("name",name)
                    children.append({**entry,"moduleShapeId":entry["shapeId"],"moduleName":entry["name"],
                                     "shapeId":int(ids[old]),"name":name,"part":part})
                    shape=nv.getparent().getparent();extent=shape.find("p:spPr/a:xfrm/a:ext",NS)
                    children[-1]["editable2dPath"]=(entry["kind"]=="path" and extent is not None
                        and int(extent.get("cx"))>12700 and int(extent.get("cy"))>12700
                        and shape.find("p:spPr/a:solidFill",NS) is not None)
                src_rels=E.fromstring(module.read("ppt/slides/_rels/slide1.xml.rels"))
                source_rels={r.get("Id"):r for r in src_rels}
                src_types=E.fromstring(module.read("[Content_Types].xml"))
                migrated={};media={}
                for shape in kept:
                    for endpoint in shape.xpath(".//a:stCxn | .//a:endCxn",namespaces=NS):
                        if endpoint.get("id") not in ids: raise ValueError("Module connector points outside module")
                        endpoint.set("id",ids[endpoint.get("id")])
                    for node in shape.iter():
                        for attribute,value in list(node.attrib.items()):
                            if not attribute.startswith("{"+NS["r"]+"}"): continue
                            if value not in migrated:
                                rel=source_rels.get(value)
                                if (rel is None or rel.get("TargetMode")=="External"
                                    or rel.get("Type")!=NS["r"]+"/image"
                                    or node.tag!=q("a","blip") or attribute!=q("r","embed")):
                                    raise ValueError("Unsupported module relationship: "+value)
                                target=posixpath.normpath(posixpath.join("ppt/slides",rel.get("Target")))
                                if not target.startswith("ppt/media/") or target not in module.namelist():
                                    raise ValueError("Invalid module image part")
                                ext=PurePosixPath(target).suffix.lower()
                                overrides=[t.get("ContentType") for t in src_types if t.get("PartName")=="/"+target]
                                defaults=[t.get("ContentType") for t in src_types if t.get("Extension")==ext[1:]]
                                content=(overrides or defaults or [None])[0]
                                if content not in ("image/png","image/jpeg"): raise ValueError("Only embedded PNG/JPEG modules are supported")
                                stem=f"ppt/media/svg-{page_index}-{item.id}-{len(media)+1}"
                                new=stem+ext;counter=1
                                while new in package:
                                    new=f"{stem}-{counter}{ext}";counter+=1
                                package[new]=module.read(target);media[new]=target
                                E.SubElement(types,"{"+CT+"}Override",PartName="/"+new,ContentType=content)
                                used={r.get("Id") for r in rels};number=1
                                while "rId"+str(number) in used: number+=1
                                rid="rId"+str(number)
                                E.SubElement(rels,"{"+REL+"}Relationship",Id=rid,Type=NS["r"]+"/image",
                                             Target=posixpath.relpath(new,"ppt/slides"))
                                migrated[value]={"id":rid,"targetPart":new,"sourcePart":target,
                                                 "sha256":hash_bytes(package[new]).hexdigest()}
                            node.set(attribute,migrated[value]["id"])
                nv=root.xpath(".//p:cNvPr[@name=$name]",namespaces=NS,name=item.id)[0]
                placeholder=nv.getparent().getparent();group=E.Element(q("p","grpSp"))
                props=E.SubElement(group,q("p","nvGrpSpPr"));E.SubElement(props,q("p","cNvPr"),id=nv.get("id"),name=item.id)
                E.SubElement(props,q("p","cNvGrpSpPr"));E.SubElement(props,q("p","nvPr"))
                xfrm=E.SubElement(E.SubElement(group,q("p","grpSpPr")),q("a","xfrm"))
                left,top,source_w,source_h=source_viewport(frozen['directory'],cw,ch)
                box=item.boxPt;scale=min(box.w*12700/source_w,box.h*12700/source_h)
                w=round(source_w*scale);h=round(source_h*scale)
                x=round(box.x*12700+(box.w*12700-w)/2);y=round(box.y*12700+(box.h*12700-h)/2)
                for shape in kept:scale_object(shape,scale,(left,top))
                for name,attrs in (("off",{"x":x,"y":y}),("ext",{"cx":w,"cy":h}),
                                   ("chOff",{"x":0,"y":0}),("chExt",{"cx":w,"cy":h})):
                    E.SubElement(xfrm,q("a",name),**{k:str(v) for k,v in attrs.items()})
                group.extend(kept);tree.replace(placeholder,group)
                entry=mapping["slides"][page_index-1]["elements"][item.id]
                entry.update(children=children,relationships=[{"attribute":"embed",**r} for r in migrated.values()],
                             module={k:v for k,v in frozen.items() if k!="directory"},
                             moduleCanvasEmu={"width":cw,"height":ch},uniformScale=scale,
                             sourceViewportEmu={"x":left,"y":top,"width":source_w,"height":source_h},
                             removedCanvasShapeIds=removed,
                             groupTransform={E.QName(c).localname:dict(c.attrib) for c in xfrm})
        package[part]=xml(root);package[relpart]=xml(rels)
    package["[Content_Types].xml"]=xml(types)
    temporary=file.with_suffix(".import.pptx")
    with zipfile.ZipFile(temporary,"w",zipfile.ZIP_DEFLATED) as zout:
        for name,data in package.items(): zout.writestr(name,data)
    temporary.replace(file)
    return mapping
