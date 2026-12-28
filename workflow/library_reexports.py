"""按同页数、同顺序的完整页图核对近重复。复用已发布总览，不留切图。"""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import combinations
import json

import cv2
import numpy as np

from library_visual import check

METHOD = 'ordered-visual-99/1'
MAX_DECK = .01
MAX_PAGE = .05


def digest(value):
    return sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def code(deck):
    return 'Q'+deck['rid'][:10].upper()


def pages(deck,base):
    for sheet in deck['sheets']:
        path = (base/sheet['path']).resolve()
        check(path.is_relative_to(base),'总览超出登记目录')
        data = path.read_bytes()
        check(sha256(data).hexdigest()==sheet['hash'],'总览已变更')
        img = cv2.imdecode(np.frombuffer(data,np.uint8),cv2.IMREAD_COLOR | cv2.IMREAD_IGNORE_ORIENTATION)
        for x,y,w,h in sheet['boxes']:
            yield img[y:y+h,x:x+w]


def page_error(a,b):
    """Average the largest colour channel change per pixel. Do not favour a large cover."""
    delta = cv2.absdiff(a,b)
    blue,green,red = cv2.split(delta)
    return cv2.mean(cv2.max(cv2.max(blue,green),red))[0]/255


def qualifies(errors):
    return bool(errors) and max(errors)<=MAX_PAGE and sum(errors)/len(errors)<=MAX_DECK


def compare(decks,base,workers,samples=None):
    """Small area averages only shortlist. The decision uses all original pixels in sequence."""
    def reduce(deck):
        return np.stack([cv2.resize(page,(48,27),interpolation=cv2.INTER_AREA)
                         for page in pages(deck,base)])
    def verify(pair):
        a,b = pair
        left,right = decks[a],decks[b]
        errors = [page_error(x,y) for x,y in zip(pages(left,base),pages(right,base),strict=True)]
        if not qualifies(errors):
            return None
        return dict(sources=[a,b],codes=[code(left),code(right)],pages=len(errors),
                    visuals=[left['visual_digest'],right['visual_digest']],
                    similarity=round(100*(1-sum(errors)/len(errors)),6),
                    weakest=round(100*(1-max(errors)),6),page=errors.index(max(errors))+1)
    pairs = exact = 0
    short,groups = [],defaultdict(list)
    with ThreadPoolExecutor(workers) as pool:
        if samples is None:
            samples = dict(zip(decks,pool.map(reduce,decks.values()),strict=True))
        for key,d in decks.items():
            groups[d['count']].append(key)
        for group in groups.values():
            for a,b in combinations(group,2):
                pairs += 1
                if decks[a]['visual_digest']==decks[b]['visual_digest']:
                    exact += 1
                    continue
                x,y = samples[a],samples[b]
                # Allow one intensity level for rounding when averaging each cell.
                if cv2.norm(x[0],y[0],cv2.NORM_L1)>(255*MAX_PAGE+1)*x[0].size:
                    continue
                if cv2.norm(x.reshape(-1,48,3),y.reshape(-1,48,3),cv2.NORM_L1)>(255*MAX_DECK+1)*x.size:
                    continue
                if [p[:2] for p in decks[a]['pages']] == [p[:2] for p in decks[b]['pages']]:
                    short.append((a,b))
        print('同页数对照',pairs,'全页相同',exact,'复核近似总览',len(short),flush=True)
        matches = [v for v in pool.map(verify,short) if v]
    return dict(sameLengthPairs=pairs,exactPairs=exact,candidates=len(short),pairs=matches)


def load_verified(decks,snapshot,path,base,workers=4,*,samples=None):
    """Bind cached comparisons to current source hashes and all ordered page digests."""
    identity = digest(sorted((src,code(d),d['visual_digest']) for src,d in decks.items()))
    receipt = json.loads(path.read_bytes()) if path.is_file() else {}
    if (receipt.get('method')!=METHOD or receipt.get('snapshot')!=snapshot or
            receipt.get('identity')!=identity or receipt.get('digest')!=digest(receipt.get('result'))):
        result = compare(decks,base,workers,samples)
        receipt = dict(method=METHOD,snapshot=snapshot,identity=identity,result=result,digest=digest(result))
        temp = path.with_suffix('.pending')
        temp.write_text(json.dumps(receipt,indent=2,ensure_ascii=False),encoding='utf-8')
        temp.replace(path)
    result = receipt['result']
    confirmed = []
    for row in result['pairs']:
        a,b = row['sources']
        left,right = decks[a],decks[b]
        check(row['visuals']==[left['visual_digest'],right['visual_digest']] and
              row['pages']==left['count']==right['count'] and row['similarity']>=99 and row['weakest']>=95,
              '复核结论与当前总览不符')
        confirmed.append((a,b,row['similarity']))
    return confirmed,dict(reviewDigest=receipt['digest'],sameLengthPairs=result['sameLengthPairs'],
                          reviewedPairs=result['candidates'],confirmedPairs=len(confirmed))
