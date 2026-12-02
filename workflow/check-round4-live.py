"""Round-four business check using only the running workbench model connection."""
import json,time,urllib.request,urllib.parse
from pathlib import Path

def main():
    out=Path('experiments/round4-20261202');out.mkdir(parents=True,exist_ok=True);file=out/'journal.json'
    journal=json.loads(file.read_text(encoding='utf-8')) if file.exists() else {}
    def save():file.write_text(json.dumps(journal,ensure_ascii=False,indent=2),encoding='utf-8')
    def req(url,body=None,token=None,headers=None):
        request=urllib.request.Request(url,data=body if isinstance(body,bytes) else json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json','X-Pptflow':'workbench',**({'X-Project-Token':token} if token else {}),**(headers or {})})
        with urllib.request.urlopen(request,timeout=60) as response:return json.load(response)
    origin='http://127.0.0.1:8080'
    assert req(origin+'/api/settings')['mainModel']['ready']
    if 'url' not in journal:journal['url']=origin+req(origin+'/api/new-project',{'title':'第四轮原文回查与设计效果验证'})['url'];save()
    url=journal['url']
    def action(name,route,body,headers=None):
        if name not in journal:
            journal[name]=req(url+'api/'+route,body,req(url+'api/state')['token'],headers)['id'];save()
        while True:
            job=req(url+'api/agent/runs/'+journal[name])
            if job['status']!='running':
                assert job['status']=='completed',(job['status'],job.get('message'));return job
            time.sleep(2)
    text='合成演示，不代表实际项目。'+'背景说明：社区阅读空间需要理解读者需求，访谈不等于效果评估。'*230+'最终要求：地点滨河园，预算73万元，2027年3月启动，尚未实施。原始预算明细未提供，不绘制费用占比。'
    action('upload','upload',text.encode(),{'Content-Type':'application/octet-stream','X-Filename':urllib.parse.quote('社区阅读试点资料.txt'),'X-Source-ID':'reading_demo','X-Source-Origin':urllib.parse.quote('合成资料，用于原文回查和视觉表达验证')})
    brief=dict(scene='report',purpose='社区阅读空间试点方案',audience='方案讨论团队',durationMinutes=3)
    action('outline','outline-create',dict(brief=brief,instruction='生成三页：核对读者需求、滨河园试点安排、73万元预算与下一步。忠实保留文末时间地点预算与尚未实施限定，去除重复背景。',pageCount=3,outlineRevision=0))
    draft=req(url+'api/outline')['draft']
    result=action('compose','agent',dict(goal='按保存的三页大纲制作。重点改善跨页构图、阅读关系和重复表述；来源使用可理解的文件名，必要限制简洁保留。预算没有明细，不能虚构占比。无需生图，使用有语义的原生关系图。制作后实际导图、看图精修并复查。',mode='create',automatic=True,workflowRef='presentation@14',templateId='product-proposal',outlineRevision=draft['revision'],brief=brief,maxTurns=12,maxModelRequests=40))
    trace=req(url+'api/agent/runs/'+journal['compose']+'/trace')
    facts=json.dumps(req(url+'api/state'),ensure_ascii=False)
    assert all(s in facts for s in ('73','2027','滨河园'))
    summary=dict(status='business_flow_completed',projectUrl=url,jobId=journal['compose'],buildId=result['result']['buildId'],renderer=trace['polish']['renderer'],visualRounds=len(trace['polish']['visualRounds']),remainingIssues=len(trace['polish']['remainingIssues']),suggestions=len(trace['polish'].get('suggestions',[])),stageOrder=[s['stageId'] for s in trace['execution']['stages']],credentialFilesRead=False,visualReviewPending=True)
    (out/'result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(summary,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
