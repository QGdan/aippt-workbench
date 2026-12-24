"""Reusable, model-free presentation checks. Never edit or launch Office."""
import json
import re
from zipfile import ZipFile
from lxml import etree as E
import subprocess
import sys
from pathlib import Path

from .compiler import find_build,related_part
from .contracts import contained
from .runtime import APP, read_json, sha256


def check_presentation(project, catalog=None, *, build_id=None, upstream=False, office_report=None):
    """Reuse package/data checks and any existing hash-bound Office evidence."""
    from .agent.quality import inspect_build, inspect_export
    root=Path(project).resolve()
    if office_report is not None and not build_id:
        raise ValueError('An Office receipt requires its build ID')
    builds=read_json(root/'manifest.json')['builds']
    if not builds:
        return {**inspect_build(root,catalog,build_id=build_id),'modelRequests':0}
    build=find_build(root,build_id)
    rendered='render' in read_json(build/'build.json').get('files',{})
    if office_report is not None:
        report=inspect_export(root,build.name,catalog,office_report=office_report)
    else:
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
                    note=E.fromstring(package.read(related_part(package,f'ppt/slides/slide{number}.xml','notesSlide')))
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


def compare_builds(project,before_id,after_id=None,*,after_report=None):
    """Compare immutable PPTX parts and existing real Office pages; never render."""
    from .audit import inspect_structure,inspect_office
    from PIL import Image,ImageChops
    if after_report is not None and not after_id:
        raise ValueError('An Office receipt requires its comparison build ID')
    before=find_build(project,before_id);after=find_build(project,after_id)
    old,_,_=inspect_structure(before);new,_,_=inspect_structure(after)
    with ZipFile(before/'deck.pptx') as a,ZipFile(after/'deck.pptx') as b:
        names=set(a.namelist())|set(b.namelist())
        changed=sorted(n for n in names if n not in a.namelist() or n not in b.namelist() or a.read(n)!=b.read(n))
    result=dict(beforeBuildId=before.name,afterBuildId=after.name,
        beforePptxSha256=sha256(before/'deck.pptx'),afterPptxSha256=sha256(after/'deck.pptx'),
        changedParts=changed,notesXmlUnchanged=not any(n.startswith('ppt/notesSlides/') for n in changed),
        chartsAndWorkbooksBytesUnchanged=not any(n.startswith(('ppt/charts/','ppt/embeddings/')) for n in changed),
        mediaBytesUnchanged=not any(n.startswith('ppt/media/') for n in changed),pageImages=dict(status='not_run',pages=[]))
    try:
        b,_,_=inspect_office(after,contained(after,after_report)) if after_report is not None else inspect_office(after)
        a=b if before==after else inspect_office(before)[0]
        pages=[]
        if len(old['deck']['slides'])!=len(new['deck']['slides']):raise ValueError('Page counts differ')
        for i,(p,q) in enumerate(zip(old['deck']['slides'],new['deck']['slides']),1):
            with Image.open(a.parent/f'slide-{i:03d}.png') as x,Image.open(b.parent/f'slide-{i:03d}.png') as y:
                same=x.size==y.size and ImageChops.difference(x.convert('RGB'),y.convert('RGB')).getbbox() is None
            pages.append(dict(pageNumber=i,beforeSlideId=p['slideId'],afterSlideId=q['slideId'],pixelsUnchanged=same))
        result['pageImages']=dict(status='compared',pages=pages,changedPages=[p['pageNumber'] for p in pages if not p['pixelsUnchanged']])
    except (ValueError,OSError,KeyError) as exc:result['pageImages']['reason']=str(exc)
    return result
