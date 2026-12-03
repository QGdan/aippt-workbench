"""Reusable, model-free presentation checks. Never edit or launch Office."""
import json
import re
from zipfile import ZipFile
from lxml import etree as E
import subprocess
import sys
from pathlib import Path

from .compiler import find_build
from .runtime import APP, read_json, sha256


def check_presentation(project, catalog=None, *, build_id=None, upstream=False):
    """Reuse package/data checks and any existing hash-bound Office evidence."""
    from .agent.quality import inspect_build, inspect_export
    root=Path(project).resolve()
    builds=read_json(root/'manifest.json')['builds']
    if not builds:
        return {**inspect_build(root,catalog,build_id=build_id),'modelRequests':0}
    build=find_build(root,build_id)
    rendered='render' in read_json(build/'build.json').get('files',{})
    report=inspect_export(root,build.name,catalog) if rendered else inspect_build(root,catalog,build_id=build.name)
    if report.get('pptxSha256'):
        pages=read_json(build/'project.json')['deck']['slides']
        report['nativeContent']=native_content(build/'deck.pptx',pages)
    if upstream:
        report['upstreamDelivery']=upstream_delivery_check(build/'deck.pptx')
        check=report['upstreamDelivery']
        report['checks'].append(dict(name='upstream_delivery',status='failed' if check['status']=='failed' else 'passed',
            message='复用固定版本PPT-master检查包关系、媒体、字体和播放属性；建议不自动触发页面重绘。'))
        for issue in check['errors']:
            report['issues'].append(dict(code='upstream_'+issue['code'],detector='build_structure',severity='error',
                message=issue['message'],suggestedAction='build_preview'))
        if check['status']=='failed':report['status']='needs_attention'
    report['checks'].append(dict(name='editing_roundtrip',status='not_run',
        message='只读检查不等于编辑保存；需要时复用 render --edit-probe 在副本实测。'))
    report['modelRequests']=0
    return report


def upstream_delivery_check(pptx):
    """Call the already vendored checker; retain its errors and advisory distinction."""
    command=[sys.executable,'-B','-X','utf8',str(APP/'vendor/ppt-master/scripts/pptx_delivery_check.py'),str(pptx)]
    result=subprocess.run(command,capture_output=True,encoding='utf-8',errors='replace',timeout=120)
    if result.returncode not in (0,1):raise ValueError('PPT-master delivery check failed: '+result.stderr[-1000:])
    value=json.loads(result.stdout)
    return dict(engine='PPT-master pinned vendor',pptxSha256=sha256(pptx),status=value['status'],
        errors=value['errors'],advisories=value['advisories'])


def native_content(pptx,pages):
    """Inventory native objects and compare expected notes; no editing claim."""
    result=dict(status='unverified',pages=[],editingRoundtrip='not_exercised')
    if Path(pptx).is_file():
        ns={'p':'http://schemas.openxmlformats.org/presentationml/2006/main','a':'http://schemas.openxmlformats.org/drawingml/2006/main',
            'c':'http://schemas.openxmlformats.org/drawingml/2006/chart'}
        try:
            with ZipFile(pptx) as package:
                rows=[]
                for number,page in enumerate(pages,1):
                    slide=E.fromstring(package.read(f'ppt/slides/slide{number}.xml'))
                    note=E.fromstring(package.read(f'ppt/notesSlides/notesSlide{number}.xml'))
                    text=''.join(note.xpath('//p:sp[p:nvSpPr/p:nvPr/p:ph[@type="body"]]//a:t/text()',namespaces=ns))
                    normalize=lambda value:re.sub(r'\s+','',value)
                    rows.append(dict(slideId=page['slideId'],notesCharacters=len(text),
                        notesMatchOutline=normalize(page.get('notes','')) in normalize(text),
                        nativeTextObjects=len(slide.findall('.//p:sp/p:txBody',ns)),charts=len(slide.findall('.//c:chart',ns)),
                        tables=len(slide.findall('.//a:tbl',ns)),pictures=len(slide.findall('.//p:pic',ns)),
                        groups=len(slide.findall('.//p:grpSp',ns)),nativePaths=len(slide.findall('.//a:custGeom',ns))))
            result.update(status='inspected',pages=rows,allOutlineNotesPresent=all(r['notesMatchOutline'] for r in rows),
                note='Object counts prove native structure; saved/reopened edits require a separate exercise.')
        except (KeyError,E.XMLSyntaxError):result['note']='Slide or speaker-notes XML is unavailable; content remains unverified.'
    return result
