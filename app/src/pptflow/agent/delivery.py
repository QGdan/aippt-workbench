"""Build delivery claims only from saved run and artifact receipts."""
import json
from ..compiler import find_build
from ..contracts import contained
from ..runtime import read_json,sha256,write_json
from .usage import usage_summary


def run_summary(store,root,run_id):
    from .inspection import task_trace
    run=store.get(root,run_id)
    trace=task_trace(store,root,run_id)
    build_id=(run.get('result') or {}).get('buildId') or next((a['buildId'] for a in reversed(trace['actions']) if a.get('buildId')),None)
    files=[];current=False
    checks=dict(structure='not_run',office='not_run',vision='not_run',humanReview='not_run')
    if build_id:
        folder=find_build(root,build_id);receipt=read_json(folder/'build.json')
        current=read_json(folder/'project.json')==read_json(root/'project.json')
        candidates=[('deck.pptx',folder/'deck.pptx',receipt['outputSha256'],'')]
        with store.connection() as db:
            steps=db.execute('SELECT files FROM steps WHERE run_id=?',(run_id,)).fetchall()
        known={k:v for row in steps for k,v in json.loads(row['files']).items()}
        preview=folder/'preview/index.html'
        expected=known.get(preview.relative_to(root).as_posix())
        if expected:candidates.append(('preview',preview,expected,''))
        if receipt['files'].get('render'):
            report=contained(folder,receipt['files']['render']);office=read_json(report)
            if office['status']=='completed' and office['sourceSha256']==receipt['outputSha256']:
                checks['office']='exported'
                for item in office['artifacts']:
                    if item['file']=='deck.pdf':candidates.append(('deck.pdf',contained(report.parent,item['file']),item['sha256'],'?render='+report.parent.name))
        for name,path,expected,query in candidates:
            valid=path.is_file() and sha256(path)==expected
            files.append(dict(name=name,buildId=build_id,sha256=expected,available=valid,current=current,
                url='artifacts/'+build_id+'/'+name+query))
    for action in trace['actions']:
        if action.get('quality') and action.get('buildId')==build_id:checks['structure']=action['quality']['status']
        if action.get('vision') and action['vision'].get('buildId')==build_id:checks['vision']='model_opinion'
    summary=dict(schemaVersion=1,runId=run_id,status=run['status'],goal=run.get('goal'),
        createdAt=run['createdAt'],updatedAt=run['updatedAt'],projectToken=run['expectedToken'],
        currentProject=run['expectedToken']==sha256(root/'project.json'),
        message=run.get('message'),parentRunId=run.get('parentRunId'),buildId=build_id,
        actions=[{k:a.get(k) for k in ('step','tool','slideId','status','message')} for a in trace['actions']],
        deliverables=files,checks=checks,usage=usage_summary(store,run_id),activeSeconds=run.get('activeSeconds',0),
        limits=dict(modelRequests=trace.get('requestLimit'),actions=trace.get('turnLimit'),activeSeconds=trace.get('activeLimit')),
        limitations=['模型视觉意见不代表人工审核或事实核验。','金额未推算；用量保留供应商原始字段。'])
    write_json(store.folder(root,run_id)/'run-summary.json',summary)
    return summary
