"""Render one content-bearing native component proof without publishing a build."""
import base64
import io
import zipfile
from lxml import etree as E
import json
from pathlib import Path
import subprocess
from typing import Literal
from uuid import uuid4

from pptx import Presentation
from pptx.util import Pt
from pydantic import BaseModel, Field

from ..runtime import sha256, write_json
from .components import (CandidateView, CandidatePlan, CandidateBlueprint, CandidatePage,
                         CandidateDirection, transplant)
from .native_art import fit_decision_text
from .native_template import compose_pptx

Spacing = Literal['balanced', 'compact']


class CopyDraft(BaseModel):
    headline: str
    labels: list[str] = Field(min_length=3, max_length=3)
    bodies: list[str] = Field(min_length=3, max_length=3)
    status: str
    risk: str
    evaluation: str


class ProofView(CandidateView):
    slideId: str | None = None
    draft: CopyDraft | None = None
    spacing: Spacing = 'balanced'


class ProofPlan(CandidatePlan):
    spacing: Spacing | None = Field(default=None, exclude_if=lambda value: value is None)


class ProofBlueprint(CandidateBlueprint):
    assetPlan: ProofPlan


class ProofPage(CandidatePage):
    blueprint: ProofBlueprint


class ProofDirection(CandidateDirection):
    pages: list[ProofPage]


Layout = Literal['rail','bands','classic']


class CompositionView(ProofView):
    layout: Layout = 'classic'


class CompositionPlan(ProofPlan):
    layout: Layout | None = Field(default=None,exclude_if=lambda x:x is None)
    visualCheck: str | None = Field(default=None,exclude_if=lambda x:x is None,
        description='Compare actual whole-slide proofs: reading order, ambiguity, fit and remaining risk.')


class CompositionBlueprint(ProofBlueprint):
    assetPlan: CompositionPlan


class CompositionPage(ProofPage):
    blueprint: CompositionBlueprint


class CompositionDirection(ProofDirection):
    pages: list[CompositionPage]


def sample(pack, selection, library, view, path):
    draft = view.draft
    if (not draft or selection.get('componentFitVersion') not in (2,3,4) or view.sourceSlide != 6
            or view.componentId not in {x['componentId'] for x in selection['componentCandidates']}):
        raise ValueError('请提供本页可用的组件与试排文案')
    texts = {7: draft.headline, 8: ''}
    for i, group in enumerate(selection['narrativeBinding']['groups']):
        texts.update(zip(group['textIds'], (f'{i+1:02d}', draft.labels[i], draft.bodies[i]), strict=True))
    page = dict(sourceSlide=6, texts=[dict(shapeId=k, text=v) for k,v in texts.items()],
                layoutSelection=selection, assetPlan=dict(componentId=view.componentId, spacing=view.spacing, layout=getattr(view,'layout','classic')),
                compositionPlan=dict(flow=[dict(priority='qualification', newIds=['conditions'])]))
    if selection.get('componentFitVersion')==4:
        page['assetPlan']['reviseFrom']=getattr(view,'reviseFrom',None)
    source = compose_pptx(base64.b64decode(pack['nativePptxData']), [page])
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[6])
    group = slide.shapes.add_group_shape()
    group.name = 'conditions'
    for i, text in enumerate((draft.status, draft.risk, draft.evaluation)):
        box = group.shapes.add_textbox(Pt(52), Pt(440+i*26), Pt(856), Pt(26))
        box.text = text
    from .native_template import NS
    buffer = io.BytesIO(source)
    part = 'ppt/slides/slide6.xml'
    with zipfile.ZipFile(buffer) as z:
        root = E.fromstring(z.read(part))
    offset = max(map(int, root.xpath('.//p:cNvPr/@id',namespaces=NS)))
    node = E.fromstring(E.tostring(group._element))
    for i, prop in enumerate(node.findall('.//p:cNvPr', NS), 1):
        prop.set('id', str(offset+i))
    root.find('p:cSld/p:spTree', NS).append(node)
    from .template_adaptation import apply_text_overrides
    profile = next(p for p in pack['adaptation']['pages'] if p['sourceSlide']==6)
    apply_text_overrides(root, profile, set(), profile.get('applyDeclaredTextWidths') is True)
    fit_decision_text(root, selection['nativeArtwork'], {'bulbs':'keep'})
    record = transplant(root, page, library[view.componentId]['xml'],library)
    with zipfile.ZipFile(buffer) as z, zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as out:
        for name in z.namelist():
            out.writestr(name, E.tostring(root,encoding='utf-8') if name==part else z.read(name))
    return record['fit']


def receipt(folder, slide_id, key, spacing, layout=None):
    # Use a digest rather than the caller's slide ID as a path component.
    from hashlib import sha256 as digest
    token = digest(json.dumps([slide_id,key,spacing]+([layout] if layout else [])).encode()).hexdigest()
    return folder/'component-proofs'/(token+'.json')


def render(tools, view):
    ctx = tools.ctx
    selection = ctx.metadata['layoutSelections'].get(view.slideId, {})
    layout = getattr(view,'layout',None)
    parent = None
    refined = selection.get('componentFitVersion')==4
    if refined:
        from .proof_review import revision
        view,parent = revision(tools.folder,view)
    index = receipt(tools.folder,view.slideId,view.componentId,view.spacing,layout)
    if layout and index.is_file():
        from ..runtime import read_json
        from ..contracts import contained
        saved = read_json(index)
        image = contained(ctx.root,saved['imageFile'])
        if (image.is_file() and sha256(image)==saved['sha256']
                and saved.get('reviseFrom')==getattr(view,'reviseFrom',None)
                and saved.get('issue')==getattr(view,'issue',None)
                and read_json(image.parents[1]/'proof.json')['draft']==view.draft.model_dump()):
            return saved
    folder = tools.folder/'component-proofs'/(uuid4().hex[:12] if refined else uuid4().hex)
    folder.mkdir(parents=True)
    path = folder/'candidate.pptx'
    fit = sample(tools.pack, selection, ctx.metadata['componentLibrary'], view, path)
    plan = folder/'plan.json'
    write_json(plan, [])
    output = folder/'render'
    script = Path(__file__).resolve().parents[3]/'scripts'/'render-office.ps1'
    result = subprocess.run([ctx.metadata['config']['powershell'], '-NoProfile', '-File', str(script),
                             '-InputPptx', str(path), '-OutputDir', str(output),
                             '-PlanFile', str(plan), '-MeasureGroups'], capture_output=True)
    image = output/'slide-001.png'
    if result.returncode or not image.is_file():
        raise ValueError('PowerPoint 候选导图未完成，请检查本地 Office 和候选渲染报告')
    report = dict(componentId=view.componentId, slideId=view.slideId, spacing=view.spacing,
                  sourceSlide=view.sourceSlide, fit=fit, mime='image/png',
                  imageFile=str(image.relative_to(ctx.root)), sha256=sha256(image))
    if layout:report['layout']=layout
    if refined:
        report.update(proofId=folder.name,reviseFrom=view.reviseFrom,issue=view.issue)
        if parent:
            report['changed']=report['sha256']!=parent['sha256']
            if not report['changed']:
                raise ValueError('调整后图像没有变化，请沿用原样张或改变实际排版或文字')
    write_json(folder/'proof.json', dict(report, draft=view.draft.model_dump()))
    write_json(index, report)
    return report
