"""Local, content-preserving editorial studies for independent chapter pages."""
from dataclasses import dataclass
from math import ceil, isfinite
import re

from lxml import etree as E

from .codex_context import contrast_ratio
from .design_space import TOKEN, content, measure
from .page_gallery import Alternative
from .type_scale import QUANTITY, advance


class _NoRoom(ValueError):
    """Only capacity failures are local to a particular composition."""


@dataclass(frozen=True)
class _Block:
    key: str
    width: float
    height: float
    lines: tuple = ()
    family: str = ''
    px: float = 0
    bold: bool = False


def _stack(blocks, gap):
    return sum(b.height for b in blocks) + max(0, len(blocks)-1)*gap


def _column(blocks, x, y, gap):
    for block in blocks:
        yield block, x, y
        y += block.height + gap


# Extend the book's numeric tokens to keep a spaced qualifier with its value.
_WORD = re.compile(r'\d{4}年\d{1,2}月\d{1,2}日|\d+(?:号|点|届|期|次|座|处|家|名|项)|(?:不超过|不低于|上限|约|至少|最多|预计)[ 　]*(?=\d)(?:' + TOKEN.pattern + ')|' + TOKEN.pattern)


def _lines(text, room, pt, family, bold, plain):
    """Minimize line count, then raggedness. Prefer breaks at clause ends."""
    for para in text.split('\n'):
        stops = [0] + [m.end() for m in _WORD.finditer(para) if m.end() == len(para) or
                       (para[m.end()] not in ' ，。；、：！？）】》」』”’' and m[0][-1] not in '（【《「『“‘')]
        # Each feasible suffix stores (lines, penalty, next break). Work from
        # the tail so one short last line can influence all earlier breaks.
        best = {len(para): (0, 0, None)}
        for i in range(len(stops)-2, -1, -1):
            start = stops[i]
            for end in stops[i+1:]:
                line = para[start:end]
                width = advance(line, pt, family, bold)
                if width > room:
                    break
                if end not in best or (plain and bold and QUANTITY.fullmatch(''.join(line.split()))):
                    continue
                count, cost, _ = best[end]
                cost += (1-width/room)**2
                if line[-1] in '，；。：！？':
                    cost -= .14
                if start and len(line.strip()) <= 2:
                    cost += .4
                candidate = (count+1, cost, end)
                if start not in best or candidate < best[start]:
                    best[start] = candidate
        if 0 not in best:
            raise _NoRoom('无法在栏内保留完整词组与数值限定')
        start = 0
        if not para:
            yield ''
        while start < len(para):
            end = best[start][2]
            yield para[start:end]
            start = end


