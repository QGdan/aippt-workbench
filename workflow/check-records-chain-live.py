"""Original private template business check using only the running workbench model connection."""
import json,time,urllib.request,urllib.parse
from pathlib import Path

def main():
    out=Path('experiments/records-chain-20261202');out.mkdir(parents=True,exist_ok=True);file=out/'journal.json'
    journal=json.loads(file.read_text(encoding='utf-8')) if file.exists() else {}
    def save():file.write_text(json.dumps(journal,ensure_ascii=False,indent=2),encoding='utf-8')
    def req(url,body=None,token=None,headers=None):
        request=urllib.request.Request(url,data=body if isinstance(body,bytes) else json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json','X-Pptflow':'workbench',**({'X-Project-Token':token} if token else {}),**(headers or {})})
        with urllib.request.urlopen(request,timeout=60) as response:return json.load(response)
    origin='http://127.0.0.1:8080'
    assert req(origin+'/api/settings')['mainModel']['ready']
    if 'url' not in journal:journal['url']=origin+req(origin+'/api/new-project',{'title':'SVG视觉重构与过程记录验证'})['url'];save()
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
    action('outline','outline-create',dict(brief=brief,instruction='生成三页：社区阅读空间试点封面、访谈不能替代效果评估、滨河园2027年3月与135万元预算及下一步。忠实保留文末事实与尚未实施限定。',pageCount=3,outlineRevision=0))
    draft=req(url+'api/outline')['draft']
    result=action('compose','agent',dict(goal='按保存的三页大纲完成一份视觉质量优先的SVG原生可编辑演示。允许设计重构，不是原版填字。围绕读者问题设计不同构图，避免大面积纯色板、重复卡片、厚标题栏和页脚底板。若原型固定装饰与内容无关，主动用同主题blank版式做开放构图。用字体层级、留白和有意义的图形解释证据边界及行动，不编造数据。无预算明细，不做费用比例图。无需生成图片，使用文字和原生图形完成表达。地点滨河园，135万元，2027年3月启动，尚未实施，来源用真实文件名和段落。制作后实际导图、看图针对性精修和复查。',mode='create',automatic=True,workflowRef='presentation@14',templateId='editorial-story',outlineRevision=draft['revision'],brief=brief,maxTurns=12,maxModelRequests=56))
    final_key='finalReview' if 'finalReview' in journal else 'recoveryReview' if 'recoveryReview' in journal else 'compose'
    active=journal[final_key]
    if final_key!='compose':result=action(final_key,'agent',{})
    trace=req(url+'api/agent/runs/'+active+'/trace')
    state=req(url+'api/state');slides=state['deck']['slides'];assert len(slides)==3,'Actual generated deck does not contain three slides'
    facts='\n'.join(e.get('text','') for slide in slides for e in slide['elements'])
    assert all(s in facts for s in ('135','2027','滨河园'))
    import re
    assert not re.search(r'(?<!\d)73\s*万元',facts),'Template sample budget leaked into actual slide text'
    assert trace['polish'].get('templatePackage',{}).get('id')=='editorial-story'
    quality=result['result'].get('quality') or trace.get('exportQuality',{})
    assert quality.get('status')=='passed' and (result['result'].get('qualityCurrent') or trace.get('exportQualityCurrent')),'Current export checks did not pass'
    assert not any(i.get('severity','error')=='error' for i in quality['issues'])
    summary=dict(status='business_flow_completed',projectUrl=url,jobId=active,initialAttempt=journal['compose'],recoveredFromCache='recoveryReview' in journal,actualPages=len(slides),templateSampleBudgetAbsent=True,buildId=result['result']['buildId'],renderer=trace['polish']['renderer'],visualRounds=len(trace['polish']['visualRounds']),remainingIssues=len(trace['polish']['remainingIssues']),suggestions=len(trace['polish'].get('suggestions',[])),stageOrder=[s['stageId'] for s in trace['execution']['stages']],credentialFilesRead=False,visualReviewPending=True,templatePackage=trace['polish'].get('templatePackage'))
    summary['officeWarnings']=sum(i['severity']=='warning' for i in quality['issues'])
    checkpoint=out/'resume-check.json'
    if checkpoint.exists():
        recovery=json.loads(checkpoint.read_text());summary['recoveredFromCache']=recovery.get('previouslySavedPagesByteIdentical',False);summary['verifiedCachedPagesReused']=recovery.get('completedPageReceiptsReused',0)
    (out/'result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(summary,ensure_ascii=False),flush=True)

if __name__=='__main__':main()
