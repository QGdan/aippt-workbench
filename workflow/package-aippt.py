"""Package the local source release without user projects, credentials or installed dependencies."""
from hashlib import sha256
import json
from pathlib import Path
import re
import zipfile,tempfile,sys,tomllib,subprocess


def source_paths(root):
    """Curated release inputs, including retired resources even when Git ignores archive/."""
    retired=root/'archive/retired-svg-templates'
    roots=['app/template-packs','app/src','app/web','app/node','app/scripts','app/layouts','app/themes','app/schemas','app/agent-skills','app/vendor',
        'app/docs','app/tests','app/examples','workflow/fixtures','workflow/evidence/current','workflow/template-profiles','archive/retired-svg-templates']
    names=['README.md','AGENTS.md','技术交接报告.md','交付说明.md','AIPPT智能体技术实现文档.md',
        '路线一_原生模板填充技术实现文档.md','路线二_整页图像生成与可编辑化技术实现文档.md','AIPPT后续技术实施与验收指南.md','start-aippt.ps1','setup-aippt.ps1',
        'app/README.md','app/pyproject.toml','app/package.json','app/package-lock.json','app/pptflow.ps1','app/THIRD_PARTY_NOTICES.md',
        'app/config/README.md','app/config/runtime.example.json','app/config/provider.example.json','app/config/pipeline.example.json','app/config/svg-vendor.lock.json','app/config/resource-terms.json','workflow/evidence/README.md',
        '.gitignore','archive/README.md','archive/HISTORY.md','dist/README.md','frozen/README.md','frozen/native-agent-1.16.0/README.md']
    names += [p.relative_to(root).as_posix() for p in (root/'workflow').iterdir() if p.is_file()]
    paths={root/name for name in names}
    for name in roots:paths.update(p for p in (root/name).rglob('*') if p.is_file())
    # In a checkout use the version-controlled or explicitly untracked source set;
    # an extracted release has no Git metadata and uses the curated roots above.
    if (root/'.git').exists():
        listed=subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard','-z'],cwd=root)
        allowed={root/Path(name) for name in listed.decode('utf-8').split('\0') if name}
        paths={p for p in paths if p in allowed or p.is_relative_to(retired)}
    return {p for p in paths if not any(x in p.parts for x in ('__pycache__','node_modules','.git','.aippt','ai-runs','agent-runs','.pptflow','release'))
        and not any(x.endswith(('.egg-info','.dist-info')) for x in p.parts)
        and not (p.is_relative_to(root/'archive') and p.suffix.lower()=='.zip')
        and not p.name.endswith(('.pyc','.local.json','.lock','.tmp')) and p.name not in ('journal.json','debug.json','debug.png','browser-debug.json','before-desktop.pptx','desktop-edited.pptx')}


def main():
    root=Path(__file__).resolve().parents[1]
    version=tomllib.loads((root/'app/pyproject.toml').read_text(encoding='utf-8'))['project']['version']
    state=json.loads((root/'workflow/development-workflow.json').read_text(encoding='utf-8'))
    out=root/f'dist/aippt-workbench-{version}';out.mkdir(parents=True,exist_ok=True)
    paths=source_paths(root)
    # Build a clean starter without reading or copying the user's current workbench.
    sys.path.insert(0,str(root/'app/src'))
    from pptflow.workbench import start_project
    temporary=tempfile.TemporaryDirectory(prefix='aippt-demo-');demo=Path(temporary.name)/'demo';start_project(demo)
    demo_files={f'examples/workbench/{name}':(demo/name).read_bytes() for name in ('project.json','layouts.json','manifest.json')}
    entries=[]
    archive=out/f'aippt-workbench-{version}.zip'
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
    manifest=dict(version=version,format='source_distribution',releaseStatus=state.get('releaseStatus','candidate'),defaultWorkflow=state['defaultWorkflow'],archive=archive.name,bytes=archive.stat().st_size,
        sha256=sha256(archive.read_bytes()).hexdigest(),files=entries,
        excludes=['user projects','runtime database','credentials','installed dependencies','historical experiments','historical release archives'])
    (out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert all(sha256(z.read(item['path'])).hexdigest()==item['sha256'] for item in entries)
    print(json.dumps(dict(status='packaged',file=str(archive),files=len(entries),bytes=manifest['bytes'],sha256=manifest['sha256']),ensure_ascii=False))


if __name__=='__main__':main()
