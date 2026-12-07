"""Isolated package check only; does not replace acceptance on the main 8080 workbench."""
from pathlib import Path
import hashlib,json,os,posixpath,re,shutil,subprocess,sys,tempfile,time,tomllib,urllib.request,zipfile
from urllib.parse import unquote,urlsplit


def check_document_links(archive):
    names=set(archive.namelist())
    assert not any(name.startswith('archive/releases/') or (name.startswith('archive/') and name.lower().endswith('.zip')) for name in names),'Historical release ZIPs must not be packaged'
    guides={name for name in names if posixpath.basename(name).lower()=='readme.md' and not name.startswith(('app/vendor/ppt-master/','app/vendor/svg2pptx/','app/agent-skills/upstream/ppt-master/'))}
    for name in guides | {'技术交接报告.md','交付说明.md','AIPPT智能体技术实现文档.md','app/docs/workbench.md','app/docs/lightweight-skills.md'}:
        for link in re.findall(r'\]\(([^)]+)\)',archive.read(name).decode('utf-8')):
            address=urlsplit(link.strip('<>'))
            if address.scheme or address.netloc or not address.path:continue
            target=posixpath.normpath(posixpath.join(posixpath.dirname(name),unquote(address.path)))
            assert target in names or any(entry.startswith(target.rstrip('/')+'/') for entry in names),(name,link)


def main():
    root=Path(__file__).resolve().parents[1]
    version=tomllib.loads((root/'app/pyproject.toml').read_text(encoding='utf-8'))['project']['version']
    release=root/f'dist/aippt-workbench-{version}'
    manifest=json.loads((release/'manifest.json').read_text(encoding='utf-8'))
    archive=release/manifest['archive'];assert hashlib.sha256(archive.read_bytes()).hexdigest()==manifest['sha256']
    (root/'tmp').mkdir(exist_ok=True);destination=Path(tempfile.mkdtemp(prefix='release-check-',dir=root/'tmp'))
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for entry in manifest['files']:
            assert hashlib.sha256(z.read(entry['path'])).hexdigest()==entry['sha256']
        check_document_links(z)
        z.extractall(destination)
    environment={**os.environ,'PYTHONPATH':str(destination/'app/src'),'NODE_PATH':str(root/'app/node_modules')}
    default_workflow=manifest['defaultWorkflow']
    code="""
from pathlib import Path
import json
from pptflow.runtime import runtime
from pptflow.compiler import build_project
from pptflow.preview import preview_project
from pptflow.agent.skills import load_bundle
from pptflow.template_library import catalog,snapshot,public_file,pack_folder,RETIRED_SVG_PACKS,RETIRED_ROOT
root=Path('examples/workbench');config=runtime()
bundle=load_bundle(%r)
assert bundle.skills and bundle.workflow.templateWorkspace and bundle.workflow.templateThemes
assert snapshot('auto')==[]
assert not RETIRED_SVG_PACKS.intersection(p['id'] for p in catalog()['templates'])
for pack_id in RETIRED_SVG_PACKS:
    assert pack_folder(pack_id)==RETIRED_ROOT/'app/template-packs'/pack_id
    assert (pack_folder(pack_id)/'pack.json').is_file()
    for name in ('overview.png','01.jpg','template.pptx'):
        file=public_file('/template-library/'+pack_id+'/'+name)
        assert file==RETIRED_ROOT/'app/web/template-library'/pack_id/name and file.is_file()
    try:snapshot(pack_id)
    except ValueError:pass
    else:raise AssertionError('Retired template accepted for a new task: '+pack_id)
built=build_project(root,config);preview_project(root,config,built['buildId'])
print(json.dumps(dict(status='passed',buildId=built['buildId'])))
""" % default_workflow
    built=subprocess.run([sys.executable,'-X','utf8','-c',code],cwd=destination,env=environment,capture_output=True,text=True,encoding='utf-8',check=True)
    log_path=destination/'server.log';log=log_path.open('wb')
    service=subprocess.Popen([sys.executable,'-X','utf8','-m','pptflow','serve','--project',str(destination/'examples/workbench'),'--port','8081'],cwd=destination,env=environment,stdout=subprocess.DEVNULL,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        for _ in range(50):
            try:
                if service.poll() is not None:raise RuntimeError(log_path.read_text(encoding='utf-8',errors='replace'))
                with urllib.request.urlopen('http://127.0.0.1:8081/api/runtime',timeout=1) as response:identity=json.load(response)
                if identity['processId']!=service.pid or Path(identity['sourceRoot']).resolve()!=(destination/'app').resolve():
                    raise RuntimeError('8081 belongs to another instance; isolated package startup was not verified')
                with urllib.request.urlopen('http://127.0.0.1:8081/api/state',timeout=1) as response:state=json.load(response)
                break
            except OSError:
                if service.poll() is not None:raise RuntimeError(log_path.read_text(encoding='utf-8',errors='replace'))
                time.sleep(.2)
        else:raise RuntimeError('Extracted source server did not start')
        assert state['workflowRef']==default_workflow and state['build']['current'] and not state['model']['ready']
        assert not state['sources']
        for name in ['records.js','records.css','outline.js','desktop.js','templates.js','template-library/presentation_core/01.jpg','template-library/editorial_bleed/10.jpg','progress.js','style.css','template-library/presentation_core.png','template-library/editorial_bleed.pptx','api/template-library']:
            with urllib.request.urlopen('http://127.0.0.1:8081/'+name,timeout=15) as response:
                assert response.status==200;response.read()
        with urllib.request.urlopen('http://127.0.0.1:8081/api/template-library',timeout=15) as response:library=json.load(response)
        sys.path.insert(0,str(destination/'app/src'))
        from pptflow.template_library import RETIRED_SVG_PACKS
        assert not RETIRED_SVG_PACKS.intersection(p['id'] for p in library['templates'])
        for pack_id in RETIRED_SVG_PACKS:
            for name in ('overview.png','01.jpg','template.pptx'):
                path=f'/template-library/{pack_id}/{name}'
                expected=(destination/'archive/retired-svg-templates/app/web/template-library'/pack_id/name).read_bytes()
                with urllib.request.urlopen('http://127.0.0.1:8081'+path,timeout=15) as response:
                    assert response.status==200 and response.read()==expected
        designs=[p for p in library['templates'] if p['kind']=='design']
        for pack in designs:
            for path in [pack['download'],pack['overview'],*[p['image'] for p in pack['slides']]]:
                with urllib.request.urlopen('http://127.0.0.1:8081'+path,timeout=15) as response:
                    assert response.status==200;response.read()
    finally:
        service.terminate();service.wait(timeout=10);log.close()
    result=dict(status='passed',scope='isolated_package_only',mainWorkbenchAccepted=False,archive=archive.name,sha256=manifest['sha256'],files=len(manifest['files']),extractedTo=str(destination),sourceBuild=json.loads(built.stdout),designPacks=len(designs),retiredSvgPacksAbsent=True,retiredSvgArchiveResourcesAvailable=True,historicalReleaseArchivesAbsent=True,autoTemplatePackagesEmpty=True,templateResourcesAvailable=True,startup=True,currentDocLinksValid=True,modelCredentialsAbsent=True,installedDependenciesReused=True)
    if not destination.resolve().is_relative_to((root/'tmp').resolve()):
        raise ValueError('Temporary extraction must stay inside workspace tmp')
    shutil.rmtree(destination)
    result['extractedCopyRemoved']=True
    (release/'package-check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
