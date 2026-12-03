"""Minimal stdio MCP adapter for a workbench-owned PPT tool session."""
import json
import os
import sys
from urllib import request,parse
from . import __version__


def serve_stdio(url):
    endpoint=parse.urlsplit(url)
    if endpoint.scheme!='http' or endpoint.hostname not in ('127.0.0.1','localhost','::1'):
        raise ValueError('PPT MCP session must be on loopback')
    token=os.environ['PPTFLOW_CODEX_TOKEN']
    opener=request.build_opener(request.ProxyHandler({}))
    for line in sys.stdin:
        message=None
        try:
            message=json.loads(line);method=message.get('method')
            if 'id' not in message:continue
            if method=='initialize':
                version=message.get('params',{}).get('protocolVersion','2025-06-18')
                if version not in ('2024-11-05','2025-03-26','2025-06-18'):version='2025-06-18'
                result=dict(protocolVersion=version,capabilities=dict(tools={}),serverInfo=dict(name='pptflow',version=__version__))
            elif method=='ping':result={}
            elif method in ('resources/list','prompts/list'):result={method.split('/')[0]:[]}
            elif method in ('tools/list','tools/call'):
                call=request.Request(url+'/mcp',data=json.dumps(message,ensure_ascii=False).encode(),
                    headers={'Content-Type':'application/json','Authorization':'Bearer '+token})
                with opener.open(call,timeout=600) as response:result=json.load(response)
            else:
                print(json.dumps(dict(jsonrpc='2.0',id=message['id'],error=dict(code=-32601,message='Unknown method'))),flush=True);continue
            output=dict(jsonrpc='2.0',id=message['id'],result=result)
        except Exception as exc:
            output=dict(jsonrpc='2.0',id=message.get('id') if isinstance(message,dict) else None,
                error=dict(code=-32603,message=str(exc)))
        print(json.dumps(output,ensure_ascii=False),flush=True)
