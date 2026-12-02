"""CLI client for the one running workbench, sharing its connections and executor."""
import json
from pathlib import Path
import time
from urllib import request,parse,error
from uuid import uuid4


def run_client(args):
    base=args.url.rstrip('/')+'/'
    if parse.urlsplit(base).hostname not in ('127.0.0.1','localhost','::1'):raise ValueError('Agent CLI 仅连接本机工作台')
    if args.project:
        name=Path(args.project).resolve().name
        if len(name)==32 and all(c in '0123456789abcdef' for c in name):base=base.split('/p/')[0].rstrip('/')+'/p/'+name+'/'
    opener=request.build_opener(request.ProxyHandler({}))
    def call(route,body=None,token=None):
        headers={'X-Pptflow':'workbench','Content-Type':'application/json'}
        if token:headers['X-Project-Token']=token
        if args.request_id:headers['X-Request-ID']=args.request_id
        try:
            with opener.open(request.Request(base+route,json.dumps(body,ensure_ascii=False).encode() if body is not None else None,headers),timeout=30) as response:return json.load(response)
        except error.HTTPError as exc:
            try:message=json.load(exc).get('error','工作台请求失败')
            except ValueError:message='工作台请求失败'
            raise ValueError(message) from exc
    state=call('api/state')
    if args.project and state['project']!=Path(args.project).resolve().name:raise ValueError('项目与当前工作台 URL 不一致，请使用该项目地址 --url')
    if args.agent_action=='start':
        if not args.request:raise ValueError('start 需要 --request JSON 文件')
        args.request_id=args.request_id or uuid4().hex
        result=call('api/agent',json.loads(Path(args.request).read_text(encoding='utf-8-sig')),state['token'])
    else:
        if not args.run:raise ValueError('此命令需要 --run')
        route='api/agent/runs/'+args.run
        task=call(route)
        if args.agent_action=='status':return dict(task=task,summary=call(route+'/summary'))
        if args.agent_action=='deliverables':return call(route+'/deliverables')
        if args.agent_action=='continue':
            args.request_id=args.request_id or uuid4().hex
            result=call(route+'/continue',dict(revision=task['revision'],projectToken=state['token']),state['token'])
        else:
            body=dict(action=args.agent_action,revision=task['revision'])
            if args.agent_action=='extend':body['additionalTurns']=args.additional_turns
            result=call(route+'/control',body,state['token'])
    if args.wait:
        while result['status']=='running':
            time.sleep(1)
            result=call('api/agent/runs/'+result['id'])
        return dict(task=result,summary=call('api/agent/runs/'+result['id']+'/summary'))
    return result
