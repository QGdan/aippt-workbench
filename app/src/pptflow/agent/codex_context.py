"""Bounded, lossless reads for CLI tool-output limits; no silent truncation."""
import json

CONTEXT_BYTES=4000

def context_part(kind,value,offset=0):
    raw=json.dumps(value,ensure_ascii=False,separators=(',',':')).encode('utf-8')
    if not 0<=offset<=len(raw):raise ValueError('Context offset is outside the saved content')
    try:raw[:offset].decode('utf-8')
    except UnicodeDecodeError:raise ValueError('Use the exact nextOffset returned by the previous context part')
    if not offset and len(raw)<=CONTEXT_BYTES:return value
    text=raw[offset:offset+CONTEXT_BYTES].decode('utf-8',errors='ignore');end=offset+len(text.encode('utf-8'))
    return dict(kind=kind,format='json-fragment',offset=offset,totalBytes=len(raw),nextOffset=end if end<len(raw) else None,text=text)
