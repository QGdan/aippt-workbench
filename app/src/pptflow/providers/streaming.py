"""SSE decoding and durable partial text; a partial stream is never a completed result."""
from contextvars import ContextVar
import json,time
from ..runtime import write_json,write_bytes

active_stream=ContextVar('model_stream',default=None)


class Recorder:
    def __init__(self,folder,key=None):
        self.folder=folder;self.key=key;self.events=0;self.text='';self.last=0;self.started=time.time();self.first=None
    def redact(self,text):return text.replace(self.key,'[REDACTED]') if self.key else text
    def event(self,event):
        self.events+=1
        if self.first is None:self.first=time.time()
        with (self.folder/'events.jsonl').open('a',encoding='utf-8') as file:file.write(self.redact(json.dumps(event,ensure_ascii=False))+'\n')
    def flush(self,status='streaming',force=False):
        if not force and time.monotonic()-self.last<.4:return
        self.last=time.monotonic()
        if status=='streaming':
            from ..agent.usage import current_run
            scope=current_run.get()
            if scope:scope.check()
        write_bytes(self.folder/'partial.txt',self.redact(self.text).encode('utf-8'))
        write_json(self.folder/'progress.json',dict(status=status,characters=len(self.text),events=self.events,updatedAt=time.time(),startedAt=self.started,firstEventAt=self.first))


def receive(response,protocol):
    from .text import ProviderFailure
    recorder=active_stream.get();parts=[];tool_calls={};choice_finish=None;response_value=None;completed=False;metadata={};usage=None
    def consume(value):
        nonlocal choice_finish,response_value,completed,usage
        if recorder:recorder.event(value)
        if value.get('error') or value.get('type') in ('error','response.failed','response.cancelled','response.incomplete'):
            detail=value.get('error') or (value.get('response') or {}).get('error') or {}
            if isinstance(detail,dict) and any(word in str(detail).lower() for word in ('concurrency_limit','rate_limit','rate limit','too many requests')):
                raise ProviderFailure('quota','模型服务当前请求队列已满','本阶段已保存；稍后继续即可复用完成页面。',429)
            raise ProviderFailure('stream_interrupted','模型流未完整结束，已保存接收内容','可继续未完成步骤，已完成页会复用。')
        if protocol=='chat-completions':
            metadata.update({k:value[k] for k in ('id','model','created') if k in value})
            if value.get('usage'):usage=value['usage']
            for choice in value.get('choices',[]):
                if choice.get('index',0)!=0:continue
                delta=choice.get('delta',{})
                if isinstance(delta.get('content'),str):parts.append(delta['content'])
                for fragment in delta.get('tool_calls',[]):
                    index=fragment.get('index',0)
                    call=tool_calls.setdefault(index,dict(type='function',function=dict(name='',arguments='')))
                    for key in ('id','type'):
                        if fragment.get(key):call[key]=fragment[key]
                    function=fragment.get('function',{})
                    for key in ('name','arguments'):
                        if isinstance(function.get(key),str):call['function'][key]+=function[key]
                if choice.get('finish_reason') is not None:choice_finish=choice['finish_reason'];completed=True
        else:
            if value.get('type')=='response.output_text.delta':parts.append(value.get('delta',''))
            if value.get('type')=='response.completed':response_value=value.get('response');completed=True
        if recorder:recorder.text=''.join(parts);recorder.flush()
    try:
        data=[]
        while True:
            line=response.readline()
            if not line:break
            line=line.decode('utf-8-sig',errors='replace').rstrip('\r\n')
            if line.startswith(':') and recorder:recorder.flush()
            if line.lstrip().startswith('{') and not data:
                # Some compatible services ignore stream=true and return ordinary JSON.
                body=line+response.read().decode('utf-8',errors='replace')
                if recorder:
                    recorder.event(dict(type='json_fallback'));recorder.text=body;recorder.flush('completed',True)
                return body
            if line.startswith('data:'):data.append(line[5:].lstrip())
            elif not line and data:
                raw='\n'.join(data);data=[]
                if raw=='[DONE]':completed=True;choice_finish=choice_finish or 'stop';break
                consume(json.loads(raw))
        if data and data!=['[DONE]']:consume(json.loads('\n'.join(data)))
        elif data==['[DONE]']:completed=True;choice_finish=choice_finish or 'stop'
        if not completed:raise ProviderFailure('stream_interrupted','模型连接中断，当前步骤尚未完成','接收片段与已完成页面已保存；点击继续，仅重做未完成步骤。')
        if protocol=='responses':
            if not response_value:raise ProviderFailure('stream_interrupted','Responses流缺少完成事件','片段已保存，可继续未完成步骤。')
            raw=response_value
        else:
            message=dict(role='assistant',content=''.join(parts) if parts or not tool_calls else None)
            if tool_calls:message['tool_calls']=[tool_calls[index] for index in sorted(tool_calls)]
            raw=dict(**metadata,choices=[dict(index=0,finish_reason=choice_finish or 'stop',message=message)],usage=usage)
        if recorder:recorder.flush('completed',True)
        return json.dumps(raw,ensure_ascii=False)
    except BaseException:
        if recorder:recorder.flush('interrupted',True)
        raise
