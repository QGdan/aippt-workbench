"""Preview one-page validation; --run explicitly uses the workbench memory connection."""
import argparse
import uuid
import json
import time
import urllib.request
import urllib.parse
import sys
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from hashlib import sha256

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app/src'))
from pptflow.agent.routes import presentations
from pptflow.runtime import write_json, read_json
from pptflow.planning.draft import source_fingerprint
from pptflow.planning.draft_models import OutlineSnapshot


def digest(value):
    if isinstance(value, bytes):
        return sha256(value).hexdigest()
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def create_goal(args):
    goal = '严格按照当前保存的大纲和所选路线制作一页 PPT。保留标题、事实限定和讲稿。自动模式按内容配色与自由构图，手选原版时按适配声明制作。使用所附来源素材，交付可编辑 PPTX 和实际页图。'
    if getattr(args,'route',None):
        goal=goal.replace('自动模式按内容配色与自由构图，手选原版时按适配声明制作',
                          '保留蓝金原生背景，使用透明 SVG 自由排版前景' if args.route=='hybrid' else '使用独立 SVG 自由构图')
    if args.goal_file:
        goal = Path(args.goal_file).read_text(encoding='utf-8')
    art='、不额外生图'
    if getattr(args,'design_assets',False):
        goal=goal.replace('使用透明 SVG 自由排版前景','自由组织可编辑前景') if not args.goal_file else goal
        art='。根据实际内容自主选择和组合可编辑数据图表或表格、原生组合组件、图片和关键数字。允许按需生成独立分层素材，场景仅为示意，须可见说明，不能冒充事实。比较真实整页预览后选择首稿，核对数据、职责及限定语'
    if getattr(args,'layered_cover',False):
        if (args.slide,args.fixture,args.route,args.template)!=('P01','appointments-demo','hybrid','blue-gold-sail'):
            raise ValueError('分层封面实验只适用于青岚 P01 蓝金混合路线')
        art='。设计封面，自主选择符合大纲的主视觉与前景细节，授权生成完整 hero 场景（人物和地面不可拆），确有必要时再生成独立 accent。根据真实整页预览比较并选择构图，保留原生底图与可编辑文字'
    return goal + ' 本次仅验证一页，不扩为整稿'+art+'；首稿发布后停止修改，不做定向修复、重新发布或自动重试；不得重发未知结果的付费请求，无法完成时报告原因。'