class _Spread:
    def __init__(self, page, blueprint, contract, book, photo, focus):
        self.copy = {'title': blueprint['headline'], **{r['id']: r['text'] for r in content(page)}}
        self.photo, self.focus = photo, focus
        self.notes = [k for k in self.copy if k not in ('title', focus)]
        self.relation = (blueprint.get('designChoice') or {}).get('relation') or 'evidence'
        self.colors = contract['colors']
        typo = contract['typography']
        self.fonts = typo.get('families', {})
        self.plain = typo.get('plainData', book.get('plainData'))
        layout = contract['layout']
        space = {**book['spacing'], **layout.get('spacingPx', {})}
        space['leading'] = typo.get('leadingRatio') or space['leading']
        self.book = dict(book, spacing=space, typePt={**book['typePt'], **typo.get('typePt', {})})
        self.leading, self.pad, self.gap = space['leading'], space['inset'], space['group']
        m = space['margin']
        x, self.y, w, self.h = layout.get('framePx', (m, m, 1280-2*m, 720-2*m))
        grid = layout.get('grid', {})
        left, right = grid.get('spanXPx', (x, x+w))
        self.x = max(left, x)
        self.w = min(right, x+w) - self.x
        self.gutter = grid.get('gutterPx', space['gutter'])
        self.cols = grid.get('columns', 12)
        self.pitch = (self.w+self.gutter)/self.cols

    def split(self, share):
        """Snap a preferred division to the shared column grid, not a template box."""
        cut = round(self.cols*share)*self.pitch if self.cols > 1 else (self.w+self.gutter)*share
        return cut-self.gutter, self.x+cut, self.w-cut

    def text(self, key, role, width):
        text = self.copy[key]
        if self.plain and QUANTITY.fullmatch(''.join(text.split())):
            role = 'body'
        bold = role != 'body'
        family = self.fonts.get('heading' if bold else 'body') or self.book['family']
        style = dict(self.book, family=family)
        # Reserve the native text frame's trailing slack, not just the SVG ink.
        room = (width-2*self.pad)/1.12
        fit = measure(style, text, role, room)
        if fit['status'] != 'measured':
            raise ValueError(f'无法实测合同字体 {family}')
        if fit['minWidth'] > room or fit['height'] > self.h:
            raise _NoRoom(f'{key} 词组过宽或全文超高')
        px = fit['pt']*4/3
        lines = fit['lines']
        if len(lines) > 1:
            lines = tuple(_lines(text, room, fit['pt'], family, bold, self.plain))
        # The last editable line has a descender below its baseline. The @80
        # capacity review also budgets a title at title size, even for a kicker.
        height = (len(lines)*self.leading + .32)*px
        if key == 'title' and role not in ('title', 'cover'):
            height = max(height, measure(style, text, 'title', width-2*self.pad)['height'])
        return _Block(key, width, ceil(height+2*self.pad), tuple(lines), family, px, bold)

    def facts(self, width):
        return [self.text(k, 'body', width) for k in self.notes]

    def plate(self, width, height):
        ratio = self.photo['width']/self.photo['height']
        h = min(height, width/ratio)
        w = h*ratio
        if min(w, h) < self.book['typePt']['body']*4:
            raise _NoRoom('原图按比例放入后短边不足三行正文')
        return _Block('photo', w, h)

    def marginalia(self):
        # Let the photograph determine the fold. A tall plate gives back
        # columns to the margin; a panorama retains a narrow reading measure.
        ratio = self.photo['width']/self.photo['height']
        share = min(.75, max(5/12, (self.h*ratio+self.gutter)/(self.w+self.gutter)))
        # Spend columns on the picture only after measuring the entire margin.
        for tracks in range(round(share*self.cols), max(1, round(self.cols*5/12))-1, -1):
            left, axis, right = self.split(tracks/self.cols)
            try:
                title = self.text('title', 'title', right)
                notes = self.facts(right)
            except _NoRoom:
                continue
            height = title.height + self.gutter + _stack(notes, self.gap)
            if height <= self.h:
                break
        else:
            raise _NoRoom('标题与图注超出旁栏容量')
        plate = self.plate(left, self.h)
        y = self.y + (self.h-height)/2
        yield plate, self.x+(left-plate.width)/2, self.y+(self.h-plate.height)/2
        yield title, axis, y
        yield from _column(notes, axis, y+title.height+self.gutter, self.gap)

    def cross_read(self):
        # A hanging headline looks across to the print. Captions continue
        # straight down from the print's left edge rather than under the title.
        left, axis, right = self.split(4/12 if self.photo['width'] > self.photo['height'] else 5/12)
        title = self.text('title', 'cover', left)
        notes = self.facts(right)
        room = self.h - _stack(notes, self.gap) - self.gutter
        plate = self.plate(right, room)
        top = self.y + (room-plate.height)/2
        yield title, self.x, self.y+max(0, top-self.y+plate.height-title.height)
        yield plate, axis, top
        yield from _column(notes, axis, top+plate.height+self.gutter, self.gap)

    def thesis(self):
        # The claim and its context share a spine. Start the smaller evidence
        # column on the claim's first line when its full depth allows it.
        left, axis, right = self.split(7/12)
        title = self.text('title', 'title', left)
        lead = self.text(self.focus, 'cover', left)
        notes = self.facts(right)
        depth = _stack(notes, self.gap)
        head = title.height + self.gutter
        y = self.y + max(0, (self.h-head-max(lead.height, depth))*.42)
        yield title, self.x, y
        yield lead, self.x, y+head
        yield from _column(notes, axis, min(y+head, self.y+self.h-depth), self.gap)

    def conclusion(self):
        # Read across the upper register first, then drop to a long, inset
        # concluding line. Keep the pause elastic rather than drawing a rule.
        left, axis, right = self.split(4/12)
        title = self.text('title', 'heading', left)
        notes = self.facts(right)
        inset = self.pitch if self.cols >= 6 else 0
        lead = self.text(self.focus, 'title', self.w-inset)
        depth = max(title.height, _stack(notes, self.gap))
        spare = self.h-depth-self.gutter-lead.height
        if spare < 0:
            raise _NoRoom('证据与下方主张无法分行容纳')
        top = self.y+spare*.32
        yield title, self.x, top
        yield from _column(notes, axis, top, self.gap)
        yield lead, self.x+inset, top+depth+self.gutter+spare*.42

    def render(self, blocks, primary, reason):
        paper, ink = self.colors['paper'], self.colors['ink']
        accent = self.colors.get('accent', ink)
        if contrast_ratio(accent, paper) < 3:
            accent = ink
        root = E.Element('svg', xmlns='http://www.w3.org/2000/svg', width='1280', height='720',
                         viewBox='0 0 1280 720', lang='zh-CN', **{'data-pptx-page-role': 'content',
                         'font-family': self.fonts.get('body') or self.book['family']})
        E.SubElement(root, 'rect', width='1280', height='720', fill=paper)
        flow = []
        roles = {'title': '标题', 'photo': '原图', self.focus: '主张'}
        for block, x, y in blocks:
            key = block.key
            x, y = round(x, 6), round(y, 6)
            if (x < self.x-.001 or x+block.width > self.x+self.w+.001 or
                    y < self.y-.001 or y+block.height > self.y+self.h+.001):
                raise _NoRoom(f'{key} 超出版心')
            group = E.SubElement(root, 'g', id=key, transform=f'translate({x} {y})')
            zone = dict(role=roles.get(key, '图注' if self.photo else '支撑事实'), newIds=[key],
                        box=[x, y, block.width, block.height], priority='primary' if key == primary else 'support')
            # ppt-master expects root-space bounds even when the children use local coordinates.
            group.set('data-pptx-bounds', ' '.join(map(str, zone['box'])))
            flow.append(zone)
            if key == 'photo':
                E.SubElement(group, 'image', href='asset:'+self.photo['assetId'], x='0', y='0',
                             width=str(block.width), height=str(block.height), preserveAspectRatio='xMidYMid meet')
                continue
            zone.update(contentIds=[key], typeRole='heading' if block.bold else 'body')
            for i, line in enumerate(block.lines):
                baseline = self.pad + block.px*(1+i*self.leading)
                label = E.SubElement(group, 'text', x=str(self.pad), y=f'{baseline:.3f}',
                                     fill=accent if key == primary and block.bold else ink)
                label.attrib.update({'font-family': block.family, 'font-size': f'{block.px:.3f}',
                                     'font-weight': 'bold' if block.bold else 'normal'})
                label.text = line
        return Alternative(svg=E.tostring(root, encoding='unicode'), designExplanation=reason,
                           layoutPlan=dict(flow=flow, compositionReason=reason), visualBlueprint=reason,
                           designChoice=dict(relation=self.relation, layout='custom', reason=reason),
                           assetPlan=dict(mainSource='registered' if self.photo else 'editable', purpose=reason),
                           assetNeeds=[self.photo['assetId']+'：原图与逐条图注对读'] if self.photo else [])


