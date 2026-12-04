import json
import os
import socket
import ssl
import time
import math
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib import request,error,parse
from pydantic import Field,model_validator
from typing import Literal
from ..contracts import Model
from ..runtime import write_json


class ProviderConfig(Model):
    protocol: Literal['responses','chat-completions'] = 'responses'
    endpoint: str = 'https://api.openai.com/v1/responses'
    model: str = Field(min_length=1)
    apiKeyEnv: str = 'OPENAI_API_KEY'
    timeoutSeconds: float = Field(default=60,gt=0,le=3600)
    streaming: bool = Field(default=True,exclude_if=lambda value:value is True)
    streamIdleTimeoutSeconds: float = Field(default=300,gt=0,le=3600,exclude_if=lambda value:value==300)
    maxOutputTokens: int = Field(default=12000,gt=0)
    maxAttempts: int = Field(default=2,ge=1,le=3)

    @model_validator(mode='after')
    def endpoint_policy(self):
        url=parse.urlsplit(self.endpoint)
        if url.username or url.password or url.query or url.fragment:
            raise ValueError('Endpoint must not contain credentials, query or fragment')
        if not url.hostname or (url.scheme!='https' and not (url.scheme=='http' and url.hostname in ('localhost','127.0.0.1','::1'))):
            raise ValueError('Use HTTPS, or HTTP on loopback for a local provider')
        return self


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None


class ProviderFailure(ValueError):
    def __init__(self, code, message, hint, http_status=None, *, retry_at=None):
        super().__init__(message)
        self.code = code
        self.hint = hint
        self.http_status = http_status
        self.retry_at = retry_at

    def details(self):
        return dict(code=self.code, hint=self.hint, httpStatus=self.http_status,
                    **(dict(retryAt=self.retry_at) if self.retry_at is not None else {}))


class ProviderOutcomeUnknown(ProviderFailure):
    def __init__(self):
        super().__init__("outcome_unknown", "上次模型请求的结果不明，未自动再次发送",
                         "请检查已保存的调用记录。确认需要重新生成时，从当前文稿提交一个新任务。")


def http_failure(exc):
    status = exc.code
    if status == 403 and (exc.headers.get("cf-mitigated") == "challenge" or
                          (exc.headers.get("server", "").lower() == "cloudflare" and
                           "text/plain" in exc.headers.get("content-type", ""))):
        code, message, hint = ("gateway", "模型网关拒绝了请求",
                               "检查供应商的 API 地址和网关放行要求。请联系供应商确认客户端能否访问。")
    else:
        code, message, hint = {
            400: ("request", "模型服务拒绝了请求格式", "检查接口协议及该模型是否支持 JSON 输出。"),
            401: ("credentials", "模型密钥未通过验证", "重新填写该服务的有效密钥。"),
            403: ("forbidden", "模型服务拒绝访问", "检查密钥权限、账户状态和模型授权。"),
            404: ("endpoint", "找不到接口或模型", "检查接口地址、协议和模型名。"),
            407: ("proxy", "代理要求身份验证", "检查启动工作台时使用的代理配置。"),
            408: ("upstream_timeout", "上游请求超时", "进度已保存，可继续未完成步骤。"),
            524: ("gateway_timeout", "网关等待模型响应超时", "已保存输入与完成步骤，可继续；流式接收与逐页制作可减少长时间无响应。"),
            429: ("quota", "模型服务限制了请求", "检查账户额度或稍后重试。"),
        }.get(status, ("upstream", "模型服务暂时无法完成请求", "检查供应商服务状态与接口设置。"))
        if 300 <= status < 400:
            code, message, hint = ("redirect", "接口返回了重定向", "请填写供应商文档中的最终 API 地址。")
    return ProviderFailure(code, f"{message}（HTTP {status}）", hint, status)


def transport_failure(exc, endpoint):
    cause = exc.reason if isinstance(exc, error.URLError) else exc
    if isinstance(cause, ConnectionRefusedError):
        url = parse.urlsplit(endpoint)
        proxy = request.getproxies().get(url.scheme)
        if proxy and not request.proxy_bypass(url.netloc):
            return ProviderFailure("proxy", "连接代理被拒绝", "检查系统代理或启动环境中的 HTTP_PROXY / HTTPS_PROXY。")
        return ProviderFailure("unreachable", "模型服务拒绝了网络连接", "检查接口地址、端口和服务进程是否正在运行。")
    if isinstance(cause, socket.gaierror):
        return ProviderFailure("dns", "无法解析模型服务地址", "检查域名、DNS 和代理配置。")
    if isinstance(cause, ssl.SSLError):
        return ProviderFailure("tls", "无法建立安全连接", "检查系统时间以及服务或代理的 TLS 证书。")
    if isinstance(cause, TimeoutError):
        return ProviderFailure("timeout", "等待模型响应超时", "检查网络或稍后重试。服务可能已收到请求。")
    return ProviderFailure("network", "无法连接模型服务", "检查网络、代理和接口地址。")


