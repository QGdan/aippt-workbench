"""Link a visual finding to its revised native proof and preserve editable emphasis."""
import re
from typing import Literal
from copy import deepcopy
from hashlib import sha256

from pydantic import Field

from ..contracts import contained
from ..runtime import read_json
from .component_fit import A, P, content
from .component_preview import (CompositionView, CompositionPlan, CompositionPage,
                                CompositionBlueprint, CompositionDirection, CopyDraft)
from .native_template import NS


class ReviewView(CompositionView):
    reviseFrom: str | None = Field(default=None, description='proofId of the image you inspected. Reuse draft if omitted.')
    issue: str | None = Field(default=None, description='Visible problem and intended change.')


class CompareView(ReviewView):
    compare: Literal['gallery','layouts'] | None = Field(default=None, description=(
        'gallery: target + donors. layouts: green-rows rail + bands with one draft. Omit on revision.'))


class ReviewPlan(CompositionPlan):
    proofId: str | None = Field(default=None, exclude_if=lambda x: x is None)


class ReviewBlueprint(CompositionBlueprint):
    assetPlan: ReviewPlan


class ReviewPage(CompositionPage):
    blueprint: ReviewBlueprint


class ReviewDirection(CompositionDirection):
    pages: list[ReviewPage]


FlexibleLayout = Literal['bands','focus','evidence','rail','classic']


class DirectionView(CompareView):
    layout: FlexibleLayout = 'classic'
    compare: Literal['gallery','layouts'] | None = Field(default=None,description=(
        'gallery: target + donors. layouts: bands, focus and evidence with one green-rows draft. Omit on revision.'))


class FlexiblePlan(ReviewPlan):
    layout: FlexibleLayout | None = Field(default=None,exclude_if=lambda x:x is None)


class FlexibleBlueprint(ReviewBlueprint):
    assetPlan: FlexiblePlan


class FlexiblePage(ReviewPage):
    blueprint: FlexibleBlueprint


class FlexibleDirection(ReviewDirection):
    pages: list[FlexiblePage]


PanelLayout = Literal['ledger','ribbon','bands','focus','evidence','rail','classic']


class PanelView(DirectionView):
    layout: PanelLayout = 'classic'
    compare: Literal['gallery','layouts'] | None = Field(default=None, description=(
        'layouts compares ledger, ribbon and bands for budgetPanel, otherwise bands, focus and evidence.'))
    directions: list[PanelLayout] | None = Field(default=None,description='Optional ordered layouts for compare=layouts.')


class PanelPlan(FlexiblePlan):
    layout: PanelLayout | None = Field(default=None,exclude_if=lambda x:x is None)


class PanelBlueprint(FlexibleBlueprint):
    assetPlan: PanelPlan


class PanelPage(FlexiblePage):
    blueprint: PanelBlueprint


class PanelDirection(FlexibleDirection):
    pages: list[PanelPage]


def lookup(folder, slide, token):
    if not token or not re.fullmatch('[a-f0-9]{12}',token):
        raise ValueError('请使用实际整页样张返回的 proofId')
    path = contained(folder, 'component-proofs/'+token+'/proof.json')
    if not path.is_file():
        raise ValueError('找不到该样张，请使用本轮返回的 proofId')
    saved = read_json(path)
    image = path.parent/'render'/'slide-001.png'
    if (saved['slideId'] != slide or saved['proofId'] != token
            or sha256(image.read_bytes()).hexdigest() != saved['sha256']):
        raise ValueError('样张页或实图校验不匹配')
    return saved


def selected(folder, slide, plan):
    proof = lookup(folder,slide,plan.get('proofId'))
    for k,default in [('componentId',None),('spacing','balanced'),('layout','classic')]:
        if proof[k] != (plan.get(k) or default):
            raise ValueError('所选组件、间距和整页布局须与复看的 proofId 一致')
    return proof


def revision(folder, view):
    if not view.reviseFrom:
        if view.issue:
            raise ValueError('请指定对应样张 reviseFrom')
        return view, None
    if not (view.issue or '').strip():
        raise ValueError('请指出样张中可见问题及需要调整的内容')
    parent = lookup(folder,view.slideId,view.reviseFrom)
    if not view.draft:
        view = view.model_copy(update={'draft':CopyDraft.model_validate(parent['draft'])})
    return view,parent


