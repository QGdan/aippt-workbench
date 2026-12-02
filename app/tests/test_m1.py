"""Concrete contract failures, immutable builds, native data, and connector geometry."""
from copy import deepcopy
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from lxml import etree as E
from pydantic import ValidationError
from pptflow.runtime import APP, runtime, init_project, read_json, write_json, sha256
from pptflow.contracts import Project, load_project
from pptflow.compiler import build_project, bind_and_map, NS
from pptflow.audit import inspect_package, audit_project

class Contracts(unittest.TestCase):
    def setUp(self): self.spec=read_json(APP/"examples/minimal-project/project.json")

    def test_invalid_inputs(self):
        cases=[
            ("duplicate element",lambda s:s["deck"]["slides"][0]["elements"].append(deepcopy(s["deck"]["slides"][0]["elements"][0])),"Duplicate element"),
            ("missing asset",lambda s:s["deck"]["slides"][0]["elements"][0].update(assetRef="absent"),"cover/cover-photo"),
            ("out of canvas",lambda s:s["deck"]["slides"][0]["elements"][1]["boxPt"].update(x=950),"cover/cover-eyebrow"),
            ("NaN",lambda s:s["datasets"][0]["series"][0]["values"].__setitem__(0,float("nan")),"finite"),
            ("data lengths",lambda s:s["datasets"][0]["series"][0]["values"].pop(),"identical lengths"),
            ("unknown evidence",lambda s:s["datasets"][0].update(synthetic=False,sourceRefs=[{"sourceId":"absent"}]),"Unknown evidence source"),
            ("unproven fact",lambda s:s["ledger"]["claims"][0].update(kind="fact",status="verified"),"needs evidence"),
            ("connector endpoint",lambda s:s["deck"]["slides"][3]["elements"][5].update(targetElementId="flow-title"),"two different shape endpoints"),
            ("bad table width",lambda s:s["deck"]["slides"][2]["elements"][2].update(columnWidths=[10,10]),"columnWidths"),
            ("missing palette",lambda s:s["theme"]["colors"].pop("gold"),"missing compiler colors"),
            ("unknown field",lambda s:s.update(ignoredSetting=True),"Extra inputs"),
        ]
        for label,change,message in cases:
            with self.subTest(label=label):
                spec=deepcopy(self.spec);change(spec)
                with self.assertRaisesRegex(ValidationError,message): Project.model_validate(spec)

    def test_schema_matches_models(self):
        self.assertEqual(Project.model_json_schema(),read_json(APP/"schemas/Project.schema.json"))

    def test_resource_paths_and_hashes(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/"project";init_project(root,True)
            spec=read_json(root/"project.json")
            for bad in ("../outside.png",str(APP/"examples/minimal-project/assets/village.png"),"assets/missing.png"):
                spec["assetManifest"]["assets"][0]["path"]=bad;write_json(root/"project.json",spec)
                with self.assertRaises(ValueError): load_project(root)
            spec["assetManifest"]["assets"][0].update(path="assets/village.png",sha256="0"*64)
            write_json(root/"project.json",spec)
            with self.assertRaisesRegex(ValueError,"hash mismatch"): load_project(root)

class Runtime(unittest.TestCase):
    def test_init_does_not_clobber(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/"project";init_project(root,True)
            original=(root/"project.json").read_bytes()
            with self.assertRaisesRegex(ValueError,"already initialized"): init_project(root,True)
            self.assertEqual(original,(root/"project.json").read_bytes())
            other=Path(folder)/"existing";other.mkdir();(other/"keep.txt").write_text("keep")
            with self.assertRaisesRegex(ValueError,"empty directory"): init_project(other,True)
            self.assertEqual((other/"keep.txt").read_text(),"keep")

    def test_explicit_config_is_not_silently_ignored(self):
        with self.assertRaisesRegex(ValueError,"configuration not found"): runtime(APP/"missing-runtime.json")
        self.assertTrue(Path(runtime()["node"]).is_file())

class NativeBuild(unittest.TestCase):
    def test_numeric_table_cells_are_normalized_before_cross_runtime_compilation(self):
        spec=read_json(APP/"examples/minimal-project/project.json")
        table=next(e for e in spec["deck"]["slides"][2]["elements"] if e["type"]=="table")
        table["rows"][1]=[1.0,2.5]
        model=Project.model_validate(spec)
        self.assertEqual(model.deck.slides[2].elements[2].rows[1],["1.0","2.5"])

    def test_package_data_mapping_freezing_and_failed_build(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/"project";init_project(root,True)
            spec=read_json(root/"project.json")
            spec["datasets"][0]["series"][0]["values"][0]=-24
            spec["deck"]["slides"][0]["notes"]="第一段讲稿\n第二段讲稿"
            line=deepcopy(spec["deck"]["slides"][1]);line["slideId"]="line-case"
            next(e for e in line["elements"] if e["type"]=="chart")["chartType"]="line"
            spec["deck"]["slides"].append(line)
            nodes={e["id"]:e for e in spec["deck"]["slides"][3]["elements"]}
            nodes["source-node"]["boxPt"]["x"]=688;nodes["output-node"]["boxPt"]["x"]=48
            nodes["target-node"]["boxPt"]["y"]=270
            write_json(root/"project.json",spec)
            result=build_project(root,runtime());dest=root/"builds"/result["buildId"]
            mapping=read_json(dest/"object-map.json")
            verified=inspect_package(dest/"deck.pptx",spec,mapping)
            self.assertEqual(len(verified["charts"]),2)
            self.assertEqual(verified["counts"]["connector"],2)
            with zipfile.ZipFile(dest/"deck.pptx") as archive:
                chart=E.fromstring(archive.read("ppt/charts/chart1.xml"))
                self.assertFalse(chart.xpath("//*[local-name()='min']"),"Axis must not clip negative values")
                self.assertTrue(chart.findall(".//a:ea",NS),"Explicit Chinese chart font missing")
                slide=E.fromstring(archive.read("ppt/slides/slide4.xml"))
                flips=slide.findall(".//p:cxnSp/p:spPr/a:xfrm",NS)
                self.assertEqual(len(flips),2)
                self.assertTrue(all(x.get("flipH")=="1" for x in flips))
            # Stable IDs survive a repeated postprocess; labels are part of the node itself.
            self.assertEqual(mapping,bind_and_map(dest/"deck.pptx",load_project(root)))
            resource=dest/"resources/village/village.png";frozen=sha256(resource)
            (root/"assets/village.png").write_bytes(b"changed asset")
            self.assertEqual(sha256(resource),frozen)
            from pptflow.preview import preview_project
            preview=preview_project(root,runtime(),result['buildId'])
            html=Path(preview['file']).read_text(encoding='utf-8')
            self.assertIn('data:image/png;base64,',html)
            self.assertIn('浏览器预览',html)
            state=read_json(root/"manifest.json");state["currentBuild"]=result["buildId"];write_json(root/"manifest.json",state)
            # Restore resource before exercising the external compiler failure path.
            (root/"assets/village.png").write_bytes(resource.read_bytes())
            with patch("pptflow.compiler.run",side_effect=subprocess.CalledProcessError(1,["node"],output="fixture failure",stderr="compiler unavailable")):
                with self.assertRaises(subprocess.CalledProcessError): build_project(root,runtime())
            state=read_json(root/"manifest.json")
            self.assertEqual(state["currentBuild"],result["buildId"])
            self.assertEqual(read_json(root/"builds"/state["builds"][-1]/"build.json")["status"],"failed")
            (dest/"deck.pptx").write_bytes(b"tampered")
            report=audit_project(root,result["buildId"])
            self.assertEqual(report["status"],"failed")
            self.assertIn("PPTX hash mismatch",report["errors"])
            self.assertEqual(read_json(root/"manifest.json")["currentBuild"],result["buildId"])

if __name__=="__main__": unittest.main(verbosity=2)