def model_payload(config, system, prompt, tokens):
    if config.protocol == 'responses':
        return dict(model=config.model,instructions=system,input=prompt,store=False,
                    text=dict(format=dict(type='json_object')),max_output_tokens=tokens)
    return dict(model=config.model,messages=[dict(role='system',content=system),dict(role='user',content=prompt)],
                response_format=dict(type='json_object'),max_completion_tokens=tokens)


def _send_model(config, payload, key, timeout):
    headers = {'Content-Type':'application/json','Accept':'text/event-stream' if payload.get('stream') else 'application/json','User-Agent':'pptflow/1.2'}
    if key:
        headers['Authorization'] = 'Bearer ' + key
    req = request.Request(config.endpoint, json.dumps(payload, ensure_ascii=False).encode('utf-8'),
                          headers, method='POST')
    with request.build_opener(NoRedirect).open(req, timeout=max(timeout,config.streamIdleTimeoutSeconds) if payload.get('stream') else timeout) as response:
        if payload.get('stream') and 'application/json' not in response.headers.get('Content-Type',''):
            from .streaming import receive
            body=receive(response,config.protocol)
        else:body=response.read().decode('utf-8',errors='replace')
        return body,response.status,response.headers.get('x-request-id')


def send_model(config,payload,key,timeout):
    from ..agent.usage import provider_attempt
    with provider_attempt(config.model,'text') as record:
        body,status,request_id=_send_model(config,payload,key,timeout)
        record.update(httpStatus=status,requestId=request_id)
        try:record['usage']=json.loads(body).get('usage')
        except (ValueError,AttributeError):pass
        return body,status,request_id


def probe(config, key):
    """Test the configured JSON generation endpoint without sending project data."""
    payload = model_payload(config, 'Return a JSON object with the key ok and boolean value true.',
                            '{"ok":true}', min(512, config.maxOutputTokens))
    if config.streaming:
        payload['stream']=True
        if config.protocol=='chat-completions':payload['stream_options']=dict(include_usage=True)
    started = time.perf_counter()
    try:
        body, _, _ = send_model(config, payload, key, min(20, config.timeoutSeconds))
    except error.HTTPError as exc:
        exc.close()
        raise http_failure(exc) from exc
    except (OSError, TimeoutError) as exc:
        raise transport_failure(exc, config.endpoint) from exc
    try:
        if extract_output(json.loads(body), config.protocol).get("ok") is not True:
            raise ValueError("Unexpected probe output")
    except (ValueError, TypeError, AttributeError, IndexError) as exc:
        raise ProviderFailure("output", "模型未返回可用的 JSON",
                              "确认接口协议和模型支持 JSON 输出，然后重新测试。") from exc
    return round((time.perf_counter() - started) * 1000)


def extract_output(raw,protocol):
    if not isinstance(raw,dict):raise ValueError('Provider response must be a JSON object')
    if protocol=='responses':
        if raw.get('status')!='completed':raise ValueError('Model response is incomplete or failed: '+str(raw.get('status')))
        parts=[c for item in raw.get('output',[]) if item.get('type')=='message' for c in item.get('content',[])]
        if any(c.get('type')=='refusal' for c in parts):raise ValueError('Model refused the request')
        text=''.join(c.get('text','') for c in parts if c.get('type')=='output_text')
    else:
        choices=raw.get('choices')
        if not isinstance(choices,list) or not choices or not isinstance(choices[0],dict):raise ValueError('Provider returned no completion choice')
        choice=choices[0]
        if choice.get('finish_reason')!='stop':raise ValueError('Model output stopped early: '+str(choice.get('finish_reason')))
        message=choice.get('message',{})
        if message.get('refusal'):raise ValueError('Model refused the request')
        text=message.get('content')
    if not isinstance(text,str) or not text.strip():raise ValueError('Model returned no JSON text')
    value=json.loads(text)
    if not isinstance(value,dict):raise ValueError('Model output must be a JSON object')
    return value


