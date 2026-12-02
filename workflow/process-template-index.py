"""Import a streamed manifest or label pending previews through the workbench's configured model."""
from pathlib import Path
import argparse,json,time,urllib.request,urllib.parse


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=['import','label']);parser.add_argument('--manifest');parser.add_argument('--workbench',default='http://127.0.0.1:8080/');parser.add_argument('--query',default='');parser.add_argument('--journal',default='tmp/template-index-worker.json');args=parser.parse_args()
    origin=args.workbench.rstrip('/')
    def get(path):
        with urllib.request.urlopen(origin+path,timeout=30) as response:return json.load(response)
    def post(path,body,token=None):
        request=urllib.request.Request(origin+path,data=json.dumps(body).encode(),headers={'Content-Type':'application/json','X-Pptflow':'workbench',**({'X-Project-Token':token} if token else {})})
        with urllib.request.urlopen(request,timeout=60) as response:return json.load(response)
    if args.action=='import':
        if not args.manifest:parser.error('import requires --manifest')
        batch=[];count=changed=0
        with Path(args.manifest).open(encoding='utf-8-sig') as file:
            for line in file:
                if not line.strip():continue
                batch.append(json.loads(line))
                if len(batch)==25:
                    result=post('/api/template-index/import',dict(entries=batch));count+=len(batch);changed+=result['changed'];batch=[]
            if batch:result=post('/api/template-index/import',dict(entries=batch));count+=len(batch);changed+=result['changed']
        print(json.dumps(dict(status='imported',records=count,changed=changed)));return
    path=Path(args.journal);path.parent.mkdir(parents=True,exist_ok=True)
    journal=json.loads(path.read_text(encoding='utf-8')) if path.exists() else dict(origin=origin,query=args.query,jobs=[])
    if journal['origin']!=origin or journal['query']!=args.query:raise ValueError('当前journal属于其他范围，请指定新的journal路径')
    def save():path.write_text(json.dumps(journal,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    while True:
        if journal.get('active'):
            job=get('/api/agent/runs/'+journal['active'])
            if job['status']=='completed':journal['jobs'].append(journal.pop('active'));save();continue
            if job['status']!='running':raise RuntimeError('任务'+job['id']+'已保存，状态'+job['status']+'。请在网页处理或继续该任务，再重跑此命令。')
            time.sleep(2);continue
        values=get('/api/template-index?status=pending&limit=60&q='+urllib.parse.quote(args.query))
        if not values['items']:break
        state=get('/api/state');job=post('/api/template-analyze',dict(ids=[r['id'] for r in values['items']]),state['token']);journal['active']=job['id'];save();print(json.dumps(dict(status='submitted',jobId=job['id'],previews=len(values['items']))),flush=True)
    print(json.dumps(dict(status='completed',jobs=len(journal['jobs']),credentialFilesRead=False)))


if __name__=='__main__':main()
