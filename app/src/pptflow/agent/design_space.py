"""Compare content-preserving slot layouts using measured PowerPoint type."""
import re
from .type_scale import advance

TOKEN = re.compile(r'(?:不超过|不低于|上限|约|至少|最多)?\d+(?:[.,—–-]\d+)*(?:[ 　]?(?:万元|亿元|元|[%％]|周|件|人|月|日|年|倍|天|小时))?|[a-zA-Z]+|.')
LIMIT = re.compile(r'不超过|上限|至少|最多|未批|待批|尚未|仅限|预计|预测|截至|不含|样本|口径|约\d')


def measure(book, text, role, width):
    pt = book['typePt'][role]
    bold = role in ('cover', 'title', 'heading', 'number')
    def size(value):
        return advance(value, pt, book['family'], bold)
    lines, widest = [], 0
    for para in text.split('\n'):
        chunks = []
        for token in TOKEN.findall(para):
            if chunks and (token in '，。；、：！？）】》」』”’' or chunks[-1][-1] in '（【《「『“‘'):
                chunks[-1] += token
            else:
                chunks.append(token)
        line = ''
        for token in chunks:
            length = size(token)
            if length is None:
                return dict(status='unknown', pt=pt)
            widest = max(widest, length)
            if line and size(line+token) > width:
                lines.append(line)
                line = ''
            line += token
        lines.append(line)
    height = len(lines)*pt*4/3*book['spacing']['leading']
    return dict(status='measured', pt=pt, lines=lines, minWidth=widest, height=round(height, 1))


def content(page):
    rows = []
    for i, text in enumerate(page.get('bullets', []), 1):
        label, sep, tail = text.partition('：')
        fields = {}
        if sep:
            for part in re.split('[；;]', tail):
                pair = re.fullmatch(r'\s*([^=：:]+?)\s*[=：:]\s*(.+)', part)
                if not pair or pair[1] in fields:
                    fields = {}
                    break
                fields[pair[1]] = pair[2]
        rows.append(dict(id=f'b{i}', text=text, label=label, fields=fields,
                         keep=bool(LIMIT.search(text)), sources=page.get('sourceIds', [])))
    return rows


def comparable(rows):
    return (len(rows) > 1 and bool(rows[0]['fields']) and
            len({r['label'] for r in rows}) == len(rows) and
            all(r['fields'].keys() == rows[0]['fields'].keys() for r in rows))


def trial(book, page, relation, name, rows, detail):
    grid = book['grids'][name]
    space = book['spacing']
    gap, pad = space['gutter'], space['inset']
    slots, risks = [], []

    def area(key):
        x,y,w,h = grid[key]
        return [round(x*12.8), round(y*7.2), round(w*12.8), round(h*7.2)]

    def add(cid, text, role, box, field=''):
        x,y,w,h = box
        result = measure(book, text, role, w-2*pad)
        if result['status'] == 'unknown':
            risks.append('字体缺失，容量未知')
        else:
            if result['minWidth'] > w-2*pad:
                risks.append(cid+' 词组超宽')
            if result['height'] > h-2*pad:
                risks.append(cid+' 需要扩高或重新分组')
        slots.append(dict(contentId=cid, field=field, box=box, role=role, **result))

    add('title', page['title'], 'cover' if relation=='cover' else 'title', area('title'))
    zone = next(k for k in ('items','support','reading','detail','evidence','inputs') if k in grid)
    x,y,w,h = area(zone)
    count = len(rows)
    if name == 'matrix':
        keys = list(rows[0]['fields'])
        cw, rh = w//(count+1), h//(len(keys)+1)
        for j, key in enumerate(keys, 1):
            add('field', key, 'heading', [x,y+j*rh,cw,rh], key)
        for i, row in enumerate(rows, 1):
            add(row['id'], row['label'], 'heading', [x+i*cw,y,cw,rh])
            for j, key in enumerate(keys, 1):
                add(row['id'], row['fields'][key], 'body', [x+i*cw,y+j*rh,cw,rh], key)
    elif count:
        horizontal = name == 'columns'
        cw = (w-gap*(count-1))//count if horizontal else w
        rh = h if horizontal else (h-space['group']*(count-1))//count
        for i, row in enumerate(rows):
            left = x+i*(cw+gap) if horizontal else x
            top = y if horizontal else y+i*(rh+space['group'])
            add(row['id'], row['text'], 'body', [left,top,cw,rh])
    result = dict(risks=list(dict.fromkeys(risks)), slotCount=len(slots),
                  status='unknown' if any(s['status']=='unknown' for s in slots) else 'measured')
    if detail:
        result.update(slots=slots, zonesPercent=grid)
    return result


def review(book, flow, rows, title, relation):
    by_id = {r['id']:r for r in rows}
    by_id['title'] = dict(text=title)
    bindings, warnings, used = [], [], set()
    margin = book['spacing']['margin']
    aligned = []
    for group in flow:
        box = group.get('box')
        ids = group.get('contentIds', [])
        if not ids:
            continue
        if box:
            x,y,w,h = box
            if min(x,y,1280-x-w,720-y-h) < margin:
                warnings.append(group['role']+' 复核文字距页边是否足够')
            for left,top,width,height in aligned:
                if (0 < abs(left-x) < book['spacing']['inset'] and
                        (top+height <= y or y+h <= top)):
                    warnings.append(group['role']+' 左缘近似对齐，复核共用基线')
                if (0 < abs(top-y) < book['spacing']['inset'] and
                        (left+width <= x or x+w <= left)):
                    warnings.append(group['role']+' 上沿近似对齐，复核同排起点')
            aligned.append(box)
        role = group.get('typeRole') or {'primary':'heading','qualification':'qualification'}.get(group.get('priority'), 'body')
        need = 0
        for cid in ids:
            if cid not in by_id:
                raise ValueError('未知内容 ID '+cid)
            used.add(cid)
            actual = ('cover' if relation=='cover' else 'title') if cid=='title' else role
            entry = dict(contentId=cid, role=actual, newIds=group.get('newIds', []),
                         sourceIds=group.get('sourceIds', []), box=box)
            if box:
                result = measure(book, by_id[cid]['text'], actual, box[2]-2*book['spacing']['inset'])
                entry.update(result)
                if result['status']=='unknown':
                    warnings.append('未实测 '+cid)
                else:
                    need += result['height']
                    if result['minWidth']+2*book['spacing']['inset'] > box[2]:
                        warnings.append(cid+' 需扩宽，保留完整单位')
            else:
                entry['status'] = 'native-fit-required'
            bindings.append(entry)
        if box and need + 2*book['spacing']['inset'] + (len(ids)-1)*book['spacing']['group'] > box[3]:
            warnings.append(group['role']+' 按顺序叠排超高')
    return dict(bindings=bindings, unbound=sorted(set(by_id)-used), warnings=warnings)
