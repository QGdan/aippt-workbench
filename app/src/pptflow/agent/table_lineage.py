"""Attest source-backed native tables at the template publication boundary only."""
from decimal import Decimal
from hashlib import sha256 as digest
import json
import re
from unicodedata import normalize

from ..contracts import contained
from ..ingest.tabular import read_tables
from ..runtime import sha256
from .data_mapping import CellMap, resolve_map


def fail(sid, reason):
    raise ValueError(f'TABLE_SOURCE_BINDING: {sid} {reason}')


def publication_table(page, selection, receipt, authored):
    sid = page['slideId']
    saved = receipt.get('layoutSelection') or {}
    slot = selection.get('nativeContentBinding') or {}
    old = saved.get('nativeContentBinding') or {}
    if not (any(s.get('outputKind') == 'table' for s in (slot, old)) or
            any((s.get('nativeContentBinding') or s.get('nativeTableDemand')) and s.get('localOverlayKind') == 'table' for s in (selection, saved))):
        return None
    if (selection != saved or selection.get('localOverlayKind') != 'table' or
            selection.get('dataRole') != 'table' or selection.get('preserveSourcePage') is not True or
            slot.get('outputKind') != 'table' or slot.get('sourceKind') != 'chart' or
            slot.get('animationPolicy') != 'whole-object-only' or type(slot.get('shapeId')) is not int or
            slot['shapeId'] <= 0 or type(slot.get('sourceSlide')) is not int or slot['sourceSlide'] <= 0 or
            slot.get('sourceSlide') != selection.get('sourceSlide') or slot.get('sourceSlide') != receipt.get('sourceSlide') or
            receipt.get('slideId') != sid or authored.get('slideId', sid) != sid or selection.get('nativeChartBinding')):
        fail(sid, '找不到同一冻结页、原框和制作收据')
    def tables(row):
        return [o for o in (row.get('nativeObjects') or []) if o.get('kind') in ('chart','table')]
    actual, recorded = tables(authored), tables(receipt)
    if len(actual) != 1 or actual != recorded or actual[0].get('kind') != 'table':
        fail(sid, '冻结原框与作者的唯一原生表不一致')
    item = actual[0]
    if not item.get('id') or not item.get('dataRef') or not page.get('sourceIds'):
        fail(sid, '原生表缺少作者对象、数据集或冻结页资料来源')
    demand = selection.get('nativeTableDemand') or {}
    if not all(demand.get(k) for k in ('sourceId','sourceRange','gridRows','gridColumns','rowsDigest')) or type(demand.get('appendTotal')) is not bool:
        fail(sid, '原生表缺少冻结的源表范围、行列或合计口径')
    return dict(shapeId=slot['shapeId'], sourceSlide=slot['sourceSlide'], dataRef=item['dataRef'], demand=demand,
                objectId=item['id'], tableHeaders=item.get('tableHeaders', []), tableTotal=item.get('tableTotal', False),
                includePeriod=item.get('includePeriod', True), categoryLabel=item.get('categoryLabel',''),
                sourceIds=page['sourceIds'], headerContext=page.get('visualSuggestion',''))


def _dataset(root, spec, ref, allowed, demand):
    """Re-resolve the exact registered cells, including the dataset ID bound to source bytes."""
    from openpyxl.utils.cell import range_boundaries
    data, = [d for d in spec['datasets'] if d['datasetId'] == ref]
    refs = data['sourceRefs']
    source_id = refs[0]['sourceId']
    if source_id not in allowed or source_id != demand['sourceId']: raise ValueError('数据集不属于此冻结页指定的表格资料')
    src, = [s for s in spec['sources'] if s['sourceId'] == source_id]
    path = contained(root,src['path'])
    if sha256(path) != src['sha256']: raise ValueError('原始资料的内容版本已变化')
    n = len(data['series'])
    if not n or len(refs) != 2*n + 1 + bool(data.get('period')): raise ValueError('来源行列定位不完整')
    sheet = refs[0].get('sheet')
    if any(r['sourceId'] != source_id or r.get('sheet') != sheet for r in refs):
        raise ValueError('来源工作表不一致')
    columns = [range_boundaries(r['cell']) for r in refs[:n+1]]
    header = range_boundaries(refs[n+1]['cell'])[1]
    c, first, _, last = columns[0]
    left, top, right, bottom = range_boundaries(demand['sourceRange'])
    mapped = [col[0] for col in columns]
    if data.get('period'): mapped.append(range_boundaries(refs[-1]['cell'])[0])
    if (mapped != list(range(left,right+1)) or (header,first,last) != (top,top+1,bottom)):
        raise ValueError('数据集选区、列序或表头行与冻结来源范围不符')
    source_tables = read_tables(path)
    source_table, = [t for t in source_tables if t['sheet'] == sheet]
    raw = [[str(v) if v is not None else '' for v in row[left-1:right]] for row in source_table['rows'][top-1:bottom]]
    if digest(json.dumps(raw,ensure_ascii=False,separators=(',',':')).encode()).hexdigest() != demand['rowsDigest']:
        raise ValueError('冻结的原始表格内容与当前资料不同')
    resolved = resolve_map(CellMap(sourceId=source_id,sheet=sheet,headerRow=header,firstDataRow=first,lastDataRow=last,
                                   categoryColumn=c,valueColumns=[col[0] for col in columns[1:]],
                                   unit=data.get('unit',''),period=data.get('period')),src,source_tables,1)
    # Normalize defaults in project files committed by older versions, not any source values.
    from ..contracts import Dataset
    if resolved != Dataset.model_validate(data).model_dump(mode='json'):
        raise ValueError('重新读取的元数据、类别、系列、顺序或值与登记数据集不符')
    return resolved, src