def saved_auth_failure(destination):
    """Only a recorded authentication failure is eligible for an explicit key retry."""
    from ..runtime import read_json
    records=sorted(Path(destination).glob('attempt-*/attempt.json'))
    if not records:
        return False
    record=read_json(records[-1])
    return record.get('status')=='failed' and record.get('httpStatus') in (401,403)


def saved_retryable_failure(destination):
    """Explicit continuation can retry unfinished transport or temporary HTTP failures."""
    records=sorted(Path(destination).glob('attempt-*/attempt.json'))
    if not records:return False
    from ..runtime import read_json
    record=read_json(records[-1])
    return (record.get('errorCode')=='budget_not_sent' or record.get('status')=='running' or
        record.get('status')=='failed' and (record.get('httpStatus') in (401,403,408,429) or isinstance(record.get('httpStatus'),int) and 500<=record['httpStatus']<=599 or record.get('errorKind') in ('transport','output')))


def retry_delay(headers,body):
    value=headers.get('Retry-After')
    if value is None:
        try:value=json.loads(body).get('retry_after')
        except (ValueError,AttributeError):return 0
    if value is None:return 0
    try:seconds=float(value)
    except (ValueError,TypeError):
        try:seconds=parsedate_to_datetime(value).timestamp()-time.time()
        except (ValueError,TypeError,OverflowError):return 0
    return max(0,seconds) if math.isfinite(seconds) else 0


