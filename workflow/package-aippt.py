"""Package the local source release without user projects, credentials or installed dependencies."""
from hashlib import sha256
import json
from pathlib import Path
import re
import zipfile,tempfile,sys


def main():
    root=Path(__file__).resolve().parents[1]
    out=root/'dist/aippt-workbench-1.7.0';out.mkdir(parents=True,exist_ok=True)
    roots=['app/template-packs','app/src','app/web','app/node','app/scripts','app/layouts','app/themes','app/schemas','app/agent-skills','app/vendor/ppt-master',
        'app/docs','app/tests','app/examples','archive/pre-stage-delivery-20261201','PPT技术路线验证/fusion/vendor/svg2pptx',
        'experiments/office-workbench-20261201','experiments/generation-recovery-20261201','archive/workbench-1.1.0-20261201','archive/workbench-1.2.0-20261201','archive/workbench-1.3.0-20261201','archive/workbench-1.4.0-20261201','archive/workbench-1.5.0-20261201','archive/workbench-1.6.0-20261201','archive/workbench-1.6.1-20261201']
    names=['README.md','AGENTS.md','交付说明.md','AIPPT智能体技术实现文档.md','项目技术开发文档.md','项目开发工作流.md','start-aippt.ps1','setup-aippt.ps1',
        'app/README.md','app/pyproject.toml','app/package.json','app/package-lock.json','app/pptflow.ps1','app/THIRD_PARTY_NOTICES.md',
        'app/config/runtime.example.json','app/config/provider.example.json','app/config/svg-vendor.lock.json',
        'workflow/development-workflow.json','workflow/final-delivery-plan.md','workflow/package-aippt.py','archive/advanced-flow-20261201/README.md',
        'archive/workbench-1.0.0-20261201/README.md','workflow/build-design-library.py','workflow/build-template-library.py','workflow/build-template-packs.py','workflow/check-themed-studio-live.cjs','workflow/collect-themed-studio.py','workflow/collect-template-studio.py','workflow/check-template-studio-live.cjs','workflow/check-template-library-browser.cjs','workflow/check-desktop-save.ps1','workflow/check-release-package.py']
    names+=['experiments/visual-studio-20261201/delivery-summary.json','experiments/visual-studio-20261201/browser-check.json']
    names+=['experiments/scoped-polish-20261201/delivery-summary.json']
    names+=['experiments/upstream-studio-20261201/delivery-summary.json','experiments/upstream-studio-20261201/browser-check.json']
    names+=['experiments/template-packs-20261201/render-summary.json']
    names+=['experiments/template-gallery-20261201/browser-check.json','experiments/themed-studio-20261201/result.json','experiments/themed-studio-20261201/delivery-summary.json']
    names+=['experiments/template-studio-20261201/delivery-summary.json','experiments/template-studio-20261201/browser-check.json']
    paths={root/name for name in names}
    for name in roots:paths.update(p for p in (root/name).rglob('*') if p.is_file())
    # Build a clean starter without reading or copying the user's current workbench.
    sys.path.insert(0,str(root/'app/src'))
    from pptflow.workbench import start_project
    temporary=tempfile.TemporaryDirectory(prefix='aippt-demo-');demo=Path(temporary.name)/'demo';start_project(demo)
    demo_files={f'examples/workbench/{name}':(demo/name).read_bytes() for name in ('project.json','layouts.json','manifest.json')}
    paths={p for p in paths if not any(x in p.parts for x in ('__pycache__','node_modules','.git','.aippt','ai-runs','agent-runs','.pptflow','release'))
        and not p.name.endswith(('.pyc','.local.json','.lock','.tmp')) and p.name not in ('journal.json','debug.json','debug.png','browser-debug.json','before-desktop.pptx','desktop-edited.pptx')}
    entries=[]
    archive=out/'aippt-workbench-1.7.0.zip'
    with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
        for p in sorted(paths):
            if not p.is_file():raise ValueError('Missing release input: '+str(p.relative_to(root)))
            data=p.read_bytes()
            if re.search(rb'sk-[A-Za-z0-9_-]{24,}',data):raise ValueError('Possible credential in release input; packaging stopped')
            name=p.relative_to(root).as_posix()
            z.writestr(name,data);entries.append(dict(path=name,bytes=len(data),sha256=sha256(data).hexdigest()))
        for name,data in demo_files.items():
            z.writestr(name,data);entries.append(dict(path=name,bytes=len(data),sha256=sha256(data).hexdigest()))
    temporary.cleanup()
    manifest=dict(version='1.7.0',format='source_distribution',releaseStatus='delivered',defaultWorkflow='presentation@14',archive=archive.name,bytes=archive.stat().st_size,
        sha256=sha256(archive.read_bytes()).hexdigest(),files=entries,
        excludes=['user projects','runtime database','credentials','installed dependencies','historical experiments'])
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert all(sha256(z.read(item['path'])).hexdigest()==item['sha256'] for item in entries)
    print(json.dumps(dict(status='packaged',file=str(archive),files=len(entries),bytes=manifest['bytes'],sha256=manifest['sha256']),ensure_ascii=False))


if __name__=='__main__':main()
