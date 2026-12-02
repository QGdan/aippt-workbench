"""Original private template business check using only the running workbench model connection."""
import json,time,urllib.request,urllib.parse
from pathlib import Path

def main():
    out=Path('experiments/template-fidelity-20261202');out.mkdir(parents=True,exist_ok=True);file=out/'journal.json'
    journal=json.loads(file.read_text(encoding='utf-8')) if file.exists() else {}
    def save():file.write_text(json.dumps(journal,ensure_ascii=False,indent=2),encoding='utf-8')
    def req(url,body=None,token=None,headers=None):
        request=urllib.request.Request(url,data=body if isinstance(body,bytes) else json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json','X-Pptflow':'workbench',**({'X-Project-Token':token} if token else {}),**(headers or {})})
        with urllib.request.urlopen(request,timeout=60) as response:return json.load(response)
    origin='http://127.0.0.1:8080'
    assert req(origin+'/api/settings')['mainModel']['ready']
    if 'url' not in journal:journal['url']=origin+req(origin+'/api/new-project',{'title':'原版绿金模板忠实套用验证'})['url'];save()
    url=journal['url']
    def action(name,route,body,headers=None):
        if name not in journal:
            journal[name]=req(url+'api/'+route,body,req(url+'api/state')['token'],headers)['id'];save()
        while True:
            job=req(url+'api/agent/runs/'+journal[name])
            if job['status']!='running':
                assert job['status']=='completed',(job['status'],job.get('message'));return job
            time.sleep(2)
    text='合成演示，不代表实际项目。'+'背景说明：社区阅读空间需要理解读者需求，访谈不等于效果评估。'*230+'最终要求：地点滨河园，预算135万元，2027年3月启动，尚未实施。原始预算明细未提供，不绘制费用占比。'
    action('upload','upload',text.encode(),{'Content-Type':'application/octet-stream','X-Filename':urllib.parse.quote('社区阅读试点资料.txt'),'X-Source-ID':'reading_demo','X-Source-Origin':urllib.parse.quote('合成资料，用于原文回查和视觉表达验证')})
    brief=dict(scene='report',purpose='社区阅读空间试点方案',audience='方案讨论团队',durationMinutes=3)
    action('outline','outline-create',dict(brief=brief,instruction='生成五页：方案封面、访谈与效果证据边界、滨河园2027年3月试点安排、135万元预算与下一步、讨论收束。忠实保留文末事实与尚未实施限定。',pageCount=5,outlineRevision=0))
    draft=req(url+'api/outline')['draft']
    result=action('compose','agent',dict(goal='按保存的五页大纲制作。重点改善跨页构图、阅读关系和重复表述；来源使用可理解的文件名，必要限制简洁保留。预算没有明细，不能虚构占比。无需生图。忠实套用原版绿金PPTX的实际页面与图形，只替换原有文字。禁止新增大面积纯色框、标题横栏、卡片或页脚底板来遮盖原模板。标题与正文应精简到原文字区域，原版渐变、照片裁切、字体和图形保持。来源必须用上传的真实文件名和段落，纯文字资料没有页码，禁止编造第1页。制作后实际导图、看图精修并复查。',mode='create',automatic=True,workflowRef='presentation@14',templateId='green-gold-report',outlineRevision=draft['revision'],brief=brief,maxTurns=12,maxModelRequests=56))
    final_key='finalReview' if 'finalReview' in journal else 'recoveryReview' if 'recoveryReview' in journal else 'compose'
    active=journal[final_key]
    if final_key!='compose':result=action(final_key,'agent',{})
    trace=req(url+'api/agent/runs/'+active+'/trace')
    state=req(url+'api/state');slides=state['deck']['slides'];assert len(slides)==5,'Actual generated deck does not contain five slides'
    facts='\n'.join(e.get('text','') for slide in slides for e in slide['elements'])
    assert all(s in facts for s in ('135','2027','滨河园'))
    import re
    assert not re.search(r'(?<!\d)73\s*万元',facts),'Template sample budget leaked into actual slide text'
    assert trace['polish'].get('templatePackage',{}).get('id')=='green-gold-report'
    quality=result['result'].get('quality',{})
    assert quality.get('status')=='passed' and result['result'].get('qualityCurrent'),'Current export checks did not pass'
    assert not any(i.get('severity','error')=='error' for i in quality['issues'])
    summary=dict(status='business_flow_completed',projectUrl=url,jobId=active,initialAttempt=journal['compose'],recoveredFromCache='recoveryReview' in journal,actualPages=len(slides),templateSampleBudgetAbsent=True,buildId=result['result']['buildId'],renderer=trace['polish']['renderer'],visualRounds=len(trace['polish']['visualRounds']),remainingIssues=len(trace['polish']['remainingIssues']),suggestions=len(trace['polish'].get('suggestions',[])),stageOrder=[s['stageId'] for s in trace['execution']['stages']],credentialFilesRead=False,visualReviewPending=True,templatePackage=trace['polish'].get('templatePackage'))
    summary['officeWarnings']=sum(i['severity']=='warning' for i in quality['issues'])
    (out/'result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(summary,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
