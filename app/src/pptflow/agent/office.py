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
            report,_,_=inspect_office(dest)
        except (ValueError,OSError,KeyError,IndexError,TypeError):
            render_project(ctx.root,ctx.metadata['config'],built['buildId'])
            office_action='rendered'
            report,_,_=inspect_office(dest)
        return dict(status='exported',buildId=built['buildId'],projectToken=built['projectToken'],
            officeReport=str(report.relative_to(dest)),officeAction=office_action)
    exported=ctx.step('office','PowerPoint 导出 PDF 与页图',render,lambda r:export_files(ctx.root,r))
    report_file=ctx.folder/'export/quality.json'
    def inspect():
        quality=check_presentation(ctx.root,ctx.metadata['layouts'],build_id=built['buildId'])
        write_json(report_file,quality)
        return quality
    quality=ctx.step('office-check','核对 Office 导出与文字边界',inspect,lambda r:[report_file])
    return {**exported,'quality':quality,'message':'PDF 与页图已生成；'+('检查通过' if quality['status']=='passed' else '存在需要处理的问题')}
