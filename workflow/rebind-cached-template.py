"""Rebind already-authored pages to a corrected pack, preserving original run receipts.

For native template runs without generated external assets or native data bindings. This tool does not
call a model or modify the old cache; it records a distinct recovery workspace.
"""
from pathlib import Path
import argparse,json,shutil,sys
from uuid import uuid4
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'app/src'))
from pptflow.template_library import snapshot,prototype
from pptflow.agent.native_workspace import apply_template,xml
from pptflow.agent.upstream_studio import export_native
from pptflow.office_bridge import import_pptx
from pptflow.agent.mutation import office_write
from pptflow.runtime import runtime,read_json,write_json,sha256

@office_write
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--project',required=True);p.add_argument('--run',required=True);p.add_argument('--pack',required=True);a=p.parse_args()
    root=Path(a.project).resolve();old=root/'ai-runs'/a.run/'upstream-studio';outline=read_json(root/'outlines/current.json')['outline'];direction=read_json(old/'design.json');pack=snapshot(a.pack)[0]
    if list((old/'images').glob('*')):raise ValueError('This recovery helper supports template-owned images only; preserve external asset bindings separately')
    folder=root/'upstream-authoring'/('recovered-'+uuid4().hex[:8]);(folder/'svg_output').mkdir(parents=True);shutil.copytree(old/'initial/notes',folder/'notes')
    for index,page in enumerate(outline['pages'],1):
        plan=next(v for v in direction['pages'] if v['slideId']==page['slideId']);source=old/'pages'/page['slideId']/'page.svg';original=source.read_text(encoding='utf-8')
        if any(n.get('data-pptx-replace-with') in ('chart','table') for n in xml(original).iter()):raise ValueError('Native data objects require dataset bindings; this helper preserves text, shapes and template photos only')
        svg=apply_template(original,plan['template'],prototype(plan['template'],[pack]),pack['theme'])
        (folder/'svg_output'/f'{index:03d}.svg').write_text(svg,encoding='utf-8')
    config=runtime();file=export_native(folder,config,native=True,theme=pack['theme'])
    result=import_pptx(root,file,'模板修复后恢复的缓存设计.pptx',page_identity=outline['pages'])
    write_json(root/'upstream-authoring/current.json',dict(projectToken=sha256(root/'project.json'),project=str(folder.relative_to(root)),direction=direction,outline=outline,assets=[],templateWorkspace=True,datasetBindings={},templatePack=pack))
    receipt=dict(status='recovered',originalRun=a.run,cachePagesReused=len(outline['pages']),newPageModelRequests=0,packId=pack['id'],packRevision=pack['revision'],resourceHash=pack['resourceHash'],workspace=str(folder.relative_to(root)),result=result)
    write_json(folder/'recovery.json',receipt);print(json.dumps(receipt,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
