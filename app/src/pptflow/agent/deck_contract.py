"""Freeze shared choices once per deck; inspect authored free SVG, never rewrite it."""
from math import isfinite
import re
from typing import Annotated

from lxml import etree as E
from pydantic import Field, StringConstraints

from ..contracts import Model
from .native_workspace import SVG, xml
from .type_scale import QUANTITY


Choice = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]


class Treatment(Model):
    """Director decisions, not a second set of theme tokens or page blueprints."""
    imageTreatment: Choice = Field(description='哪些证据用全景或局部，跨章保持何种视角、裁切与图注关系？')
    chartTreatment: Choice = Field(description='哪些比较共用基线、单位与系列色义，何时改用表格查值？')
    rhythm: Choice = Field(description='章节之间保留哪条视觉轴，随阅读任务如何切换密度和焦点？')
    exceptions: Choice = Field(description='哪些内容或原版限制需要例外，保留什么联系，何时回到共同规范？')


# Project free-slide viewBox and type_scale's SVG px → PowerPoint pt conversion.
_CANVAS = (1280, 720)
_PT_PER_PX = 72 / 96


def _hex(value):
    if not isinstance(value, str):
        return None
    value = value.strip().upper()
    if re.fullmatch('#[0-9A-F]{3}', value):
        return '#' + ''.join(c * 2 for c in value[1:])
    if re.fullmatch('#[0-9A-F]{6}', value):
        return value


def _colors(theme, style, frozen):
    # StudioDirection uses background/body for the theme's paper/ink.
    colors = {}
    for source in (style.get('palette'), theme.get('palette'), theme.get('colors')):
        if not isinstance(source, dict):
            continue
        roles = {k: color for k, value in source.items() if (color := _hex(value))}
        for alias, key in [('background', 'paper'), ('body', 'ink')]:
            if alias in roles:
                roles.setdefault(key, roles.pop(alias))
        colors.update(roles)
    for template in frozen.get('templates', []):
        if template['templateId'] == style.get('templatePack'):
            for role, pair in template['roles']['surfaces'].items():
                if _hex(pair['background']) == colors.get(role) and (color := _hex(pair['onSurface'])):
                    colors.setdefault('on' + role.title(), color)
    for key in theme.get('unresolvedSourceColors', ()):
        colors.pop(key, None)
    return colors


def _layout(art, spacing):
    width, height = _CANVAS
    grid = dict(rule=art.get('grid', ''))
    layout = dict(canvasPx=list(_CANVAS), grid=grid,
                  spacingPx={k: spacing[k] for k in ('margin', 'gutter', 'group', 'inset') if k in spacing})
    m = spacing.get('margin')
    if m is not None:
        layout['framePx'] = [m, m, width - 2*m, height - 2*m]
    # A free-page study can use a narrower alignment span than the outer frame.
    # Keep only shared geometry, never leak a neighbour's page copy or ID.
    pages = (art.get('pages') or {}).values()
    columns = {sum(p['columns']) for p in pages if p.get('columns')}
    spans = set()
    for page in pages:
        study = page.get('study1280') or {}
        if 'lead' in study and 'context' in study:
            x, _, w, _ = study['lead']
            u, _, v, _ = study['context']
            spans.add((x, u + v, u - x - w))
    if len(columns) == 1:
        grid['columns'] = columns.pop()
    if len(spans) == 1:
        left, right, gap = spans.pop()
        grid.update(spanXPx=[left, right], gutterPx=gap)
    elif m is not None and 'gutter' in spacing:
        grid.update(spanXPx=[m, width-m], gutterPx=spacing['gutter'])
    if grid.get('columns') and 'spanXPx' in grid:
        left, right = grid['spanXPx']
        grid['columnWidthPx'] = round((right-left+grid['gutterPx'])/grid['columns']-grid['gutterPx'], 3)
    return layout


def build_contract(tools, style: dict, treatment: Treatment | dict) -> dict:
    """Use the parent's frozen PptTools and shared_style, not chapter-local defaults."""
    meta = getattr(getattr(tools, 'ctx', None), 'metadata', {})
    theme = getattr(tools, 'theme', None) or {}
    art = getattr(tools, 'art', None) or meta.get('artDirection') or {}
    book = getattr(tools, 'knowledge', None) or meta.get('designKnowledge') or {}
    frozen = meta.get('firstDraftStyle') or {}
    spacing = book.get('spacing') or {}
    sizes = dict(book.get('typePt') or {})
    if book.get('plainData') and 'body' in sizes:
        sizes['number'] = sizes['body']
    families = {}
    for source in (style.get('typography'), theme.get('typography')):
        families.update({k: v.strip() for k, v in (source or {}).items() if isinstance(v, str) and v.strip()})
    fallback = theme.get('fontFamily') or book.get('family')
    if fallback:
        families.setdefault('body', fallback)
    if 'body' in families:
        families.setdefault('heading', families['body'])
    typography = dict(families=families, typePt=sizes, typePx={k: round(v/_PT_PER_PX, 3) for k, v in sizes.items()},
                      leadingRatio=spacing.get('leading'), plainData=bool(book.get('plainData')), mode=book.get('mode'))
    selections = (meta.get('layoutSelections') or {}).values()
    overlays = (meta.get('executionRoute') or {}).get('id') == 'hybrid' or (
        selections and all(s and (s.get('sourceSlide') or s.get('hybridBackground')) for s in selections))
    return dict(colors=_colors(theme, style, frozen), typography=typography, layout=_layout(art, spacing),
                inspectionScope='none' if overlays else 'free-svg',
                language=art.get('language', ''), treatment=Treatment.model_validate(treatment).model_dump(mode='json'),
                precedence='事实与原版权限优先，原版沿用原页字色、网格和图层，仅改授权区。自由页按主题和阅读任务试排；'
                           'framePx 为版心 [x,y,w,h]，spanXPx 为栏网格左右端点，可跨栏。字级和间距是参考，不是验收线。')


