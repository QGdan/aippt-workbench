"""Optional, evidence-bound draft checks; never publish a formal audit."""
from pathlib import Path
from typing import Literal
import zipfile
import re

from lxml import etree as E
from pydantic import Field

from ..contracts import Model, contained, load_project
from ..audit import inspect_structure, inspect_office
from ..compiler import find_build
from ..layouts import LayoutCatalog, check_capacity
from ..runtime import read_json, sha256


class QualityIssue(Model):
    code: str
    detector: Literal['layout_capacity','build_structure','office']
    severity: Literal['error','warning'] = 'error'
    message: str
    slideId: str | None = None
    elementId: str | None = None
    suggestedAction: Literal['revise_slide','build_preview','render_office']


class QualityCheck(Model):
    name: str
    status: Literal['passed','failed','not_run']
    message: str


class QualityReport(Model):
    schemaVersion: Literal[1] = 1
    projectToken: str = Field(pattern=r'^[0-9a-f]{64}$')
    revision: int
    buildId: str | None = None
    pptxSha256: str | None = None
    status: Literal['passed','needs_attention']
    checks: list[QualityCheck]
    issues: list[QualityIssue]
    package: dict | None = None


def inspect_build(project, catalog=None, *, build_id=None, use_snapshot=False):
    root = Path(project).resolve()
    # A published batch describes the immutable build, even after changes to the draft.
    spec_path = (find_build(root,build_id) if use_snapshot else root)/'project.json'
    spec = read_json(spec_path) if use_snapshot else load_project(root).model_dump(mode='json')
    report = dict(projectToken=sha256(spec_path),revision=spec['deck']['revision'],
                  status='passed',checks=[],issues=[])
    def issue(code,detector,message,action,**where):
        report['issues'].append(dict(code=code,detector=detector,message=message,suggestedAction=action,**where))
    def check(name,status,message):
        report['checks'].append(dict(name=name,status=status,message=message))

    layout = LayoutCatalog.model_validate(catalog) if catalog else None
    if layout and spec['deck']['themeRef']==layout.themeRef and spec['deck']['canvas']==layout.canvas.model_dump(mode='json'):
        datasets = {d['datasetId']:d for d in spec['datasets']}
        checked = 0
        for slide in spec['deck']['slides']:
            template = layout.layouts.get(slide.get('layoutId'))
            if not template: continue
            for element in slide['elements']:
                slot = template.slots.get(element['id'])
                if not slot: continue
                checked += 1
                value = {**element,'text':slide['headline']} if element.get('textFrom') else element
                try: check_capacity(value,slot,datasets,slide['slideId']+'/'+element['id'])
                except ValueError as exc:
                    issue('layout_capacity','layout_capacity',str(exc),'revise_slide',slideId=slide['slideId'],elementId=element['id'])
        check('layout_capacity',('failed' if report['issues'] else 'passed') if checked else 'not_run',
              f'已检查 {checked} 个匹配布局槽位的声明容量；未匹配对象和实际文字测量不在此项范围。')
    else: check('layout_capacity','not_run','没有与当前主题和画布匹配的布局目录。')

    if not read_json(root/'manifest.json')['builds']:
        issue('build_missing','build_structure','当前项目还没有生成 PPTX。','build_preview')
        check('build_structure','not_run','先生成当前文稿，再检查文件结构。')
    else:
        dest = find_build(root,build_id); report['buildId']=dest.name
        frozen_spec = None
        try:
            frozen_spec = read_json(dest/'project.json')
            frozen,_,package=inspect_structure(dest)
            report.update(package=package,pptxSha256=sha256(dest/'deck.pptx'))
            if frozen != spec:
                issue('build_stale','build_structure','最近构建对应较早文稿，请重新编译当前版本。','build_preview')
                check('build_structure','failed','文件结构有效，但构建不是当前文稿。')
            else: check('build_structure','passed','冻结输入、资源、PPTX 包、对象映射与内嵌数据一致。')
        except (ValueError,OSError,KeyError,IndexError,TypeError,zipfile.BadZipFile,E.XMLSyntaxError) as exc:
            location = re.search(r'ppt/slides/slide(\d+)\.xml(?:/([^:]+))?',str(exc))
            where = {}
            pages = (frozen_spec or spec).get('deck',{}).get('slides',[])
            if location and 0 < int(location[1]) <= len(pages):
                where['slideId']=pages[int(location[1])-1]['slideId']
                if location[2]: where['elementId']=location[2]
            issue('build_integrity','build_structure',str(exc),'build_preview',**where)
            check('build_structure','failed','文件结构检查未通过；修复构建后重新检查。')
    for name,message in [('office','未在本次检查运行 Office 导图或边界测量。'),
                         ('visual','未执行视觉模型或人工视觉审核。'),('facts','未对自然语言事实作独立核实。')]:
        check(name,'not_run',message)
    report['status']='needs_attention' if report['issues'] else 'passed'
    return QualityReport.model_validate(report).model_dump(mode='json',exclude_none=True)