def _unit(header):
    value = normalize('NFKC',header).strip()
    suffix = re.search(r'\(([^()]+)\)$',value)
    if suffix: return suffix.group(1).strip()
    known = ('人民币万元','亿元','万元','千元','元','百分点','%','万人次','人次','万人','人','万份','千份','份','万件','件')
    for unit in known:
        if value == unit: return unit
        if value.endswith(unit):
            prefix = value[:-len(unit)]
            if prefix.endswith(('金额','预算','费用','成本','额度','支出','收入','数量','人数','计数','/',' ')):
                return unit
    return ''


def _verify(root,spec,slide,promise,sid):
    demand = promise['demand']
    data, src = _dataset(root,spec,promise['dataRef'],promise['sourceIds'],demand)
    matches = [shape for shape in slide.shapes if shape.shape_id == promise['shapeId']]
    if len(matches) != 1 or not matches[0].has_table:
        fail(sid,'冻结的原框并非唯一顶层原生表格')
    shape = matches[0]
    if any(cell.is_merge_origin or cell.is_spanned for cell in shape.table.iter_cells()):
        fail(sid,'承诺来源的原生表不能使用合并单元格')
    actual = [[cell.text for cell in row.cells] for row in shape.table.rows]
    if (len(actual) != demand['gridRows'] or len(actual[0]) != demand['gridColumns'] or
            promise['tableTotal'] != demand['appendTotal']):
        fail(sid,'原生表格与冻结行列数或合计口径不符')
    series = data['series']; period = [data['period']] if promise['includePeriod'] and data.get('period') else []
    base_headers = [data.get('categoryLabel') or '类别',*[s['name'] for s in series],*(['报告期'] if period else [])]
    headers = promise['tableHeaders'] or [promise['categoryLabel'] or base_headers[0],*base_headers[1:]]
    if len(headers) != len(base_headers) or actual[0] != headers:
        fail(sid,'原生表头及列顺序与此制作收据不符')
    units = [data.get('unit') or _unit(s['name']) for s in series]
    if headers != base_headers:
        # Only a complete, ordered header sequence explicitly present in the approved direction is an alias.
        compact = lambda v: re.sub(r'\s+', '',normalize('NFKC',v))
        context = compact(promise['headerContext'])
        wrapped = (('“','”'),('「','」'),('‘','’'),('"','"'),("'", "'"))
        if not any(left+sep.join(map(compact,headers))+right in context
                   for sep in ('/', '、', ',', '|') for left,right in wrapped):
            fail(sid,'显示表头与源列不同且不在冻结大纲指定的表头序列内')
        if any(headers[i+1] != s['name'] and (not units[i] or _unit(headers[i+1]) != units[i]) for i,s in enumerate(series)):
            fail(sid,'显示表头与来源数值单位不一致')
    def display(value):
        d = Decimal(str(value))
        return str(int(d)) if d == d.to_integral_value() else str(d)
    expected = [headers]
    for i,cat in enumerate(data['categories']):
        expected.append([cat,*[display(s['values'][i]) for s in series],*period])
    total = None
    if promise['tableTotal']:
        expected.append(['合计',*[display(sum(Decimal(str(v)) for v in s['values'])) for s in series],*period])
        total = dict(tableRow=len(expected),formula='SUM',isSourceRecord=False)
    if actual != expected: fail(sid,'原始分类、逐行数值、单位或计算合计不符')
    proof = dict(dataRef=promise['dataRef'],sourceSlide=promise['sourceSlide'],frameId=shape.shape_id,
                 objectId=promise['objectId'],sourceRows=len(data['categories']),sourceRefs=data['sourceRefs'],
                 sourceFileSha256=src['sha256'],sourceRange=demand['sourceRange'],sourceRowsSha256=demand['rowsDigest'],
                 sourceHeaders=base_headers,displayHeaders=headers,units=units)
    if total: proof['derivedTotal'] = total
    return proof


def verified_tables(root,spec,presentation,identities,promises):
    if not promises: return {}
    ids = [p['slideId'] for p in (identities or [])]
    if len(set(ids)) != len(ids) or not set(promises).issubset(ids):
        fail('?', '冻结来源不属于当前发布页')
    verified = {}
    for sid,promise in promises.items():
        try: verified[sid] = _verify(root,spec,presentation.slides[ids.index(sid)],promise,sid)
        except (ValueError, KeyError, IndexError, TypeError, OSError) as exc:
            if str(exc).startswith('TABLE_SOURCE_BINDING:'): raise
            raise ValueError(f'TABLE_SOURCE_BINDING: {sid} {exc}') from exc
    return verified


def source_still_current(root,spec,snapshot,proof):
    ref = proof['dataRef']
    data = next((d for d in spec['datasets'] if d['datasetId'] == ref),None)
    old = next((d for d in snapshot['datasets'] if d['datasetId'] == ref),None)
    src = next((s for s in spec['sources'] if s['sourceId'] == proof['sourceRefs'][0]['sourceId']),None)
    if not src or data is None or data != old or src['sha256'] != proof['sourceFileSha256']: return False
    try: return sha256(contained(root,src['path'])) == src['sha256']
    except (OSError, ValueError): return False
