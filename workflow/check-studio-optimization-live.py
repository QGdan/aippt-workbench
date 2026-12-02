"""Compare real workbench runs using its in-memory model; never load credentials."""
import argparse
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase', choices=('before', 'after'), required=True)
    parser.add_argument('--origin', default='http://127.0.0.1:8080')
    parser.add_argument('--directory', default='experiments/studio-optimization-20261202')
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--refine', action='store_true', help='After the paired run, separately validate a P03-only edit.')
    args = parser.parse_args()
    folder = Path(args.directory); folder.mkdir(parents=True, exist_ok=True)
    journal_file = folder / (args.phase + '.json')
    journal = json.loads(journal_file.read_text(encoding='utf-8')) if journal_file.exists() else {}
    origin = args.origin.rstrip('/')

    def save():
        journal_file.write_text(json.dumps(journal, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    def req(path, body=None, headers=None):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode() if body is not None else None
        request = urllib.request.Request(origin + path, data=data, headers={
            'Content-Type': 'application/json', 'X-Pptflow': 'workbench', **(headers or {})})
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)

    settings = req('/api/settings')
    assert settings['mainModel']['ready'], 'Save the workbench model connection before running.'
    journal.setdefault('model', settings['mainModel']['model'])
    assert journal['model'] == settings['mainModel']['model'], 'Comparison model changed.'
    if 'url' not in journal:
        journal.update(url=req('/api/new-project', {'title': '设计与证据优化 · ' + args.phase})['url'],
                       phase=args.phase, startedAt=time.time(), credentialFilesRead=False)
        save()
    prefix = journal['url']

    def action(name, route, body, headers=None):
        if name not in journal:
            token = req(prefix + 'api/state')['token']
            journal[name] = req(prefix + 'api/' + route, body, {'X-Project-Token': token, **(headers or {})})['id']
            save()
        path = prefix + 'api/agent/runs/' + journal[name]
        job = req(path)
        if args.resume and job['status'] in ('failed', 'interrupted', 'attention', 'paused', 'waiting_credentials', 'waiting_environment'):
            req(path + '/control', {'action': 'resume', 'revision': job['revision']})
        previous = None
        while True:
            job = req(path)
            marker = (job['status'], job.get('stage'), job.get('message'))
            if marker != previous:
                print(json.dumps(dict(phase=args.phase, action=name, status=job['status'], stage=job.get('stage'), message=job.get('message')), ensure_ascii=False), flush=True)
                previous = marker
            if job['status'] != 'running':
                assert job['status'] == 'completed', (job['id'], job['status'], job.get('message'), job.get('error'))
                return job
            time.sleep(4)

    brief = dict(scene='report', purpose='滨河园阅读服务试点决策', audience='试点决策小组', durationMinutes=5)
    text = ('合成业务案例，仅用于工作台优化对照，不代表真实经营或研究结果。\n'
            '决策背景：滨河园拟在社区阅读空间试行延时服务，需要决定试点范围、资源和评估方式。\n'
            '运营台账.csv为2026年7月至10月的合成记录，仅说明参与人次变化，不能证明延时服务产生效果。\n'
            '访谈记录：12位受访者中有8位提到下班后到访不便。样本来自便利抽样，不能估算全体居民需求比例。\n'
            + '背景说明：服务时间、实际使用与居民意见应分开理解；试点方案尚未实施，相关关系不能解释为因果。' * 130
            + '\n最终决策口径：试点地点滨河园，2027年3月启动，拟试行三个月，总预算135万元。'
              '预算明细未提供，不绘制费用占比；旧草案73万元已作废。先记录到访时段与反馈，再决定是否扩展。'
              '尚未实施，不能写成已验证效果；参与人次不等于独立人数。\n')
    csv = '月份,参与人次\n2026-07,180\n2026-08,205\n2026-09,228\n2026-10,240\n'
    for key, name, data in [('brief', '试点决策资料.txt', text), ('ops', '运营台账.csv', csv)]:
        action('upload_' + key, 'upload', data.encode('utf-8'), {
            'Content-Type': 'application/octet-stream', 'X-Filename': urllib.parse.quote(name),
            'X-Source-ID': key, 'X-Source-Origin': urllib.parse.quote('合成业务对照材料，非真实项目')})
    outline_file = folder / 'shared-outline.json'
    action('outline', 'outline-create', dict(brief=brief, pageCount=4, outlineRevision=0,
        instruction='生成四页决策简报：1试点决策与核心结论；2运营台账的月度参与人次趋势，使用原生图表；3访谈发现与证据边界，强调便利抽样、访谈不证明效果；4三个月试点行动、2027年3月启动与135万元总预算。保留尚未实施、不编造预算明细或结果。'))
    draft = req(prefix + 'api/outline')['draft']
    action('chat', 'outline-chat', dict(outlineRevision=draft['revision'], message='请保留四页页序和全部事实；把第三页讲稿补充为：8位受访者的意见不能外推为居民比例。第四页强调先记录到访时段与反馈，再决定扩展。'))
    draft = req(prefix + 'api/outline')['draft']
    if args.phase == 'before':
        outline_file.write_text(json.dumps(draft['outline'], ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    else:
        assert outline_file.exists(), 'Run the baseline first to freeze an identical outline.'
        action('outline_save', 'outline-save', dict(outlineRevision=draft['revision'], outline=json.loads(outline_file.read_text(encoding='utf-8'))))
    draft = req(prefix + 'api/outline')['draft']
    goal = ('按保存的四页大纲完成可编辑的决策简报。使用editorial-story设计包，内容不合适时用同主题blank布局。'
            '整稿保持一致但构图随阅读任务变化。用真实原生图表表达运营台账，用有意义的关系图表达访谈与效果证据的边界。'
            '保持全部事实与限定，来源使用真实文件名和原文定位，完整讲稿放备注；不堆重复卡片、厚标题栏或大色块。'
            '无需生成图片，重点验证图表、关系图与原生文字。制作后实际PowerPoint导图，看图针对性返修，导出同版PPTX和PDF。')
    result = action('compose', 'agent', dict(goal=goal, mode='create', automatic=True,
        workflowRef='presentation@14', templateId='editorial-story', outlineRevision=draft['revision'],
        brief=brief, output='pptx_pdf', maxTurns=12, maxModelRequests=48, maxActiveSeconds=7200))
    trace = req(prefix + 'api/agent/runs/' + journal['compose'] + '/trace')
    state = req(prefix + 'api/state')
    assert len(state['deck']['slides']) == 4
    if args.phase == 'after':
        assert trace['polish'].get('contextVersion') == 2, 'Running workbench has not loaded the new implementation.'
        assert all(p.get('blueprint') for p in trace['design']['pages']), 'Structured blueprints were not produced.'
        assert any(v['status']=='found' for reads in trace['polish'].get('sourceLookups',{}).values() for v in reads), 'No original-passage lookup was exercised.'
    (folder / (args.phase + '-trace.json')).write_text(json.dumps(trace, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    journal.update(finishedAt=journal.get('finishedAt',time.time()), result=result.get('result'), buildId=result.get('result', {}).get('buildId'),
                   actualPages=len(state['deck']['slides']), composeUsage=trace.get('usage'), complete=True)
    save()
    print(json.dumps(dict(phase=args.phase, complete=True, projectUrl=origin+prefix, runId=journal['compose'], buildId=journal['buildId']), ensure_ascii=False), flush=True)
    if args.refine:
        assert args.phase=='after', 'The supplemental edit belongs to the optimized project.'
        parent=req(prefix+'api/agent/runs/'+journal['compose'])
        child=action('refine','agent/runs/'+journal['compose']+'/followups',dict(
            revision=parent['revision'],projectToken=req(prefix+'api/state')['token'],mode='improve',output='pptx_pdf',
            instruction='仅修改P03：将页脚来源和合成案例说明的字号适度增大、提高对比度，保留完整来源名称、段落定位、事实与限定。其他页面及讲稿保持。使用现有设计源做指定页修改，实际PowerPoint导图、仅复查目标页并导出同版PPTX/PDF。依据原文回查收据说明已确认的来源，不重复声称文件名未知；这不等于独立事实或人工视觉验收。',
            maxTurns=8,maxModelRequests=20,maxActiveSeconds=3600))
        child_trace=req(prefix+'api/agent/runs/'+journal['refine']+'/trace')
        (folder/'after-refine-trace.json').write_text(json.dumps(child_trace,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        journal['refinement']=dict(result=child.get('result'),usage=child_trace.get('usage'),complete=True)
        save()
        print(json.dumps(dict(supplement='P03-only edit',runId=journal['refine'],status=child['status']),ensure_ascii=False),flush=True)


if __name__ == '__main__':
    main()
