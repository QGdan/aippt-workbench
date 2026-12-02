"""Remove duplicated status labels without shortening factual limitations."""
import re


def compact_footer(base,labels=()):
    parts=[]
    for value in (base,*labels):
        for part in re.split(r'[|｜;；]',value):
            part=part.strip()
            prefix=re.match(r'^(草稿|初稿)\s*[·:：]\s*(.*)',part)
            if prefix:parts.append(prefix[1]);part=prefix[2]
            if part:parts.append(part)
    pending=any(re.search(r'未(?:独立)?核(?:验|实|查)|未经核验|尚未核(?:验|实|查)|待核对',p) for p in parts if p!='资料待核对')
    status= pending or '资料待核对' in parts or any(re.match(r'^(推断|假设|示例|待核对)[:：]',p) for p in parts)
    result=[];seen={};qualified=set();draft_seen=False
    for part in parts:
        if part in ('草稿','初稿'):
            if status or draft_seen:continue
            draft_seen=True
        if pending and part=='资料待核对':continue
        key=re.sub(r'[\s·:：，,。]','',part)
        typed=re.match(r'^(推断|假设|示例|待核对)[:：](.+)',part)
        if typed:
            body=re.sub(r'[\s·:：，,。]','',typed[2]);qualified.add(body)
            if body in seen:result[seen[body]]=part;seen[key]=seen[body];continue
        elif key in qualified:continue
        if key not in seen:seen[key]=len(result);result.append(part)
    return ' · '.join(result) or base.strip()
