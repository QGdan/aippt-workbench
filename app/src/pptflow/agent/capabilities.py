"""Explicit, configuration-specific capability experiments; no startup probes."""
import base64
from hashlib import sha256
from io import BytesIO
import json
import time
from typing import Literal
from uuid import uuid4
from PIL import Image,ImageDraw,ImageFont
from ..contracts import Model
from ..runtime import write_json
from ..providers.text import ProviderConfig,model_payload,send_model,extract_output,ProviderFailure


class CapabilityTest(Model):
    capability: Literal['visionInput','jsonSchema','toolCalling']


def config_key(config):
    return 'capabilities:'+sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()


def capability_state(store,config):
    return store.setting(config_key(config)) or {}


def record_capability(store,config,name,passed,message):
    with store.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        key=config_key(config);row=db.execute('SELECT value FROM settings WHERE name=?',(key,)).fetchone()
        value=json.loads(row[0]) if row else {}
        value[name]=dict(status='passed' if passed else 'failed',testedAt=time.time(),message=message,
            model=config['model'],protocol=config['protocol'])
        db.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',(key,json.dumps(value,ensure_ascii=False)))
    return value


def test_capability(session,store,data):
    name=CapabilityTest.model_validate_json(data).capability
    config,key=session.credentials();provider=ProviderConfig.model_validate(config)
    dest=store.directory/'capability-tests'/uuid4().hex;dest.mkdir(parents=True)
    code=str(int(uuid4().hex[:8],16)%900000+100000)
    schema=dict(type='object',properties=dict(ok=dict(type='boolean'),code=dict(type='string')),required=['ok','code'],additionalProperties=False)
    payload=model_payload(provider,'Return ONLY a JSON object. Follow the requested output schema.',
        'Return ok=true and code='+code,512)
    if name=='visionInput':
        picture=Image.new('RGB',(600,280),'white');draw=ImageDraw.Draw(picture)
        draw.rectangle((20,20,190,180),fill='red');draw.ellipse((380,20,550,190),fill='blue')
        draw.text((180,210),code,fill='black',font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',42))
        picture.save(dest/'probe.png');encoded=BytesIO();picture.save(encoded,format='PNG')
        prompt='Read the six-digit code in the image, the left shape color and the right shape type. Return JSON with code, leftColor, rightShape. Use English lowercase color and shape names.'
        url='data:image/png;base64,'+base64.b64encode(encoded.getvalue()).decode()
        if provider.protocol=='responses':payload['input']=[dict(role='user',content=[dict(type='input_text',text=prompt),dict(type='input_image',image_url=url)])]
        else:payload['messages'][1]['content']=[dict(type='text',text=prompt),dict(type='image_url',image_url=dict(url=url))]
    elif name=='jsonSchema':
        if provider.protocol=='responses':payload['text']['format']=dict(type='json_schema',name='capability',strict=True,schema=schema)
        else:payload['response_format']=dict(type='json_schema',json_schema=dict(name='capability',strict=True,schema=schema))
    else:
        function=dict(name='echo_code',description='Echo the given code without side effects.',parameters=dict(type='object',properties=dict(code=dict(type='string')),required=['code'],additionalProperties=False),strict=True)
        if provider.protocol=='responses':
            payload['tools']=[dict(type='function',**function)];payload['tool_choice']=dict(type='function',name='echo_code');payload.pop('text',None)
        else:
            payload['tools']=[dict(type='function',function=function)];payload['tool_choice']=dict(type='function',function=dict(name='echo_code'));payload.pop('response_format',None)
    write_json(dest/'request.json',dict(capability=name,config=config,payload=payload))
    passed=False
    try:
        body,status,_=send_model(provider,payload,key,provider.timeoutSeconds)
        if key:body=body.replace(key,'[REDACTED]')
        (dest/'response.txt').write_text(body,encoding='utf-8');raw=json.loads(body)
        if name=='toolCalling':
            if provider.protocol=='responses':call=next(v for v in raw['output'] if v['type']=='function_call');fn=call
            else:call=raw['choices'][0]['message']['tool_calls'][0];fn=call['function']
            if fn['name']!='echo_code' or json.loads(fn['arguments'])!={'code':code}:raise ValueError('工具调用参数不匹配')
            follow=model_payload(provider,'Return ONLY JSON with ok=true and the code returned by the tool.','',512)
            if provider.protocol=='responses':follow['input']=[dict(role='user',content='Call echo_code for '+code),call,dict(type='function_call_output',call_id=call['call_id'],output=json.dumps(dict(code=code)))];follow['tools']=payload['tools']
            else:follow['messages']=[payload['messages'][0],payload['messages'][1],raw['choices'][0]['message'],dict(role='tool',tool_call_id=call['id'],content=json.dumps(dict(code=code)))];follow['tools']=payload['tools']
            body,_,_=send_model(provider,follow,key,provider.timeoutSeconds)
            if key:body=body.replace(key,'[REDACTED]')
            (dest/'tool-result-response.txt').write_text(body,encoding='utf-8');raw=json.loads(body)
        output=extract_output(raw,provider.protocol)
        passed=(output.get('code')==code and output.get('leftColor')=='red' and output.get('rightShape')=='circle') if name=='visionInput' else (output.get('ok') is True and str(output.get('code'))==code) if name=='toolCalling' else output==dict(ok=True,code=code)
        message='指定能力场景实测通过；不代表所有输入均受服务端严格保证。' if passed else '请求返回，但输出未满足该能力验证条件。'
    except Exception as exc:
        message='能力测试未通过：'+(str(exc).replace(key,'[REDACTED]') if key else str(exc))[:500]
    current,_=session.credentials()
    if current!=config:raise ValueError('模型配置已改变，请测试当前连接')
    result=record_capability(store,config,name,passed,message)
    write_json(dest/'result.json',result[name])
    return result
