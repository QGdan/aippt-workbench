"""Start a separate editable document from the saved outline, not from the current deck."""
from hashlib import sha256 as digest
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory

from .agent.chapter_data import permitted
from .agent.goal import GoalRequest
from .agent.mutation import ProjectConflict,project_lock
from .contracts import contained,load_project
from .planning.draft import read_outline,source_fingerprint,check_sources,DraftContent
from .runtime import read_json,sha256,write_json


def seed_document(source,target,request):
    from .workbench import start_project
    draft=read_outline(source)
    if not draft or request.outlineRevision!=draft['revision']:raise ProjectConflict('大纲已更新，请刷新后生成')
    original=load_project(source).model_dump(mode='json')
    outline=draft['outline'];check_sources(DraftContent.model_validate(outline),original)
    used={key for page in outline['pages'] for key in page['sourceIds']}
    start_project(target)
    value=read_json(target/'project.json')
    value['brief']=dict(outline['brief'],purpose=outline['title'][:150])
    value['sources']=[s for s in original['sources'] if s['sourceId'] in used]
    value['documents']=[d for d in original['documents'] if d['sourceId'] in used]
    value['datasets']=[d for d in original['datasets'] if permitted(d,used)]
    assets=[a for a in original['assetManifest']['assets'] if a.get('sourceId') in used]
    value['assetManifest']['assets']=assets
    copied={}
    for row in [*value['sources'],*assets]:
        path=contained(source,row['path'])
        if path not in copied:
            relative=f'inputs/{len(copied)+1}/{path.name}'
            dest=target/relative;dest.parent.mkdir(parents=True)
            shutil.copyfile(path,dest);copied[path]=relative
        row['path']=copied[path]
    # Only the explicit local selection follows the document. No caches, CLI homes or histories.
    for key in {request.templateId,request.layoutFamily}:
        if not key or not key.startswith('quark-'):continue
        folder=source/'adaptations'/key
        if not (folder/'pack.json').is_file():continue
        dest=target/'adaptations'/key
        for path in [folder/'pack.json',folder/'original.pptx',*(folder/'public').glob('*.jpg'),
                     *(folder/'public'/name for name in ('preview.json','overview.png'))]:
            out=dest/path.relative_to(folder);out.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(contained(source,path.relative_to(source)),out)
        (dest/'public/template.pptx').hardlink_to(dest/'original.pptx')
    write_json(target/'project.json',value)
    validated=load_project(target).model_dump(mode='json')
    draft.update(messages=[],materialReading=None,sourceFingerprint=source_fingerprint(validated))
    write_json(target/'outlines/current.json',draft)


def submit_document(active,projects,benches,lock,make_bench,token,request_id,data):
    request=GoalRequest.model_validate_json(data)
    if request.mode!='create' or not request.firstDraftOnly or not request.outlineRevision:
        raise ValueError('仅从已保存的大纲独立生成首稿')
    if not request_id or len(request_id)>100:raise ValueError('缺少有效请求 ID')
    key=digest((str(active.root)+'\0'+request_id).encode()).hexdigest()[:32]
    signature=digest((token or '').encode()+b'\0'+data).hexdigest()
    folder=projects/key
    with lock:
        if folder.exists():
            if not (folder/'creation.json').is_file() or read_json(folder/'creation.json')['signature']!=signature:
                raise ProjectConflict('本请求已用于另一份文稿')
            previous=active.store.find_request(folder,request_id)
            if not previous:raise ProjectConflict('该文稿已建立但提交状态未确认，请查看任务记录，不自动重发')
            return dict(url=f'/p/{key}/#tasks',jobId=previous[0]['id'])
        if not active.model.status()['ready']:raise ValueError('请先在设置中连接主模型')
        projects.mkdir(parents=True,exist_ok=True)
        with project_lock(active.root),TemporaryDirectory(dir=projects,prefix='.creating-') as temp:
            if sha256(active.root/'project.json')!=token:raise ProjectConflict('项目已更新，请刷新')
            draft=Path(temp)/'draft'
            seed_document(active.root,draft,request)
            write_json(draft/'creation.json',dict(signature=signature))
            draft.rename(folder)
        bench=benches[key]=make_bench(folder)
        job=bench.submit('agent',sha256(folder/'project.json'),data,'','','',request_id)
        return dict(url=f'/p/{key}/#tasks',jobId=job['id'])