def check_copy(root, page, draft):
    """Never publish silent changes to text that the designer last reviewed."""
    def text(i):
        return content(root.xpath('.//p:sp[p:nvSpPr/p:cNvPr/@id=$i]',namespaces=NS,i=str(i))[0])
    expected=[draft['headline'],draft['status'],draft['risk'],draft['evaluation']]
    ids={name for zone in page['compositionPlan']['flow'] if zone['priority']=='qualification'
         for name in zone['newIds']}
    actual=[text(7)]
    for g in root.findall('p:cSld/p:spTree/p:grpSp',NS):
        if g.find('p:nvGrpSpPr/p:cNvPr',NS).get('name') in ids:
            actual.extend(content(s) for s in g.findall(P+'sp'))
    for n,g in enumerate(page['layoutSelection']['narrativeBinding']['groups']):
        expected.extend([f'{n+1:02d}',draft['labels'][n],draft['bodies'][n]])
        actual.extend(text(i) for i in g['textIds'])
    if actual != expected:
        raise ValueError('交付文案与所选样张不一致，请沿用原文或先复看改稿')


# Split runs, never rewrite numbers, comparison operators, or qualifiers.
KEY = re.compile(r'第?\d+(?:至|—|-)\d+周|严重隐私事件|暂停(?:试点)?|人工复核|不直接扩点|另行(?:报批|审批)|'
                 r'(?:不超过|至多|至少|不高于|不低于|[≤≥<>])?\s*\d+(?:\.\d+)?'
                 r'(?:年\d+月\d+日|万元|小时|%|％|周)')


ACTION = re.compile(r'立即暂停|暂停(?:试点)?|不直接扩点|另行(?:报批|审批)|复测|'
                    r'(?:不超过|至少|不低于|不高于|[≤≥<>])?\s*\d+(?:\.\d+)?(?:小时|%|％)')


def emphasize(shape, focus=None, *, hierarchy=False, semantic=False, headline=''):
    marks=[]
    for run in list(shape.findall('p:txBody/a:p/a:r',NS)):
        value=run.findtext(A+'t','')
        matches=list(KEY.finditer(value))
        if focus is not None:
            # Scope duration, total ceiling, or threshold. Never emphasize every date.
            allowed={0:('周',),1:('万元',),2:(), 'conditions':('严重隐私事件','%','％','小时')}
            matches=[m for m in matches if m.group().endswith(allowed[focus])]
        if hierarchy and focus != 'conditions':
            # Money follows meaning even if the three requests were reordered.
            matches=[m for m in KEY.finditer(value) if m.group().endswith('万元')][:1]
        if semantic:
            if focus=='conditions':
                # Leave section headings intact. Distinguish actions from supporting metrics.
                if run.find(A+'rPr').get('b')=='1':
                    continue
                matches=list(ACTION.finditer(value))
            else:
                amounts=set(re.findall(r'\d+(?:\.\d+)?万元',headline))
                matches=[m for m in matches if re.search(r'\d+(?:\.\d+)?万元',m.group())[0] not in amounts]
        if not matches:
            continue
        start=0
        for m in matches:
            if m.start()>start:
                before=deepcopy(run)
                before.find(A+'t').text=value[start:m.start()]
                run.addprevious(before)
            key=deepcopy(run)
            key.find(A+'t').text=m.group()
            props=key.find(A+'rPr')
            secondary=hierarchy and focus=='conditions'
            action=semantic and secondary and ('暂停' in m.group() or '扩点' in m.group())
            props.set('b','1' if action or not secondary else '0')
            color=props.find('a:solidFill/a:srgbClr',NS)
            if color.get('val')!='FFFFFF':
                color.set('val',('006970' if semantic else '12658A') if secondary else '004F88')
            run.addprevious(key)
            start=m.end()
            marks.append(m.group())
        if start<len(value):
            run.find(A+'t').text=value[start:]
        else:
            run.getparent().remove(run)
    return marks


class DonorView(PanelView):
    compare: Literal['gallery','layouts','donors'] | None = Field(default=None,
        description='donors compares authorized components with the same draft in bands layout.')
