"""One-factor request diagnostics using a saved task and the current model session."""
import json
from pathlib import Path
import time
from typing import Literal
from urllib import error,parse
from uuid import uuid4

from pydantic import Field
from ..contracts import Model
from ..runtime import read_json,write_json
from .text import ProviderConfig,send_model,extract_output,http_failure,transport_failure,retry_delay


class DiagnosticRequest(Model):
    runId: str = Field(pattern=r'^[0-9a-f]{32}$')
    turn: int = Field(default=1,ge=1,le=12)
    variant: Literal['baseline','limit-512','no-json-mode','json-instruction','cache-layout']
    layout: Literal['legacy','ordered','segmented','native-tools']='legacy'
    group: str=Field(default='cache-probe',pattern=r'^[A-Za-z0-9_-]{1,40}$')
    sample: int=Field(default=0,ge=0,le=20)


def diagnose(session,bench,data):
    args=DiagnosticRequest.model_validate_json(data)
    if args.variant=='cache-layout':
        from .cache_probe import diagnose_cache
        return diagnose_cache(session,bench,args)
    task=bench.store.get(bench.root,args.runId)
    metadata,_=bench.store.request(bench.root,args.runId)
    source=bench.root/'ai-runs'/args.runId/f'turn-{args.turn:02d}'/'decision/request.json'
    original=read_json(source)
    config,key=session.credentials()
    if config!=metadata['model']:raise ValueError('请使用该保存任务对应的网页模型连接')
    config=ProviderConfig.model_validate(config)
    payload=dict(original['payload'])
    # These are diagnostics only; frozen task inputs and current settings stay untouched.
    if args.variant=='limit-512':
        payload['max_output_tokens' if config.protocol=='responses' else 'max_completion_tokens']=512
    elif args.variant=='no-json-mode':
        payload.pop('response_format',None);payload.pop('text',None)
    elif args.variant=='json-instruction':
        directive='\nReturn ONLY one valid JSON object matching outputSchema. Do not include Markdown fences or commentary.'
        if config.protocol=='responses':payload['instructions']+=directive
        else:
            payload['messages']=[dict(message) for message in payload['messages']]
            payload['messages'][0]['content']+=directive
    dest=bench.root/'provider-diagnostics'/uuid4().hex;dest.mkdir(parents=True)
    write_json(dest/'request.json',dict(sourceRunId=args.runId,variant=args.variant,endpoint=config.endpoint,protocol=config.protocol,payload=payload))
    started=time.perf_counter();report=dict(id=dest.name,variant=args.variant,model=config.model,protocol=config.protocol,sourceRunId=task['id'])
    try:
        body,status,rid=send_model(config,payload,key,config.timeoutSeconds)
        report.update(httpStatus=status,requestId=rid,status='received')
    except error.HTTPError as exc:
        body=exc.read().decode('utf-8',errors='replace');failure=http_failure(exc)
        report.update(status='http_error',**failure.details())
        delay=retry_delay(exc.headers,body)
        if delay:report['retryAt']=time.time()+delay
        exc.close()
    except (OSError,TimeoutError) as exc:
        body='';report.update(status='transport_error',**transport_failure(exc,config.endpoint).details())
    if key:body=body.replace(key,'[REDACTED]')
    (dest/'response.txt').write_text(body,encoding='utf-8')
    if report['status']=='received':
        try:
            raw=json.loads(body);report['usage']=raw.get('usage')
            value=extract_output(raw,config.protocol);report['status']='json_completed';write_json(dest/'output.json',value)
        except (ValueError,TypeError,AttributeError,IndexError):
            report['streamCompleted']='"type":"response.completed"' in body.replace(' ','') or 'data: [DONE]' in body
            report['responseKind']='sse' if 'data:' in body else 'other'
    report['elapsedSeconds']=round(time.perf_counter()-started,3)
    write_json(dest/'report.json',report)
    return report
