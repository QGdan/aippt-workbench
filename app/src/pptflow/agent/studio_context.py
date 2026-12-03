"""Focused upstream references and source passages for new studio tasks."""
from hashlib import sha256
from pathlib import Path
import re,json
from lxml import etree as E
from ..runtime import APP
from ..planning.pages import terms

REFERENCES = APP / 'vendor/ppt-master/references'


def selected_reference(name, headings=None):
    original = (REFERENCES / name).read_bytes()
    text = original.decode('utf-8').replace('\r\n','\n')
    if headings:
        marks = list(re.finditer(r'^## (.+)$', text, re.M))
        selected = [text[m.start():marks[i+1].start() if i+1 < len(marks) else len(text)]
                    for i, m in enumerate(marks) if m[1] in headings]
        if len(selected) != len(headings):
            raise ValueError('上游参考章节已变化：' + name)
        text = '\n\n'.join(selected)
    return dict(source='references/' + name, sourceSha256=sha256(original).hexdigest(),
                sections=headings or ['full'], textSha256=sha256(text.encode()).hexdigest(), text=text)


def authoring_methods(style, *, workspace=False, images=False, data=False):
    methods = dict(
        executor=selected_reference('executor-base.md', ['Page Expression Core', '4. Icon Usage', '5. Font Usage']),
        shape=selected_reference('native-shape-authoring.md', ['1. Contour Selection and Materialization Gate', '4. Atomic Fragment Contract', '5. Boundaries']),
        visualStyle=selected_reference('visual-styles/' + style + '.md'))
    if workspace:
        methods['structure'] = selected_reference('pptx-structure-interface.md', ['1. PPTX Structure Routing', '2. Explicit PPTX Master / Layout / Placeholder Metadata'])
    if images:
        methods['image'] = selected_reference('executor-image.md')
    if data:
        methods['data'] = selected_reference('native-data-interface.md', ['2. PowerPoint-Native Chart / Table Replacement Markers (Opt-in)'])
    return methods


def review_methods():
    return dict(visualReview=selected_reference('visual-review.md', [
        '§1 Hard rules (fix every hit)', '§2 Soft rules (act only when clearly bad)',
        "§3 Don't-touch", '§7 Renderer expectations']))


def page_direction(direction, slide_id):
    return {**{key: value for key, value in direction.items() if key != 'pages'},
            'pages': [page for page in direction['pages'] if page['slideId'] == slide_id]}


def deck_outline(outline):
    return dict(title=outline['title'], narrative=outline.get('narrative', ''),
                pages=[dict(slideId=p['slideId'], title=p['title'], objective=p['objective']) for p in outline['pages']])


def previous_pages(pages):
    result = []
    for page in pages:
        svg = E.fromstring(page['svg'].encode(), E.XMLParser(resolve_entities=False, no_network=True))
        modules = [dict(id=n.get('id'), bounds=n.get('data-pptx-bounds'))
                   for n in svg if n.get('data-pptx-bounds')]
        result.append(dict(slideId=page['slideId'], modules=modules[:12],
                           visibleText=' '.join(svg.itertext())[:500]))
    return result


def source_lookup(spec, queries, allowed_sources):
    """Return exact original text, or an explicit miss; never infer a quotation."""
    sources = {s['sourceId']: s for s in spec.get('sources', [])}
    result = []
    for query in queries:
        source_id = query['sourceId']; block_id = query.get('blockId')
        answer = dict(query=query, status='not_found', passages=[])
        if source_id not in allowed_sources:
            answer['reason'] = '来源不属于本页冻结证据范围'
            result.append(answer); continue
        document = next((d for d in spec['documents'] if d['sourceId'] == source_id), None)
        candidates = []
        tokens = terms(query['query'])
        for block in (document or {}).get('blocks', []):
            if block_id and block['blockId'] != block_id:
                continue
            text = block.get('text', '')
            for offset in range(0, len(text), 1200):
                excerpt = text[offset:offset+1800]
                candidates.append((len(tokens & terms(excerpt)), block, offset, excerpt))
        candidates.sort(key=lambda item: item[0], reverse=True)
        if candidates and candidates[0][0] > 0:
            _, block, offset, excerpt = candidates[0]
            source = sources.get(source_id, {})
            answer.update(status='found', passages=[dict(sourceId=source_id,
                sourceName=Path(source.get('path', source_id)).name, sourceSha256=source.get('sha256'),
                blockId=block['blockId'], locator={k:v for k,v in block['locator'].items() if v is not None},
                characterOffset=offset, text=excerpt)])
        result.append(answer)
    return result


def shared_source_lookups(evidence,reads,scope):
    """Reuse only host-returned passages from sources frozen for each target page."""
    pool=[r for values in reads.values() for r in values if r['status']=='found']
    result={}
    for ident in scope:
        allowed={d['sourceId'] for d in evidence['pages'][ident]}
        selected=[];seen=set()
        for reading in [*reads.get(ident,[]),*pool]:
            if reading['query']['sourceId'] not in allowed:continue
            key=json.dumps(reading,ensure_ascii=False,sort_keys=True)
            if key not in seen:selected.append(reading);seen.add(key)
        result[ident]=selected
    return result
