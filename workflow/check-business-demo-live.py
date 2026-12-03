"""Complete business demonstration using only configured workbench memory connections."""
import argparse,json,time,urllib.request,urllib.parse
from pathlib import Path


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origin',default='http://127.0.0.1:8080')
    parser.add_argument('--directory',default='experiments/business-demo-20261203')
    parser.add_argument('--phase',choices=('prepare','compose','refine','all'),default='all')
    parser.add_argument('--instruction-file',type=Path)
    parser.add_argument('--resume',action='store_true')
    args=parser.parse_args();folder=Path(args.directory);folder.mkdir(parents=True,exist_ok=True)
    file=folder/'journal.json';journal=json.loads(file.read_text(encoding='utf-8')) if file.exists() else dict(credentialFilesRead=False)
    def save():file.write_text(json.dumps(journal,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    def req(path,body=None,headers=None):
        data=body if isinstance(body,bytes) else json.dumps(body,ensure_ascii=False).encode() if body is not None else None
        request=urllib.request.Request(args.origin.rstrip('/')+path,data=data,
            headers={'Content-Type':'application/json','X-Pptflow':'workbench',**(headers or {})})
        with urllib.request.urlopen(request,timeout=60) as response:return json.load(response)
    settings=req('/api/settings')
    assert settings['mainModel']['ready'] and settings['imageModel']['ready'] and settings['imageModel']['enabled']
    for role in ('mainModel','imageModel'):
        journal.setdefault(role,settings[role]['model']);assert journal[role]==settings[role]['model']
    if 'url' not in journal:journal.update(url=req('/api/new-project',{'title':'完整业务演示 · 青岚预约协同试点'})['url'],startedAt=time.time());save()
    prefix=journal['url']
    def action(name,route,body,headers=None):
        if name not in journal:
            journal[name]=req(prefix+'api/'+route,body,{'X-Project-Token':req(prefix+'api/state')['token'],**(headers or {})})['id'];save()
        path=prefix+'api/agent/runs/'+journal[name];job=req(path)
        if args.resume and job['status'] in ('failed','interrupted','attention','paused','waiting_credentials','waiting_environment'):
            req(path+'/control',{'action':'resume','revision':job['revision']})
        previous=None
        while True:
            job=req(path);marker=(job['status'],job.get('stage'),job.get('message'))
            if marker!=previous:print(json.dumps(dict(action=name,status=marker[0],stage=marker[1],message=marker[2]),ensure_ascii=False),flush=True);previous=marker
            if job['status']!='running':break
            time.sleep(4)
        assert job['status']=='completed',(job['id'],job['status'],job.get('message'),job.get('error'))
        return job
    if args.phase=='refine':
        assert args.instruction_file and 'compose' in journal
        parent_id=journal.get('currentRun',journal['compose']);parent=req(prefix+'api/agent/runs/'+parent_id)
        key='refine_'+args.instruction_file.stem
        job=action(key,'agent/runs/'+parent_id+'/followups',dict(revision=parent['revision'],
            projectToken=req(prefix+'api/state')['token'],mode='improve',output='pptx_pdf',
            instruction=args.instruction_file.read_text(encoding='utf-8-sig'),maxTurns=12,maxModelRequests=40,maxActiveSeconds=5400))
        trace=req(prefix+'api/agent/runs/'+job['id']+'/trace')
        (folder/('trace-'+key+'.json')).write_text(json.dumps(trace,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        journal.update(currentRun=job['id'],buildId=trace['buildId']);save()
        print(json.dumps(dict(refined=True,runId=job['id'],buildId=trace['buildId'],requests=trace['usage']['requests']),ensure_ascii=False),flush=True)
        return
    brief=dict(scene='report',purpose='青岚服务中心预约协同试点决策',audience='中心负责人、运营主管与信息化负责人',durationMinutes=10)
    materials={
        'brief':('青岚试点方案.txt','''合成业务案例，用于PPT制作验证，全部机构、数据与拟议方案均为虚构，不代表真实经营结果。
业务问题：青岚服务中心的预约由居民发起，受理岗核验，调度岗安排，晨光站或湖畔站提供服务。当前交接信息分散，拟用两个站点开展预约协同试点。会议需要决定试点范围、36万元预算上限和启动安排，尚未批准或实施。
预约履约.csv记录2026年4月至9月已确认预约和完成服务的合成月度台账，单位为件；同月完成服务来自该月已确认预约，履约率=完成服务/已确认预约。只能说明记录变化，不能证明某项措施有效。9月560件预约、487件完成，履约率约87.0%，试点目标90%属于拟议目标，不是既有结果。
延迟分类.csv为2026年9月抽取的100件延迟预约的合成主因分类，每件只归入一种主因，四类互斥且覆盖该样本。重复录入41件，跨岗确认27件，补件等待19件，排班冲突13件；前两项共68件，仅代表此样本。不能外推总体比例或认定因果。图表以件为单位展示。
流程职责：居民提交预约，受理岗核验资料；资料不齐时通知居民补件，补件后回到受理岗再次核验。资料齐全交调度岗检查容量；容量不足进入候补安排，居民确认新时段后回到调度岗。容量可用则交晨光站或湖畔站执行服务。服务异常由主管人工复核，再交调度岗重新安排。服务完成后记录结果，运营岗据此复盘，更新调度规则并反馈给调度岗。用可编辑的多角色流程图体现条件分支、两条回流及运营反馈，箭头标明交接内容或条件，不把这些关系缩成一排卡片。流程是拟议方案，不表示已实现自动化。
预算计划.csv单位万元，总预算上限36万元：系统适配12、人员培训6、试点运营10、评估与复盘8。为内部演示的拟议分配，不是报价或实际支出。不编造回报率、收益或已验证节省。
试点拟于2027年3月1日启动，持续12周，范围晨光站和湖畔站。第1至2周由运营主管与信息化负责人统一字段、交接责任并完成培训；第3至6周由两站负责人开展受控试点；第7至10周由运营岗复盘补件与排班问题；第11至12周形成评估报告，再决定调整、扩展或停止。系统适配工作由信息化负责人负责，预算上限由中心负责人批准。
评估规则均为拟议：预约履约率目标至少90%；处理时长中位数目标不高于24小时，以提交齐全资料至完成受理的时间计算，目前未提供基线时长。若出现严重隐私事件，暂停试点并人工复核；未达目标应调整后复测，不能直接扩点。不要写成已达到目标。
图片用途：两张不同但统一风格的AI场景示意，分别表现社区预约服务环境和居民与受理人员交接资料的业务情境，不是实景照片或试点成果证据。图片无文字、标志或图表，标题、数字、流程关系必须用PPT原生对象。可见处简明标注AI场景示意。
演示叙事：封面介绍主题；第二页提出本次决策和先解决交接的建议；第三页看预约/完成趋势；第四页看延迟分类；第五页展示拟议跨岗流程及回流；第六页展示预算和负责人；第七页说明12周计划与评估条件；第八页明确今天需要确认的范围、预算和启动决定。完整解释、定义与来源放在备注。'''),
        'appointments':('预约履约.csv','月份,已确认预约,完成服务\n2026-04,360,288\n2026-05,390,320\n2026-06,430,361\n2026-07,480,408\n2026-08,510,439\n2026-09,560,487\n'),
        'delays':('延迟分类.csv','主因,延迟件数\n重复录入,41\n跨岗确认,27\n补件等待,19\n排班冲突,13\n'),
        'budget':('预算计划.csv','预算项目,预算万元\n系统适配,12\n人员培训,6\n试点运营,10\n评估与复盘,8\n')}
    if args.phase in ('prepare','all'):
        for ident,(name,text) in materials.items():
            action('upload_'+ident,'upload',text.encode('utf-8'),{'Content-Type':'application/octet-stream','X-Filename':urllib.parse.quote(name),
                'X-Source-ID':ident,'X-Source-Origin':urllib.parse.quote('明确标注的合成业务案例')})
        action('outline','outline-create',dict(brief=brief,pageCount=8,outlineRevision=0,instruction=
            '生成共8页含封面的完整试点决策演示，严格按资料给定的8页叙事。P01封面/P02决策情境使用不同的AI场景配图，两个数据页分别使用真实可编辑折线图、柱形图。P05复杂多角色流程图须体现补件、候补、主管异常复核及运营反馈。P06可编辑预算表合计36万元。P07计划及拟议评估条件，P08今天的决策。用清楚、具体的短标题和简洁正文，不写口号。全部保留合成、抽样、目标尚未达成等限定。每页填写可讲述的备注和对应实际sourceIds，图片为场景示意不能证明成效。'))
        draft=req(prefix+'api/outline')['draft'];(folder/'outline.json').write_text(json.dumps(draft,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        assert len(draft['outline']['pages'])==8
        print(json.dumps(dict(prepared=True,url=prefix),ensure_ascii=False),flush=True)
    if args.phase=='prepare':return
    draft=req(prefix+'api/outline')['draft']
    goal=('按保存的8页大纲制作完整的青岚服务中心预约协同试点业务演示。使用editorial-story设计包保持统一色彩与中文字体，内容不适合固定槽位时使用同主题blank页型。'
          '主标题、图表、流程关系和预算表均用原生可编辑对象，严禁整页截图。P03必须用真实原生折线图表达六个月已确认预约与完成服务；P04必须用真实原生柱形图表达四类延迟件数，数据严格来自已上传CSV。'
          'P05做占据主要画布的复杂多角色流程关系图，含条件标签、补件回流、候补回流、主管异常复核与运营反馈路径；保留清楚阅读顺序和角色责任，避免线穿字或关系被卡片替代。'
          'P01/P02通过工作台已配置生图连接生成两张不同的业务场景示意，统一克制的青绿/米白编辑插画风格，具体表现预约服务场景与资料交接；不要把文字或数据烘焙进图片。'
          '封面选右侧半幅全高场景、左侧原生标题；第二页另一张图辅助解释交接问题，不与封面重复。把这些实际生成图片放进页面，不仅给出提示词。显著但简洁标注合成案例与AI场景示意。'
          '正文简洁，完整解释和来源放备注，来源名称真实。保持36万元合计、试点时间和全部口径；不编造成效、时长基线或投资回报。'
          '整稿构图随页面任务变化，不能每页堆卡片。制作后实际PowerPoint导图，全稿看图复查，按真实问题定向修正并导出同版PPTX/PDF。交付核验以宿主收据为依据，不为已解决的凭证问题重绘页面。')
    job=action('compose','agent',dict(goal=goal,mode='create',automatic=True,workflowRef='presentation@14',templateId='editorial-story',outlineRevision=draft['revision'],
        brief=brief,output='pptx_pdf',maxTurns=12,maxModelRequests=80,maxActiveSeconds=7200))
    trace=req(prefix+'api/agent/runs/'+journal['compose']+'/trace')
    (folder/'trace.json').write_text(json.dumps(trace,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    journal.update(composeComplete=True,buildId=trace['buildId'],result=job.get('result'),finishedAt=time.time());save()
    print(json.dumps(dict(completed=True,project=args.origin.rstrip('/')+prefix,runId=journal['compose'],buildId=trace['buildId'],usage=trace['usage']['returnedUsage'],requests=trace['usage']['requests']),ensure_ascii=False),flush=True)


if __name__=='__main__':main()
