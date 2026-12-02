"""Package the local source release without user projects, credentials or installed dependencies."""
from hashlib import sha256
import json
from pathlib import Path
import re
import zipfile


def main():
    root=Path(__file__).resolve().parents[1]
    out=root/'dist/aippt-workbench-1.0.0';out.mkdir(parents=True,exist_ok=True)
    roots=['app/src','app/web','app/node','app/scripts','app/layouts','app/themes','app/schemas','app/agent-skills',
        'app/docs','app/tests','app/examples','archive/pre-stage-delivery-20261201','PPT技术路线验证/fusion/vendor/svg2pptx',
        'experiments/stage-delivery-20261201','experiments/stage-final-20261201','experiments/stage-canvas-20261201',
        'experiments/editor-multiselect-20261201','experiments/editor-final-20261201','experiments/stage-region-export-20261201']
    names=['README.md','AGENTS.md','交付说明.md','AIPPT智能体技术实现文档.md','项目技术开发文档.md','项目开发工作流.md','start-aippt.ps1','setup-aippt.ps1',
        'app/README.md','app/pyproject.toml','app/package.json','app/package-lock.json','app/pptflow.ps1','app/THIRD_PARTY_NOTICES.md',
        'app/config/runtime.example.json','app/config/provider.example.json','app/config/svg-vendor.lock.json',
        'workflow/development-workflow.json','workflow/final-delivery-plan.md','workflow/package-aippt.py','archive/advanced-flow-20261201/README.md',
        'workflow/check-stage-workbench-live.cjs','workflow/check-canvas-editing.cjs','workflow/check-editor-multiselect.cjs',
        'workflow/check-editor-final.cjs','workflow/check-region-export-live.cjs','workflow/check-aippt-design.cjs','workflow/check-release-package.py']
    paths={root/name for name in names}
    for name in roots:paths.update(p for p in (root/name).rglob('*') if p.is_file())
    demo=root/'examples/workbench'
    project=json.loads((demo/'project.json').read_text(encoding='utf-8-sig'))
    demo_manifest=json.loads((demo/'manifest.json').read_text(encoding='utf-8-sig'))
    latest=demo_manifest['builds'][-1] if demo_manifest['builds'] else None
    demo_manifest.update(builds=[latest] if latest else [],currentBuild=None)
    paths.update(demo/name for name in ('project.json','layouts.json','manifest.json'))
    paths.update(demo/item['path'] for item in project['sources']+project['assetManifest']['assets'])
    if latest:paths.update(p for p in (demo/'builds'/latest).rglob('*') if p.is_file())
    paths={p for p in paths if not any(x in p.parts for x in ('__pycache__','node_modules','.git','.aippt','ai-runs','agent-runs','.pptflow'))
        and not p.name.endswith(('.pyc','.local.json','.lock','.tmp')) and p.name not in ('journal.json','debug.json','debug.png','browser-debug.json')}
    entries=[]
    archive=out/'aippt-workbench-1.0.0.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(paths):
            if not p.is_file():raise ValueError('Missing release input: '+str(p.relative_to(root)))
            data=p.read_bytes()
            if p==demo/'manifest.json':data=(json.dumps(demo_manifest,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
            if re.search(rb'sk-[A-Za-z0-9_-]{24,}',data):raise ValueError('Possible credential in release input; packaging stopped')
            name=p.relative_to(root).as_posix()
            z.writestr(name,data);entries.append(dict(path=name,bytes=len(data),sha256=sha256(data).hexdigest()))
    manifest=dict(version='1.0.0',format='source_distribution',releaseStatus='delivered',defaultWorkflow='presentation@7',archive=archive.name,bytes=archive.stat().st_size,
        sha256=sha256(archive.read_bytes()).hexdigest(),files=entries,
        excludes=['user projects','runtime database','credentials','installed dependencies','historical experiments'])
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert all(sha256(z.read(item['path'])).hexdigest()==item['sha256'] for item in entries)
    print(json.dumps(dict(status='packaged',file=str(archive),files=len(entries),bytes=manifest['bytes'],sha256=manifest['sha256']),ensure_ascii=False))


if __name__=='__main__':main()
