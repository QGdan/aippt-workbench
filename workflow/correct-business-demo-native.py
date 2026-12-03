"""Apply known native corrections and render via the workbench; no model review."""
import argparse,json,time,tempfile,shutil,sys,urllib.request,urllib.parse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app/src'))
from pptflow.runtime import APP,runtime,run,write_json,sha256
from pptflow.agent.mutation import office_write


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--directory',default='experiments/business-demo-20261203')
    parser.add_argument('--resume',action='store_true');args=parser.parse_args();root=Path(__file__).resolve().parents[1];folder=root/args.directory
    jf=folder/'journal.json';j=json.loads(jf.read_text(encoding='utf-8'));project=root/'aippt-projects'/j['url'].strip('/').split('/')[-1]
    def save():write_json(jf,j)
    def req(path,body=None,headers=None):
        data=body if isinstance(body,bytes) else json.dumps(body,ensure_ascii=False).encode() if body is not None else None
        request=urllib.request.Request('http://127.0.0.1:8080'+path,data=data,headers={'Content-Type':'application/json','X-Pptflow':'workbench',**(headers or {})})
        with urllib.request.urlopen(request,timeout=60) as response:return json.load(response)
    def action(name,route,body,headers=None):
        if name not in j:
            j[name]=req(j['url']+'api/'+route,body,{'X-Project-Token':req(j['url']+'api/state')['token'],**(headers or {})})['id'];save()
        path=j['url']+'api/agent/runs/'+j[name];job=req(path)
        if args.resume and job['status'] in ('failed','attention','interrupted','waiting_environment','waiting_credentials'):
            req(path+'/control',dict(action='resume',revision=job['revision']))
        previous=None
        while True:
            job=req(path);marker=(job['status'],job.get('stage'),job.get('message'))
            if marker!=previous:print(json.dumps(dict(action=name,status=marker[0],stage=marker[1],message=marker[2]),ensure_ascii=False),flush=True);previous=marker
            if job['status']!='running':break
            time.sleep(3)
        assert job['status']=='completed',(job['status'],job.get('error'),job.get('message'))
        return job
    j.setdefault('preCorrectionBuildId',json.loads((project/'manifest.json').read_text(encoding='utf-8'))['builds'][-1]);save()
    build=project/'builds'/j['preCorrectionBuildId'];spec=json.loads((build/'project.json').read_text(encoding='utf-8'));mapping=json.loads((build/'object-map.json').read_text(encoding='utf-8'))
    manifest=json.loads((build/'build.json').read_text(encoding='utf-8'));office=build/manifest['files']['render'];report=json.loads(office.read_text(encoding='utf-8-sig'))
    plan=[]
    page=spec['deck']['slides'][1]
    lead=next(e for e in page['elements'] if e['type']=='text' and '先统一' in e.get('text','') and e['id']!='headline')
    entry=mapping['slides'][1]['elements'][lead['id']]
    plan.append(dict(kind='text',slide=2,name=entry['name'],path=entry['path'],value='先在两站开展受控试点\n保留人工复核与异常回流'))
    chart=next(e for e in spec['deck']['slides'][2]['elements'] if e['type']=='chart');entry=mapping['slides'][2]['elements'][chart['id']]
    plan.append(dict(kind='chart-labels',slide=3,name=entry['name'],path=entry['path'],show=False))
    for text in report['textBounds']:
        x,y,w,h=text['frame'];bx,by,bw,bh=text['bound']
        if text.get('wordWrap')!=0 or text.get('coordinateSpace')!='slide' or (bx+bw<=x+w+1.5 and by+bh<=y+h+1.5):continue
        entries=mapping['slides'][text['slide']-1]['elements'];entry=next((e for e in entries.values() if e['name']==text['name']),None)
        if entry:plan.append(dict(kind='fit-text-frame',slide=text['slide'],name=entry['name'],path=entry['path'],padding=2))
    if 'nativeCorrectionFolder' not in j:j['nativeCorrectionFolder']=str(Path(tempfile.mkdtemp(prefix='ppt-fix-',dir=root/'tmp')).relative_to(root));save()
    probe=root/j['nativeCorrectionFolder'];write_json(probe/'plan.json',plan)
    if not (probe/'render/office-result.json').is_file():
        @office_write
        def correct():return run([runtime()['powershell'],'-NoProfile','-File',APP/'scripts/render-office.ps1','-InputPptx',build/'deck.pptx',
            '-OutputDir',probe/'render','-PlanFile',probe/'plan.json'],timeout=240)
        value=correct();(probe/'command.log').write_text(value.stdout+value.stderr,encoding='utf-8')
    result=json.loads((probe/'render/office-result.json').read_text(encoding='utf-8-sig'))
    assert result['status']=='completed' and result['sourceUnchanged'] and all(e['passed'] for e in result['edits']),result
    output=folder/'native-corrections';output.mkdir(exist_ok=True)
    shutil.copyfile(probe/'render/office-result.json',output/'office-result.json');shutil.copyfile(probe/'plan.json',output/'plan.json')
    write_json(output/'summary.json',dict(sourceBuildId=j['preCorrectionBuildId'],sourcePptxUnchanged=True,edits=result['edits'],
        note='Native content/geometry edits in a copy; no QA thresholds changed. Original model artifacts retained.'))
    corrected=probe/'render/edited.pptx'
    imported=action('nativeImport','office-import',corrected.read_bytes(),{'Content-Type':'application/octet-stream','X-Filename':urllib.parse.quote('青岚预约协同试点_原生修正.pptx')})
    built=imported['result']['buildId'];rendered=action('nativeRender','render',dict(buildId=built))
    render=Path(rendered['result']['render']);j.update(finalBuildId=built,finalOfficeReport=str((render/'office-result.json').relative_to(project/'builds'/built)));save()
    j.update(complete=True);save()
    print(json.dumps(dict(complete=True,buildId=j['finalBuildId'],modelRequests=0),ensure_ascii=False),flush=True)


if __name__=='__main__':main()
