"""Current-build Office export through the shared task and desktop-session locks."""
from pathlib import Path

from ..audit import inspect_office
from ..compiler import find_build, render_project
from ..contracts import contained
from ..runtime import read_json, sha256, write_json
from ..checks import check_presentation


def export_files(root,result):
    dest=find_build(root,result['buildId'])
    report=contained(dest,result['officeReport'])
    return [dest/'deck.pptx',dest/'preview/index.html',report,
            *[contained(report.parent,a['file']) for a in read_json(report)['artifacts']]]


def record_first_draft(ctx,dest,exported):
    if ctx.request.mode=='create' and ctx.name.startswith('codex:publish-'):
        from .usage import current_run,usage_summary
        import json,time
        from hashlib import sha256 as hash_bytes
        first=ctx.folder.parent/'first-draft.json'
        report=contained(dest,exported['officeReport']);data=read_json(report)
        scope=current_run.get()
        skills=ctx.metadata.get('skillBundle',{}).get('skills',[])
        from datetime import datetime,timezone
        receipt=dict(createdAt=datetime.now(timezone.utc).isoformat(),runId=ctx.job['id'],buildId=dest.name,pptx=dict(path=str((dest/'deck.pptx').relative_to(ctx.root)),sha256=sha256(dest/'deck.pptx')),
            officeReport=str(report.relative_to(ctx.root)),artifacts=[dict(path=str((report.parent/a['file']).relative_to(ctx.root)),sha256=a['sha256']) for a in data['artifacts']],
            workflow=ctx.metadata.get('skillBundle',{}).get('workflow',{}).get('revision'),
            skills=[dict(ref=f"{s['skillId']}@{s['revision']}",sha256=hash_bytes(s['instructions'].encode('utf8')).hexdigest()) for s in skills],
            templates=[dict(id=p.get('id'),revision=p.get('revision')) for p in ctx.metadata.get('templatePackages',[])],
            usage=usage_summary(scope.store,scope.run_id) if scope else None,
            activeSeconds=round(scope.elapsed+time.monotonic()-scope.started,3) if scope else None)
        if ctx.metadata.get('inheritedDraftPreflight'):receipt['kind']='inherited-draft-preflight'
        try:
            with first.open('x',encoding='utf8') as out:json.dump(receipt,out,ensure_ascii=False,indent=2)
        except FileExistsError:pass


def render_office(ctx,action):
    def prepare():
        builds=read_json(ctx.root/'manifest.json')['builds']
        if builds:
            dest=find_build(ctx.root)
            manifest=read_json(dest/'build.json')
            if manifest['status'] in ('built','rendered','audited') and read_json(dest/'project.json')==ctx.spec and sha256(dest/'deck.pptx')==manifest['outputSha256']:
                return dict(buildId=dest.name,file=str(dest/'deck.pptx'),projectToken=sha256(ctx.root/'project.json'))
        return {**ctx.bench.build_task(ctx.job,ctx.name+':export-build',ctx.metadata['config']),
                'projectToken':sha256(ctx.root/'project.json')}
    built=ctx.step('export-build','准备当前文稿导出',prepare,lambda r:[Path(r['file'])])
    dest=find_build(ctx.root,built['buildId'])
    ctx.step('export-preview','准备网页预览',lambda:ctx.bench.preview_task(built['buildId'],ctx.metadata['config']),
        lambda r:[dest/'preview/index.html'])
    def render():
        office_action='reused'
        try:
            report,office,_=inspect_office(dest)
            if ctx.metadata.get('skillBundle',{}).get('workflow',{}).get('revision') in (28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50,51,52,53,54,55,56,57,58,59,60,61,62,63,64) and not office.get('groupTextMeasured'):
                raise ValueError('当前导出未测量组内文字')
        except (ValueError,OSError,KeyError,IndexError,TypeError):
            grouped=ctx.metadata.get('skillBundle',{}).get('workflow',{}).get('revision') in (28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50,51,52,53,54,55,56,57,58,59,60,61,62,63,64)
            render_project(ctx.root,ctx.metadata['config'],built['buildId'],**({'measure_groups':True} if grouped else {}))
            office_action='rendered'
            report,_,_=inspect_office(dest)
        return dict(status='exported',buildId=built['buildId'],projectToken=built['projectToken'],
            officeReport=str(report.relative_to(dest)),officeAction=office_action)
    exported=ctx.step('office','PowerPoint 导出 PDF 与页图',render,lambda r:export_files(ctx.root,r))
    record_first_draft(ctx,dest,exported)
    report_file=ctx.folder/'export/quality.json'
    def inspect():
        # Receipt-bound workflows check this export step, never a later render of its build.
        revision=ctx.metadata.get('skillBundle',{}).get('workflow',{}).get('revision')
        binding={'office_report':exported['officeReport']} if revision in (21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50,51,52,53,54,55,56,57,58,59,60,61,62,63,64) else {}
        quality=check_presentation(ctx.root,ctx.metadata['layouts'],build_id=built['buildId'],**binding)
        write_json(report_file,quality)
        return quality
    quality=ctx.step('office-check','核对 Office 导出与文字边界',inspect,lambda r:[report_file])
    return {**exported,'quality':quality,'message':'PDF 与页图已生成；'+('检查通过' if quality['status']=='passed' else '存在需要处理的问题')}