def _marks(node, inherited):
    """Read visible declarations, not defs, native object previews or image pixels."""
    tag = E.QName(node).localname
    if tag not in ('svg', 'g', 'text', 'tspan', 'rect', 'path', 'circle', 'ellipse', 'polygon', 'polyline', 'line'):
        return
    if node.get('data-pptx-replace-with') or node.get('data-pptx-native-authority'):
        return
    attrs = inherited.copy()
    for key in ('id', 'fill', 'stroke', 'font-size', 'fill-opacity', 'stroke-opacity', 'display', 'visibility', 'opacity'):
        if key in node.attrib:
            attrs[key] = node.get(key)
    for declaration in node.get('style', '').split(';'):
        key, _, value = declaration.partition(':')
        if value.strip():
            attrs[key.strip()] = value.strip()
    if attrs.get('display') == 'none' or attrs.get('opacity') == '0':
        return
    text = tag in ('text', 'tspan')
    if tag not in ('g', 'svg') and attrs.get('visibility') not in ('hidden', 'collapse'):
        if not text or (node.text or '').strip() or any((child.tail or '').strip() for child in node):
            yield tag, attrs, node
    for child in node:
        if isinstance(child.tag, str):
            yield from _marks(child, attrs)


def _type_deviation(node, raw, sizes, plain):
    match = re.fullmatch(r'(\d+(?:\.\d+)?|\.\d+)(pt|px)?', raw.strip())
    if not match or not sizes:
        return None
    pt = float(match[1]) * (1 if match[2] == 'pt' else _PT_PER_PX)
    if not isfinite(pt) or pt <= 0:
        return None
    pt = round(pt, 1)  # Same reporting precision as type_scale.inspect_svg.
    role = min(sizes, key=lambda k: (abs(sizes[k]-pt), k))
    if plain and 'body' in sizes and pt > sizes['body']:
        # A numeral within a title inherits the title; only standalone values use body.
        while E.QName(node).localname == 'tspan':
            node = node.getparent()
        if QUANTITY.fullmatch(''.join(''.join(node.itertext()).split())):
            role = 'body'
    if pt != round(sizes[role], 1):
        return dict(kind='typePt', actualPt=pt, referencePt=sizes[role], referenceRole=role)


def inspect_page(contract: dict, svg: str) -> dict:
    """Call only on independent pages: unmarked native overlays need caller-side routing.

    One concrete example per deviation kind; silence means no evidence, not approval.
    """
    if not contract or not svg or contract.get('inspectionScope') == 'none':
        return {}
    try:
        root = xml(svg)
        view = [float(n) for n in root.get('viewBox', '').replace(',', ' ').split()]
    except (E.XMLSyntaxError, ValueError):
        return {}
    if root.tag not in ('svg', f'{{{SVG}}}svg') or view != [0, 0, *_CANVAS]:
        return {}
    if root.xpath('//*[@data-pptx-master or @data-pptx-layout or @data-pptx-placeholder '
                  'or @data-pptx-layer="master" or @data-pptx-layer="layout"]'):
        return {}
    colors = set(contract.get('colors', {}).values())
    typography = contract.get('typography', {})
    sizes = typography.get('typePt', {})
    plain = typography.get('plainData') and root.get('data-pptx-page-role') != 'cover'
    found = {}
    for tag, attrs, node in _marks(root, {}):
        where = dict(elementId=attrs['id']) if attrs.get('id') else dict(element=tag)
        for prop in ('fill', 'stroke'):
            if (prop == 'fill' and tag == 'line') or attrs.get(prop+'-opacity') == '0':
                continue
            color = _hex(attrs.get(prop))
            if colors and color and color not in colors:
                found.setdefault('color', dict(kind='color', property=prop, actual=color, **where))
        if tag in ('text', 'tspan') and 'typePt' not in found:
            deviation = _type_deviation(node, attrs.get('font-size', ''), sizes, plain)
            if deviation:
                found['typePt'] = dict(deviation, **where)
    if not found:
        return {}
    return dict(deviations=list(found.values()), advisory='仅为声明值差异。结合例外与实际页面核对字级和色义，不据此判定美观或阻断交付。')
