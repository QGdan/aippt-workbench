"""Extract the source release and check startup and compilation with installed dependencies."""
from pathlib import Path
import hashlib,json,os,posixpath,re,subprocess,sys,tempfile,time,urllib.request,zipfile


def main():
    root=Path(__file__).resolve().parents[1];release=root/'dist/aippt-workbench-1.6.0'
    manifest=json.loads((release/'manifest.json').read_text(encoding='utf-8'))
    archive=release/manifest['archive'];assert hashlib.sha256(archive.read_bytes()).hexdigest()==manifest['sha256']
    (root/'tmp').mkdir(exist_ok=True);destination=Path(tempfile.mkdtemp(prefix='release-check-',dir=root/'tmp'))
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for entry in manifest['files']:
            assert hashlib.sha256(z.read(entry['path'])).hexdigest()==entry['sha256']
        names=set(z.namelist())
        for name in ['README.md','交付说明.md','AIPPT智能体技术实现文档.md','项目技术开发文档.md','app/README.md','app/docs/workbench.md','app/docs/lightweight-skills.md']:
            for link in re.findall(r'\]\(([^)]+)\)',z.read(name).decode('utf-8')):
                if '://' not in link and not link.startswith('#'):
                    assert posixpath.normpath(posixpath.join(posixpath.dirname(name),link.split('#')[0])) in names,(name,link)
        z.extractall(destination)
    environment={**os.environ,'PYTHONPATH':str(destination/'app/src'),'NODE_PATH':str(root/'app/node_modules')}
    code="""
from pathlib import Path
import json
from pptflow.runtime import runtime
from pptflow.compiler import build_project
from pptflow.preview import preview_project
from pptflow.agent.skills import load_bundle
root=Path('examples/workbench');config=runtime()
assert len(load_bundle('presentation@13').skills)==5
assert load_bundle('presentation@13').workflow.templateWorkspace
built=build_project(root,config);preview_project(root,config,built['buildId'])
print(json.dumps(dict(status='passed',buildId=built['buildId'])))
"""
    built=subprocess.run([sys.executable,'-X','utf8','-c',code],cwd=destination,env=environment,capture_output=True,text=True,encoding='utf-8',check=True)
    subprocess.run([sys.executable,'-X','utf8','-m','unittest','discover','-s','app/tests','-p','test_native_workspace.py'],cwd=destination,env=environment,capture_output=True,text=True,encoding='utf-8',check=True)
    service=subprocess.Popen([sys.executable,'-X','utf8','-m','pptflow','serve','--project',str(destination/'examples/workbench'),'--port','8081'],cwd=destination,env=environment,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        for _ in range(50):
            try:
                with urllib.request.urlopen('http://127.0.0.1:8081/api/state',timeout=1) as response:state=json.load(response)
                break
            except OSError:
                if service.poll() is not None:raise RuntimeError(service.stderr.read().decode('utf-8','replace'))
                time.sleep(.2)
        else:raise RuntimeError('Extracted source server did not start')
        assert state['workflowRef']=='presentation@13' and state['build']['current'] and not state['model']['ready']
        assert not state['sources']
        for name in ['outline.js','desktop.js','progress.js','style.css','template-library/presentation_core.png','template-library/editorial_bleed.pptx','api/template-library']:
            with urllib.request.urlopen('http://127.0.0.1:8081/'+name) as response:assert response.status==200
    finally:
        service.terminate();service.wait(timeout=10)
    result=dict(status='passed',archive=archive.name,sha256=manifest['sha256'],files=len(manifest['files']),extractedTo=str(destination),sourceBuild=json.loads(built.stdout),officialNativeExport=True,startup=True,currentDocLinksValid=True,modelCredentialsAbsent=True,installedDependenciesReused=True)
    (release/'package-check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':main()
