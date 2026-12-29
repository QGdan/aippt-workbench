"""Render one authored page with the publishing compiler, without importing or publishing a deck."""
from copy import copy
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil

from ..runtime import APP,read_json,write_json,sha256
from .cover_preview import render
from .svg_layout_bounds import group_requests


def representative(pages,art,preferred):
    """Keep the supervisor's choice among body pages. Never substitute a cover for real evidence."""
    ids=[p['slideId'] for p in pages]
    body=[sid for sid in ids if art['pages'][sid]['kind'] not in ('opening','close')]
    if preferred in (body or ids):return preferred
    return next((sid for sid in body if art['pages'][sid]['kind'] in
                 ('scene','analysis','compare','mechanism','decision')), (body or ids)[0])


def copy_page(src,target,sid,local_number,number,design):
    """Map chapter-local numbering to either a single-page proof or the original outline order."""
    shutil.copytree(src/'pages'/sid,target/'pages'/sid,dirs_exist_ok=True)
    for kind,ext in [('notes','md'),('svg_output','svg')]:
        original=src/kind/f'{local_number:03d}.{ext}'
        if original.is_file():
            (target/kind).mkdir(exist_ok=True)
            shutil.copyfile(original,target/kind/f'{number:03d}.{ext}')
    plan=design['blueprint'].get('assetPlan') or {}
    if plan.get('componentId') and plan.get('proofId'):
        from .proof_review import selected
        proof=selected(src,sid,plan)
        path=Path('component-proofs')/proof['proofId']
        for name in ('proof.json','render/slide-001.png'):
            dest=target/path/name;dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(src/path/name,dest)


def render_reference(tools,order,directory):
    sid=order['referenceSlide'];src=tools.ctx.folder/order['id']
    index=order['pages'].index(sid)+1
    preview=directory/'preview.png'
    result=selected_study(src,sid,index,preview) if order.get('studyPages') else None
    if result is None:result=render_isolated(tools,src,sid,index,preview)
    overflow=result['overflow']
    result.pop('minPt')  # @80 work order format remains stable.
    return dict(result,summary=f'{sid} · PowerPoint 试排，文字越框 {len(overflow)} 处。'+
                ('不传图，后续章按合同执行。' if overflow else '未发布，交主管判断。'))


def selected_study(src,sid,index,preview):
    """An unchanged chosen study is already an Office render of this isolated page."""
    from .codex_tools import stable_hash
    root=src/'studies'/sid
    if not (root/'choice.json').is_file():return None
    choice=read_json(root/'choice.json');token=choice['proofId']
    if token not in read_json(root/'latest.json')['proofs']:return None
    saved=read_json(root/token/'source.json');png=root/token/'proof.png'
    if (stable_hash(saved)[:16]!=token or saved['proof']['slideId']!=sid or
            sha256(png)!=saved['proof']['sha256'] or
            sha256(src/'pages'/sid/'authored.json')!=saved['authored'] or
            sha256(src/'svg_output'/f'{index:03d}.svg')!=saved['svg']):return None
    shutil.copyfile(png,preview)
    return saved['proof']


def render_isolated(tools,src,sid,index,preview):
    from .page_gallery import inspect
    design=read_json(src/'design.json')
    page=next(p for p in design['pages'] if p['slideId']==sid)
    # The exporter stamps SVG fallbacks in place. Never give it the worker's frozen tree.
    from ..production_scope import scratch
    temp=scratch(APP.parent/'tmp')
    with TemporaryDirectory(dir=temp,prefix='ref-') as scratch:
        proof=copy(tools);proof.folder=Path(scratch)
        proof.pages=[next(p for p in tools.pages if p['slideId']==sid)]
        copy_page(src,proof.folder,sid,index,1,page)
        write_json(proof.folder/'design.json',dict(design,pages=[page]))
        canvas=(tools.pack or {}).get('adaptation',{}).get('canvas',[1280,720])
        regions=group_requests({sid:page},proof.pages,proof.folder,canvas)
        native=proof.compile_candidate(True,regions)
        from .process_geometry import preview as render_preview
        image,flow=render_preview(proof,sid,native,proof.folder,render)
        measured=inspect(proof.folder)
        shutil.copyfile(image,preview)
        return dict(slideId=sid,sha256=sha256(preview),overflow=measured['overflow'],minPt=measured['minPt'],
                    **({'processGeometry':flow} if flow is not None else {}))