def inspect_export(project,build_id,catalog=None,*,office_report=None):
    root=Path(project).resolve();dest=find_build(root,build_id)
    report=inspect_build(root,catalog,build_id=build_id,use_snapshot=office_report is not None)
    report['checks']=[c for c in report['checks'] if c['name']!='office']
    try:
        result_path=contained(dest,office_report) if office_report is not None else None
        _,office,overflow=inspect_office(dest,result_path)
        spec=read_json(dest/'project.json')
        for text in overflow:
            number=text['slide'];page=spec['deck']['slides'][number-1]
            element=text['name'].split('/cell-',1)[0]
            warning=minor_unwrapped_overrun(text,spec['deck']['canvas'])
            report['issues'].append(dict(code='office_tight_text_frame' if warning else 'office_text_overflow',detector='office',severity='warning' if warning else 'error',
                slideId=page['slideId'],elementId=element,message=f"{page['slideId']}/{text['name']}: "+('不换行文字略超文本框，仍在画布内；请结合实际页图检查相邻对象。' if warning else 'Office 实际文字超出边界'),
                suggestedAction='revise_slide'))
        report['checks'].append(dict(name='office',status='failed' if any(i['severity']=='error' for i in report['issues'] if i['detector']=='office') else 'passed',
            message='已核对实际 PDF、逐页 PNG、来源哈希和 Office 文字边界；轻微不换行框宽偏差保留为提示。'+
                ('独立副本编辑、保存与重开核对 '+str(len(office['edits']))+' 项通过。' if office.get('edits') and all(e.get('passed') for e in office['edits']) else '未取得全部通过的编辑回查证据。')))
    except (ValueError,OSError,KeyError,IndexError,TypeError) as exc:
        report['checks'].append(dict(name='office',status='failed',message='Office 导出证据核对未通过。'))
        report['issues'].append(dict(code='office_integrity',detector='office',severity='error',message=str(exc),suggestedAction='render_office'))
    report['status']='needs_attention' if any(i.get('severity','error')=='error' for i in report['issues']) else 'passed'
    return QualityReport.model_validate(report).model_dump(mode='json',exclude_none=True)


def minor_unwrapped_overrun(text,canvas):
    """COM frame width is not a clipping boundary for nonwrapping text.

    Keep small width differences as observations when COM confirms one rendered
    line (or wrapping is disabled). Never waive table cells, multiline wrapping,
    significant overruns, vertical overflow or off-canvas drawing.
    """
    single_line=text.get('wordWrap')==0 or (text.get('wordWrap')==-1 and text.get('lineCount')==1)
    if not single_line or text.get('coordinateSpace')!='slide':return False
    x,y,w,h=text['frame'];bx,by,bw,bh=text['bound']
    tolerance=min(6.0,float(text.get('fontSize',0))*0.5)
    return (0<=bx and 0<=by and bx+bw<=canvas['widthPt'] and by+bh<=canvas['heightPt']
        and bx>=x-tolerance and bx+bw<=x+w+tolerance and by>=y-2 and by+bh<=y+h+2)