def generate(config,system,context,schema,destination,*,api_key=None,resume=False,images=None,prompt_layout='legacy'):
    """Persist each attempt, including invalid model text, without persisting auth headers."""
    config=ProviderConfig.model_validate(config);dest=Path(destination);dest.mkdir(parents=True,exist_ok=True)
    from .prompts import build_payload,cache_usage
    payload=build_payload(config,system,context,schema,config.maxOutputTokens,layout=prompt_layout,images=images)
    if config.streaming:
        payload['stream']=True
        if config.protocol=='chat-completions':payload['stream_options']=dict(include_usage=True)
    request_value=dict(endpoint=config.endpoint,protocol=config.protocol,payload=payload)
    if resume and (dest/'request.json').is_file():
        from ..runtime import read_json
        saved=read_json(dest/'request.json')
        legacy={**payload};legacy.pop('stream',None);legacy.pop('stream_options',None)
        if saved==dict(endpoint=config.endpoint,protocol=config.protocol,payload=legacy):payload=legacy;request_value=saved
        elif saved!=request_value and prompt_layout!='legacy':
            previous=build_payload(config,system,context,schema,config.maxOutputTokens,layout='legacy',images=images)
            if config.streaming:
                previous['stream']=True
                if config.protocol=='chat-completions':previous['stream_options']=dict(include_usage=True)
            candidates=[previous,{k:v for k,v in previous.items() if k not in ('stream','stream_options')}]
            for candidate in candidates:
                if saved==dict(endpoint=config.endpoint,protocol=config.protocol,payload=candidate):
                    payload=candidate;request_value=saved;prompt_layout='legacy';break
    first_attempt=1
    if resume and (dest/'request.json').exists():
        from ..runtime import read_json
        if read_json(dest/'request.json') != request_value:
            raise ValueError('Saved model request changed; create a new task')
        if (dest/'output.json').is_file():
            return read_json(dest/'output.json')
        for response_file in sorted(dest.glob('attempt-*/response.txt'),reverse=True):
            try:
                value=extract_output(json.loads(response_file.read_text(encoding='utf-8')),config.protocol)
            except (ValueError,TypeError,AttributeError,IndexError):
                continue
            write_json(dest/'output.json',value)
            return value
        if not saved_retryable_failure(dest):
            raise ProviderOutcomeUnknown()
        record=read_json(sorted(dest.glob('attempt-*/attempt.json'))[-1])
        remaining=record.get('retryAt',0)-time.time()
        if remaining>0:
            raise ProviderFailure('retry_later','服务要求稍后重试',f'约 {math.ceil(remaining)} 秒后继续，已保存输入与进度；没有再次发送请求。',record.get('httpStatus'),retry_at=record['retryAt'])
        first_attempt=max(int(p.name.split('-')[-1]) for p in dest.glob('attempt-*') if p.is_dir())+1
    key=api_key or (os.environ.get(config.apiKeyEnv) if config.apiKeyEnv else None)
    if config.apiKeyEnv and not key:raise ValueError('Missing model credential environment variable: '+config.apiKeyEnv)
    write_json(dest/'request.json',request_value)
    from hashlib import sha256
    messages=payload.get('messages') or (payload.get('input') if isinstance(payload.get('input'),list) else [])
    write_json(dest/'prompt-metrics.json',dict(layout=prompt_layout,
        messages=[dict(role=m.get('role'),characters=len(json.dumps(m.get('content'),ensure_ascii=False)),
            sha256=sha256(json.dumps(m,ensure_ascii=False,sort_keys=True).encode()).hexdigest()) for m in messages],
        sharedPrefixSha256=sha256(json.dumps(messages[:-1],ensure_ascii=False,sort_keys=True).encode()).hexdigest() if messages else None))
    for number in range(first_attempt,first_attempt+config.maxAttempts):
        attempt=dest/f'attempt-{number:02d}';attempt.mkdir()
        started=time.perf_counter();metadata=dict(attempt=number,status='running',model=config.model,protocol=config.protocol)
        write_json(attempt/'attempt.json',metadata)
        from .streaming import Recorder,active_stream
        recorder=Recorder(attempt,key);recorder.flush('connecting',True);stream_token=active_stream.set(recorder)
        try:
            try:
                body, status, request_id = send_model(config, payload, key, config.timeoutSeconds)
                metadata.update(httpStatus=status, requestId=request_id)
            except error.HTTPError as exc:
                body=exc.read().decode('utf-8',errors='replace')
                if key:body=body.replace(key,'[REDACTED]')
                (attempt/'response.txt').write_text(body,encoding='utf-8')
                metadata.update(httpStatus=exc.code,errorKind='transient_http' if exc.code in (408,429) or 500<=exc.code<=599 else 'http')
                if metadata['errorKind']=='transient_http':
                    delay=retry_delay(exc.headers,body)
                    if delay:metadata['retryAt']=time.time()+delay
                failure=http_failure(exc)
                failure.retry_at=metadata.get('retryAt')
                raise failure from exc
            except (OSError, TimeoutError) as exc:
                raise transport_failure(exc, config.endpoint) from exc
            if key:body=body.replace(key,'[REDACTED]')
            (attempt/'response.txt').write_text(body,encoding='utf-8')
            metadata['errorKind']='output'
            try:
                raw=json.loads(body)
                if not isinstance(raw,dict):raise ValueError('Provider response must be a JSON object')
                metadata.update(responseId=raw.get('id'),returnedModel=raw.get('model'),usage=raw.get('usage'))
                output=extract_output(raw,config.protocol)
            except (TypeError,AttributeError,IndexError) as exc:
                raise ValueError('Invalid provider response structure: '+str(exc)) from exc
            write_json(dest/'output.json',output);metadata.update(status='completed',errorKind=None)
            write_json(dest/'usage.json',dict(model=config.model,returnedModel=raw.get('model'),usage=raw.get('usage'),cache=cache_usage(raw.get('usage')),promptLayout=prompt_layout,
                responseId=raw.get('id'),requestId=metadata.get('requestId'),attempts=number,elapsedSeconds=time.perf_counter()-started,
                cost=None,costNote='Provider usage retained as returned; no price or currency inferred.'))
            return output
        except (ValueError,error.URLError,TimeoutError,OSError) as exc:
            message=str(exc)
            if key:message=message.replace(key,'[REDACTED]')
            metadata.update(status='failed',error=message)
            if not metadata.get('errorKind'):metadata['errorKind']='transport'
            if isinstance(exc, ProviderFailure):
                metadata['errorCode'] = exc.code
                if exc.http_status:
                    metadata['httpStatus']=exc.http_status
                    if exc.http_status in (408,429) or 500<=exc.http_status<=599:metadata['errorKind']='transient_http'
            # Retry only explicit transient HTTP responses. A timeout may already be billable.
            if metadata['errorKind']!='transient_http' or number==first_attempt+config.maxAttempts-1 or metadata.get('retryAt',0)>time.time():
                raise
        finally:
            if recorder.events:recorder.flush('completed' if metadata['status']=='completed' else 'interrupted',True)
            active_stream.reset(stream_token)
            metadata['elapsedSeconds']=time.perf_counter()-started;write_json(attempt/'attempt.json',metadata)
        time.sleep(.5*number)
    raise ValueError('Model attempts exhausted')
