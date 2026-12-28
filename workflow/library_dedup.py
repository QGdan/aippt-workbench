"""按逐页画面相同或整稿相似度至少 99% 归组。只合并直接匹配胜出稿的副本。"""
from collections import defaultdict
from contextlib import closing
from itertools import combinations
import re

from library_visual import check, read_only
from pptflow.resource_labels import STAGE, _stage_changes, checked_records, corrections

REVISION = 'ordered-visual-99/1'
CRITERIA = ('sealed','corrected','roles','resolved','specific','varied','evidence')
REASONS = ('已有完整封存记录','采用收尾修正后的标记','职责明确的页更多','有效字段覆盖更全',
           '具体检索字段更多','逐页说明区分度更高','整套引用的证据页更多')


def quality(records):
    """Equal-length decks only. Count supported fields, never reward a longer free-text answer."""
    metrics = dict.fromkeys(CRITERIA,0)
    distinct = set()
    for p,_,_,payload,tags in records:
        metrics['sealed'] = 1
        for k,values in tags.items():
            if not values:
                continue
            metrics['resolved'] += 1
            if not set(values)-{'other','no-clear-region','none-visible'}:
                continue
            metrics['specific'] += 1
            if p and k=='role':
                metrics['roles'] += 1
            field = payload['labels'][k]
            if not p:
                metrics['evidence'] += len(set(field.get('pages',[])))
            elif k in ('role','relation','visualFootprint','objects','slots'):
                reason = re.sub(r'(?i)(?:P|第)\s*\d+\s*页?|\s+','',field.get('reason',''))
                if reason:
                    distinct.add((k,reason))
    metrics['varied'] = len(distinct)
    return metrics


def _measure(decks, groups, snapshot, stage_path):
    for srcs in groups:
        for src in srcs:
            decks[src]['quality'] = quality(())
    if not stage_path.is_file():
        return {}
    with closing(read_only(stage_path)) as stage:
        manifest,revision,done,_ = _stage_changes(stage,dict(snapshot=snapshot))
        overlay,corrected = corrections(stage_path,manifest,revision)
        for srcs in groups:
            for src in srcs:
                if src not in done:
                    continue
                d = decks[src]
                identity = src,d['rid'],snapshot,manifest
                evidence = {p:(pos,s['hash'],box) for pos,s in enumerate(d['sheets'],1)
                            for p,box in enumerate(s['boxes'],s['first'])}
                d['quality'] = quality(checked_records(stage,identity,evidence,corrected))
                d['quality']['corrected'] = int(src in corrected)
    return dict(selectionManifest=manifest,selectionRevision=revision,closeout=overlay)


def rank(d):
    return (*(-d['quality'][k] for k in CRITERIA),-bool(d.get('packs')),
            -bool(d.get('adaptable')),d['rid'])


def choose(group):
    """A true tie goes to existing native support, then on-demand eligibility and stable Q code."""
    ordered = sorted(group,key=rank)
    winner,runner = ordered[:2]
    reason = next((reason for k,reason in zip(CRITERIA,REASONS)
                   if winner['quality'][k]!=runner['quality'][k]),None)
    if reason is None:
        if bool(winner.get('packs'))!=bool(runner.get('packs')):
            reason = '标记同分，已有同源制作包'
        elif winner.get('adaptable')!=runner.get('adaptable'):
            reason = '标记同分，可按需适配'
        else:
            reason = '标记同分，按稳定编号'
    return winner,reason


def _combine(decks,by_digest,verified,snapshot,stage_path):
    """The highest ranked remaining deck absorbs only its direct matches, never a chain."""
    links = defaultdict(dict)
    for left,right,score in verified:
        a,b = decks[left],decks[right]
        check(99<=score<=100 and a['count']==b['count'] and len(a['pages'])==len(b['pages'])==a['count']
              and [p[:2] for p in a['pages']]==[p[:2] for p in b['pages']], '近重复版本页数、尺寸或分数不符')
        x,y = a['visual_digest'],b['visual_digest']
        links[x][y] = links[y][x] = score
    active = {k:v for k,v in by_digest.items() if k in links or len(v)>1}
    stamp = _measure(decks,list(active.values()),snapshot,stage_path)
    groups = []
    for key in sorted(active,key=lambda k:min(rank(decks[s]) for s in active[k])):
        if key not in active:
            continue
        members = list(active.pop(key))
        for other,score in links[key].items():
            for src in active.pop(other,[]):
                decks[src]['similarity'] = score
                members.append(src)
        if len(members)>1:
            groups.append(members)
    return groups,stamp


def group(decks,snapshot,stage_path=STAGE,*,verified=()):
    """Return only winners. Different presentations with the same cover get a page-level explanation."""
    by_digest = defaultdict(list)
    for src,d in decks.items():
        by_digest[d['visual_digest']].append(src)
        d.update(winner=d['rid'],versions=1,reason='',conflicts=[])
    for sources in by_digest.values():
        first = decks[sources[0]]
        check(all(decks[src]['count']==len(first['pages']) and decks[src]['pages']==first['pages']
                  for src in sources),'摘要一致但实际逐页对照不符')
    groups,stamp = _combine(decks,by_digest,verified,snapshot,stage_path)
    for sources in groups:
        members = [decks[src] for src in sources]
        best,reason = choose(members)
        for d in members:
            if d is not best:
                d['basis'] = ('封面和原序全页像素相同' if d['pages']==best['pages']
                              else f"按原页顺序对照，整套相似度 {d['similarity']:.4f}%")
            d.update(winner=best['rid'],versions=len(members),reason=reason)
    stamp.update(exactRemoved=sum(len(v)-1 for v in by_digest.values()),
                 exportRemoved=len(by_digest)-sum(d['rid']==d['winner'] for d in decks.values()))
    winners = {src:d for src,d in decks.items() if d['rid']==d['winner']}
    covers = defaultdict(list)
    for d in winners.values():
        covers[d['pages'][0]].append(d)
    for members in covers.values():
        for a,b in combinations(members,2):
            diff = [i for i,(p,q) in enumerate(zip(a['pages'],b['pages']),1) if p!=q]
            check(diff or a['count']!=b['count'],'尚有相同稿件')
            for d,other in ((a,b),(b,a)):
                d['conflicts'].append(dict(code='Q'+other['rid'][:10].upper(),
                                           pages=other['count'],different=diff))
    stamp.update(sameCover=sum(len(g)>1 for g in covers.values()),
                 sameLengthCover=sum(sum(v>=2 for v in _length_counts(g)) for g in covers.values()))
    return winners,stamp


def _length_counts(members):
    sizes = defaultdict(int)
    for d in members:
        sizes[d['count']] += 1
    return sizes.values()
