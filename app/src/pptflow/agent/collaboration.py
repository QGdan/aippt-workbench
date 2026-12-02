"""Identify manual changes by object identity and protect them during continuation."""
from contextvars import ContextVar

protected_changes=ContextVar('manual_changes',default=[])
MISSING={'__pptflow_missing_value__':True}
IDENTITIES=('slideId','elementId','assetId','claimId','sourceId','id')


def changed_fields(before,after,path=None):
    path=path or []
    if before==after:return []
    if isinstance(before,dict) and isinstance(after,dict):
        return [change for key in sorted(set(before)|set(after)) if path+[key]!=['deck','revision']
            for change in changed_fields(before.get(key,MISSING),after.get(key,MISSING),path+[key])]
    if isinstance(before,list) and isinstance(after,list):
        key=next((k for k in IDENTITIES if before+after and all(isinstance(v,dict) and k in v for v in before+after)),None)
        if key:
            old={v[key]:v for v in before};new={v[key]:v for v in after}
            return [change for ident in sorted(set(old)|set(new)) for change in changed_fields(
                old.get(ident,MISSING),new.get(ident,MISSING),path+[dict(key=key,value=ident)])]
    return [dict(path=path,value=after)]


def field_value(spec,path):
    value=spec
    for part in path:
        if isinstance(part,dict):
            value=next((v for v in value if isinstance(v,dict) and v.get(part['key'])==part['value']),MISSING) if isinstance(value,list) else MISSING
        else:value=value.get(part,MISSING) if isinstance(value,dict) else MISSING
    return value


def protect(candidate):
    if any(field_value(candidate,c['path'])!=c['value'] for c in protected_changes.get()):
        raise ValueError('候选修改涉及暂停期间的人工改稿，未发布。请保留人工修改并调整其他对象。')