def create_request(args, workflow):
    goal=create_goal(args)
    policy=getattr(args,'title_policy','verbatim')
    if workflow in presentations(33) and not args.goal_file:
        goal=goal.replace('保留标题、事实限定和讲稿。',('允许按原意提炼标题，保留事实限定和讲稿。' if policy=='semantic' else '逐字保留原标题、事实限定和讲稿。'))
    return dict(goal=goal, **({'titlePolicy':policy} if policy!='verbatim' else {}), driver='codex', route=getattr(args,'route',None) or ('template-fill' if args.template != 'auto' else 'auto'), mode='create', automatic=True,
        firstDraftOnly=True, workflowRef=workflow, templateId=args.template, outlineRevision=1, output='pptx')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture', choices=('appointments-demo', 'earth-photo'), default='appointments-demo')
    p.add_argument('--title-policy',choices=('verbatim','semantic'),default='verbatim')
    p.add_argument('--route',choices=('svg-native','hybrid'))
    p.add_argument('--template', default='auto')
    p.add_argument('--workflow', help='Explicit workflow override; otherwise use the running workbench default')
    p.add_argument('--goal-file')
    p.add_argument('--split-chapters',action='store_true',help='For the authorized two-page photo study only: request separate contiguous chapter work orders')
    p.add_argument('--photo-pair',action='store_true',help='Explicitly authorized two-page photo study only; never the default')
    p.add_argument('--photo-subject', action='store_true',help='Use the selected fixture’s manually marked visual-brief.json region for this photo page')
    p.add_argument('--review-slides', nargs='+')
    p.add_argument('--phase', choices=('create', 'refine'), default='create')
    p.add_argument('--resume', action='store_true', help='Deprecated; saved runs are inspected but never resumed')
    p.add_argument('--directory', default='experiments/single-page')
    assets=p.add_mutually_exclusive_group()
    assets.add_argument('--layered-cover',action='store_true')
    assets.add_argument('--design-assets',action='store_true',help='Authorize optional layered illustration for the selected page')
    p.add_argument('--slide', default='P03')
    p.add_argument('--readback', action='store_true', help='Only inspect an existing matching task, without submitting')
    p.add_argument('--run', action='store_true', help='Start an authorized paid-model single-page validation; omitted means preview only')
    args = p.parse_args()
    if args.resume:
        p.error('--resume 已停用，不自动续跑或重发')
    if args.phase == 'refine' and (not args.goal_file or not args.review_slides):
        p.error('refine needs --goal-file and --review-slides')
    if args.review_slides and len(args.review_slides) != 1:
        p.error('研发验证仅允许一页，不运行整稿压测')

    root = Path(__file__).resolve().parents[1]
    fixture = root / 'workflow/fixtures' / args.fixture
    case = read_json(fixture / 'case.json')
    selected = next((v for v in case['outline']['pages'] if v['slideId'] == args.slide), None)
    if selected is None:
        p.error('Unknown fixture slide; choose an existing slideId')

    def req(path, body=None, headers=None):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode() if body is not None else None
        request = urllib.request.Request('http://127.0.0.1:8080' + path, data=data,
            headers={'X-Pptflow': 'workbench', 'Content-Type': 'application/json', **(headers or {})})
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)

    folder = root / args.directory
    file = folder / 'journal.json'
    journal = read_json(file) if file.is_file() else dict(credentialFilesRead=False)
    workflow = args.workflow
    workflow_source = 'explicit'
    if not workflow:
        try:
            workflow = req('/api/state')['workflowRef']
            workflow_source = '8080 /api/state'
        except (OSError, ValueError, KeyError):
            if args.run:
                raise
            workflow = read_json(root / 'workflow/development-workflow.json')['defaultWorkflow']
            workflow_source = 'local fallback'
    if args.split_chapters and (not args.photo_pair or workflow not in presentations(78)):
        p.error('分章验证仅用于明确授权的双页试验和 @78 起的主管工作流')
    if args.photo_pair and (args.fixture!='earth-photo' or args.slide!='P01' or args.phase!='create' or args.goal_file or
            args.photo_subject or args.design_assets or args.layered_cover or args.route or workflow not in presentations(75)):
        p.error('双页仅限 @75 起的 earth-photo P01 原版新建任务，不允许附加生图或改稿。')
    sources = [s for s in case['sources'] if s['sourceId'] in selected['sourceIds']]
    content = deepcopy(case['outline'])
    content['pages'] = [selected]
    if len(case['outline']['pages']) > 1:
        content['title'] += ' · 单页验证'
        content['narrative'] = '仅验证当前一页的内容、版式和编辑性，不生成整套演示。'
    if args.photo_pair:
        study=read_json(fixture/'photo-pair.json')
        content.update({k:study[k] for k in ('title','narrative','pages')})
        content['brief'].update(audience='初次观察太空地球照片的中学生',purpose='依据同一张历史照片，先认出地球与非洲，再分辨云带和南极冰盖。')
    if args.phase == 'create':
        request_body = create_request(args, workflow)
        if args.photo_pair:
            request_body['goal']='按已保存大纲制作两页连续的图片导读，第一张展示全貌，第二张放大同一照片的南部。以图为证，使用简洁自然的中文标题和位置线索。保留原有讲稿，署名、活动状态和说明仅在备注。仅用已上传的照片和原生版式，交付可编辑 PPTX 和实际页图。不生图，不扩页；只发布一次，检查后结束，不返修、不重发。'
            if args.split_chapters:
                request_body['goal']+=' 本次检验跨章一致性：请主管分别为 P01 与 P02 各派一个章节工作单，两个章节共用同一视觉规范，不增加页面。'
            request_body['output']='pptx_pdf'
        request_body['brief'] = content['brief']
        if workflow in presentations(25) and not args.goal_file and workflow not in presentations(33):
            request_body['goal'] = request_body['goal'].replace('自动模式按内容配色与自由构图','自动模式按大纲优先复用原版，保留事实含义，可按版式提炼短标题')
    else:
        request_body = dict(goal=Path(args.goal_file).read_text(encoding='utf-8'), driver='codex',
            mode='improve', workflowRef=workflow, reviewSlides=args.review_slides, output='pptx_pdf')
    from pptflow.agent.goal import GoalRequest
    GoalRequest.model_validate(request_body)
    target = dict(fixture=args.fixture, slideId=args.slide, phase=args.phase, request=request_body,
                  outlineHash=digest(content), sources=sources)
    if args.photo_pair:
        target['photoSubjects']=study['subjects']
    if args.photo_subject:
        visual=read_json(fixture/'visual-brief.json')
        source=next((s for s in sources if s['sourceId']==visual['imageSource']),None)
        if not source or args.slide!=visual['slideId'] or args.route or workflow not in presentations(74):
            p.error('需要 @74 起已选大纲页对应的照片来源和原版路线')
        target['photoSubject']=dict(sourceId=source['sourceId'],sha256=source['sha256'],subjectBox=visual['subjectBox'])
    request_hash = digest(target)
    cached = args.phase in journal
    blocked = bool(journal.get('pendingRequest'))
    mismatch = bool(file.is_file() and (journal.get('identity') != dict(fixture=args.fixture, slideId=args.slide)
        or (cached or args.phase in journal.get('phaseTargets', {})) and
        journal.get('phaseFingerprints', {}).get(args.phase) != request_hash))
    if args.readback and (args.run or not cached):
        p.error('--readback 只读已有任务，不能与 --run 同用')
    def frozen_version(run_id):
        project_id = journal['url'].strip('/').split('/')[-1]
        receipt = root / 'aippt-projects' / project_id / 'agent-runs' / run_id / 'request.json'
        if not receipt.is_file():
            return None
        saved = read_json(receipt)
        return dict(productVersion=saved.get('productVersion'),
                    contextContractVersion=saved.get('contextContractVersion'),
                    firstDraftStyleRevision=(saved.get('firstDraftStyle') or {}).get('revision'))

    if not args.run and not args.readback:
        print(json.dumps(dict(status='preview_only', fixture=args.fixture, slideId=args.slide, pageCount=len(content['pages']),
            template=args.template, workflow=workflow, workflowSource=workflow_source, modelCalls=0,photoSubject=target.get('photoSubjects',target.get('photoSubject')),
            savedRun=journal.get(args.phase), savedVersion=frozen_version(journal[args.phase]) if cached and journal.get('url') else None,
            request=request_body, files=[s['file'] for s in sources],
            operation='unknown' if blocked else 'mismatch' if mismatch else 'readback' if cached else 'submit',
            uploads=0, businessProjectsCreated=0), ensure_ascii=False))
        return
    if blocked:
        p.error('上次提交结果未知，请先按 journal 中的请求 ID 查明结果，禁止重发')
    if mismatch:
        p.error('旧记录与所选输入或请求不一致，需要独立的 --directory')
    if args.phase == 'refine' and not journal.get('createBuildId'):
        p.error('refine 需要已有首稿构建')
    settings = req('/api/settings')
    if not cached and not settings['mainModel']['ready']:
        p.error('请先在工作台连接主模型')
    models = {k: settings[k]['model'] for k in ('mainModel', 'imageModel')}
    folder.mkdir(parents=True, exist_ok=True)
    if not file.is_file():
        journal.update(identity=dict(fixture=args.fixture, slideId=args.slide),
            fixture=args.fixture, slideId=args.slide, workflow=workflow, template=args.template, models=models)
    journal.setdefault('phaseTargets', {})[args.phase] = target
    journal.setdefault('phaseFingerprints', {})[args.phase] = request_hash
    write_json(file, journal)

    if cached and not journal.get('url'):
        p.error('缺少原任务项目地址，停止回读')
    if 'url' not in journal:
        project_request_id = uuid.uuid4().hex
        journal['pendingRequest'] = dict(name='new-project', requestId=project_request_id, fingerprint=digest(args.slide))
        write_json(file, journal)
        journal['url'] = req('/api/new-project', {'title': '双页首稿 · '+content['title'] if args.photo_pair else '单页首稿 · ' + selected['title'][:80]}, {'X-Request-ID': project_request_id})['url']
        journal.pop('pendingRequest', None)
        journal['projectRequestId'] = project_request_id
        journal['models'] = models
        write_json(file, journal)
    prefix = journal['url']
    project = root / 'aippt-projects' / prefix.strip('/').split('/')[-1]

    def action(name, route, body, headers=None):
        key = name + 'RequestFingerprint'
        body_fingerprint = digest(body)
        if journal.get('phaseFingerprints', {}).get(args.phase) != request_hash:
            p.error('请求目标已变化；请显式选择新的 --directory')
        if name in journal:
            if journal.get(key) != body_fingerprint:
                p.error(f'{name} 缓存请求参数不匹配；请显式选择新的 --directory')
        elif journal.get('pendingRequest'):
            p.error('上次请求结果未知，禁止重发；请核对任务并显式选择新的 --directory')
        else:
            request_id = uuid.uuid4().hex
            journal['pendingRequest'] = dict(name=name, fingerprint=body_fingerprint, requestId=request_id)
            write_json(file, journal)
            run_id = req(prefix + 'api/' + route, body,
                {'X-Project-Token': req(prefix + 'api/state')['token'], 'X-Request-ID': request_id, **(headers or {})})['id']
            journal[name + 'RequestId'] = request_id
            journal[name] = run_id
            journal[key] = body_fingerprint
            journal.pop('pendingRequest', None)
            write_json(file, journal)
        path = prefix + 'api/agent/runs/' + journal[name]
        previous = None
        while True:
            job = req(path)
            marker = (job['status'], job.get('stage'), job.get('message'))
            if marker != previous:
                print(json.dumps(dict(action=name, status=marker[0], stage=marker[1], message=marker[2]), ensure_ascii=False), flush=True)
                previous = marker
            if job['status'] != 'running':
                break
            time.sleep(3)
        write_json(folder / (name + '-task.json'), job)
        if route != 'agent' and job['status'] != 'completed':
            p.error(f'{name} 结束状态为 {job["status"]}；任务已保存，不会自动重试')
        return job

    if args.phase == 'create' and not cached:
        for source in sources:
            data = (fixture / source['file']).read_bytes()
            if sha256(data).hexdigest() != source['sha256']:
                p.error(f'fixture hash mismatch: {source["sourceId"]}')
            action('upload_' + source['sourceId'], 'upload', data, {
                'Content-Type': 'application/octet-stream', 'X-Filename': urllib.parse.quote(source['file']),
                'X-Source-ID': source['sourceId'], 'X-Source-Origin': urllib.parse.quote(source['origin'])})
            assert any(v['sourceId'] == source['sourceId'] and
                sha256((project / v['path']).read_bytes()).hexdigest() == source['sha256']
                for v in read_json(project / 'project.json')['sources'])
        if not journal.get('outlineSeeded'):
            marks={}
            if args.photo_pair or args.photo_subject:
                mark=next(s for s in sources if s['sourceId']=='earthphoto') if args.photo_pair else target['photoSubject']
                assets=[a for a in read_json(project/'project.json')['assetManifest']['assets']
                        if a.get('sourceId')==mark['sourceId'] and a.get('sha256')==mark['sha256']]
                if len(assets)!=1:p.error('无法唯一核对上传照片，未提交')
                regions=target['photoSubjects'] if args.photo_pair else {args.slide:dict(subjectBox=mark['subjectBox'])}
                marks={sid:dict(assetId=assets[0]['assetId'],sha256=mark['sha256'],**region) for sid,region in regions.items()}
            outline = OutlineSnapshot(revision=1,photoSubjects=marks,
                sourceFingerprint=source_fingerprint(read_json(project / 'project.json')),
                outline=content, updatedAt=datetime.now(timezone.utc).isoformat(),
                runId='reused-business-input', skills=['ppt-content-plan@4' if workflow in presentations(77) else 'ppt-content-plan@3' if workflow in presentations(76) else 'ppt-content-plan@2' if workflow in presentations(24) else 'ppt-content-plan@1']).model_dump(mode='json')
            write_json(project / 'outlines/current.json', outline)
            write_json(folder / 'outline.json', outline)
            journal.update(outlineSeeded=True)
            write_json(file, journal)
        outline = read_json(project / 'outlines/current.json')
        if outline['revision'] != request_body['outlineRevision'] or digest(outline) != digest(read_json(folder / 'outline.json')):
            p.error('大纲已变化，停止提交')
    job = action(args.phase, 'agent', request_body)

    path = prefix + 'api/agent/runs/' + job['id']
    trace = req(path + '/trace')
    write_json(folder / (args.phase + '-trace.json'), trace)
    result = job.get('result') or {}
    build_id = result.get('buildId')
    version = frozen_version(job['id'])
    journal[args.phase + 'Version'] = version
    journal[args.phase + 'Status'] = job['status']
    journal[args.phase + 'ResultStatus'] = result.get('status')
    journal[args.phase + 'BuildId'] = build_id
    journal[args.phase + 'Complete'] = job['status'] == 'completed' and bool(build_id)
    journal['currentRun'] = job['id']
    if args.phase == 'create':
        receipt = project / 'ai-runs' / job['id'] / 'first-draft.json'
        first = read_json(receipt) if receipt.is_file() else {}
        publications = [a.get('buildId') for a in trace.get('actions', [])
                        if a.get('tool') == 'ppt_publish' and a.get('status') == 'completed']
        journal.update(firstBuildId=first.get('buildId'), publications=publications,
            firstDraftVerified=bool(build_id and first.get('runId') == job['id']
                and first.get('buildId') == build_id == trace.get('buildId')
                and publications == [build_id] and (trace.get('executionRoute') or {}).get('automaticModelRepairs') is False
                and first.get('pptx', {}).get('sha256')
                and first['pptx']['sha256'] == (result.get('quality') or {}).get('pptxSha256')
                and (project / 'builds' / build_id / 'deck.pptx').is_file()
                and sha256((project / 'builds' / build_id / 'deck.pptx').read_bytes()).hexdigest() == first['pptx']['sha256']))
    write_json(file, journal)
    if not build_id or job['status'] not in ('completed', 'attention'):
        p.error(f'任务状态 {job["status"]}，结果已保存，不自动重试')
    if args.phase == 'create' and not journal['firstDraftVerified']:
        p.error('首稿与发布记录无法核对，已保留真实结果')
    diagnostics={}
    art=((trace.get('artDirection') or {}).get('pages') or {}).get(args.slide) or {}
    if args.phase=='create' and len(content['pages'])==1 and art.get('kind')=='mechanism':
        # Research signal only. Do not change the publication, quality verdict or retry policy.
        from process_geometry import inspect_build
        report=inspect_build(project/'builds'/build_id,args.slide)
        write_json(folder/'create-process-geometry.json',report)
        diagnostics['processGeometry']=dict(arrowPaths=report['arrowPaths'],
            unmatchedTips=[tip['shapeId'] for tip in report['unmatchedTips']],
            textIntersections=len(report['textIntersections']),unsupportedArrowIds=report['unsupportedArrowIds'])
    print(json.dumps(dict(phase=args.phase, operation='readback' if cached else 'submit', status=job['status'], buildId=build_id,
        savedVersion=version, resultStatus=result.get('status'), quality=(result.get('quality') or {}).get('status'),
        firstDraftVerified=journal.get('firstDraftVerified'), runId=job['id'],
        requests=trace.get('usage', {}).get('requests'), usage=trace.get('usage', {}).get('returnedUsage'),
        activeSeconds=trace.get('activeSeconds'),**diagnostics), ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()