def studies(page, blueprint, contract, book, photo=None, focus=None):
    """Yield independent, editable candidates in reading-path order, without I/O."""
    spread = _Spread(page, blueprint, contract, book, photo, focus)
    if photo is not None:
        if focus is not None:
            raise ValueError('图注试排与主张试排只能选择一项')
        if not all(isfinite(photo[k]) and photo[k] > 0 for k in ('width', 'height')):
            raise ValueError('原图宽高必须为有限正数')
        paths = [('主图旁注', spread.marginalia, 'photo', '先看完整原图，再沿右侧窄栏读标题与注释。'),
                 ('题图横读', spread.cross_read, 'title', '大标题引向右侧原图，沿图的左缘向下核对注释。')]
    else:
        if focus not in spread.copy or focus == 'title' or not spread.notes:
            raise ValueError('无图试排须指定已有主张 focus=bN，并至少保留一条支撑事实')
        paths = [('主张先行', spread.thesis, focus, '标题与大字主张共用左轴，右栏逐条列出依据与限定。'),
                 ('证据先行', spread.conclusion, focus, '从题名横读事实，停顿后以跨栏主张收束。')]
    if len(spread.copy)+int(photo is not None) > 10:
        raise ValueError('逐条分组超出 layoutPlan 的十组容量')
    failures = []
    for name, compose, primary, reason in paths:
        try:
            alt = spread.render(compose(), primary, reason)
        except _NoRoom as exc:
            failures.append(f'{name}：{exc}')
            continue
        yield name, alt
    if len(failures) == len(paths):
        raise ValueError('没有可用试排；'+'；'.join(failures))
