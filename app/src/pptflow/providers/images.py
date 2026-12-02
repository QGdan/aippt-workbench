"""Single-image base64 transport with saved response reuse and no ambiguous resend."""
import base64
from io import BytesIO
import json
from pathlib import Path
from urllib import request,error

from PIL import Image

from ..runtime import read_json,write_json,write_bytes,sha256
from ..settings import ImageModelConfig
from .text import NoRedirect,ProviderFailure,http_failure,transport_failure,saved_auth_failure

MAX_RESPONSE=48*1024*1024


class ImageProviderFailure(ProviderFailure):
    scope='image'

    def details(self):
        return {**super().details(),'providerRole':'image'}


def _send_image(config,payload,key):
    headers={'Content-Type':'application/json','Accept':'application/json','User-Agent':'pptflow/1.0'}
    if key:headers['Authorization']='Bearer '+key
    req=request.Request(config.endpoint,json.dumps(payload,ensure_ascii=False).encode('utf-8'),headers,method='POST')
    with request.build_opener(NoRedirect).open(req,timeout=180) as response:
        body=response.read(MAX_RESPONSE+1)
        if len(body)>MAX_RESPONSE:raise ValueError('图片响应超过本机支持的大小')
        return body.decode('utf-8'),response.status,response.headers.get('x-request-id')


def send_image(config,payload,key):
    from ..agent.usage import provider_attempt
    with provider_attempt(config.model,'image') as record:
        body,status,request_id=_send_image(config,payload,key)
        record.update(httpStatus=status,requestId=request_id)
        try:record['usage']=json.loads(body).get('usage')
        except (ValueError,AttributeError):pass
        return body,status,request_id


def decode_image(body,dest):
    raw=json.loads(body)
    data=raw.get('data') if isinstance(raw,dict) else None
    if not isinstance(data,list) or len(data)!=1 or not isinstance(data[0],dict) or not isinstance(data[0].get('b64_json'),str):
        raise ValueError('生图接口需返回单张 data[0].b64_json 图片；当前不下载 URL 或处理 SVG')
    binary=base64.b64decode(data[0]['b64_json'],validate=True)
    with Image.open(BytesIO(binary)) as image:
        if image.format not in ('PNG','JPEG','WEBP'):raise ValueError('生图结果只支持 PNG、JPEG 或 WebP 位图')
        extension={'PNG':'.png','JPEG':'.jpg','WEBP':'.webp'}[image.format]
        width,height=image.size
        if max(width,height)>8192 or width*height>32_000_000:raise ValueError('生图结果超出本机支持的位图尺寸')
        image.verify()
    with Image.open(BytesIO(binary)) as image:
        image.load()
        if extension=='.webp':
            normalized=BytesIO();image.save(normalized,format='PNG')
            binary=normalized.getvalue();extension='.png'
    file=dest/('image'+extension);write_bytes(file,binary)
    output=dict(file=str(file),sha256=sha256(file),width=width,height=height,revisedPrompt=data[0].get('revised_prompt'),usage=raw.get('usage'))
    write_json(dest/'output.json',output)
    return output


def generate_image(config,prompt,destination,key_for):
    from ..agent.usage import RunLimit
    config=ImageModelConfig.model_validate(config);dest=Path(destination);dest.mkdir(parents=True,exist_ok=True)
    payload=dict(model=config.model,prompt=prompt,n=1,size=config.size,quality=config.quality)
    expected=dict(endpoint=config.endpoint,protocol=config.protocol,payload=payload)
    number=1
    if (dest/'request.json').exists():
        if read_json(dest/'request.json')!=expected:raise ValueError('保存的生图请求与当前输入不同，请新建任务')
        if (dest/'output.json').exists():
            output=read_json(dest/'output.json')
            if sha256(output['file'])!=output['sha256']:raise ValueError('保存的生图文件已改变')
            return output
        for response in sorted(dest.glob('attempt-*/response.txt'),reverse=True):
            record=read_json(response.parent/'attempt.json')
            if not 200<=record.get('httpStatus',0)<300:continue
            try:return decode_image(response.read_text(encoding='utf-8'),dest)
            except (ValueError,OSError,TypeError,KeyError):pass
        records=sorted(dest.glob('attempt-*/attempt.json'))
        not_sent=bool(records and read_json(records[-1]).get('errorCode')=='budget_not_sent')
        if not saved_auth_failure(dest) and not not_sent:
            raise ImageProviderFailure('outcome_unknown','上次生图结果不明，未再次发送请求','请检查保存记录；确需重新生成时从当前文稿建立新任务。')
        number=max(int(p.name.split('-')[-1]) for p in dest.glob('attempt-*'))+1
    key=key_for()
    write_json(dest/'request.json',expected)
    attempt=dest/f'attempt-{number:02d}';attempt.mkdir()
    metadata=dict(status='running',model=config.model,attempt=number)
    write_json(attempt/'attempt.json',metadata)
    try:
        try:body,status,request_id=send_image(config,payload,key)
        except error.HTTPError as exc:
            body=exc.read(MAX_RESPONSE).decode('utf-8',errors='replace')
            if key:body=body.replace(key,'[REDACTED]')
            (attempt/'response.txt').write_text(body,encoding='utf-8')
            metadata['httpStatus']=exc.code
            failure=http_failure(exc);exc.close()
            raise ImageProviderFailure(failure.code,str(failure),failure.hint,failure.http_status) from exc
        except (OSError,TimeoutError) as exc:
            failure=transport_failure(exc,config.endpoint)
            raise ImageProviderFailure(failure.code,str(failure),failure.hint) from exc
        if key:body=body.replace(key,'[REDACTED]')
        metadata.update(httpStatus=status,requestId=request_id)
        write_json(attempt/'attempt.json',metadata)
        (attempt/'response.txt').write_text(body,encoding='utf-8')
        output=decode_image(body,dest)
        metadata['status']='completed'
        return output
    except RunLimit:
        metadata.update(status='not_sent',errorCode='budget_not_sent')
        raise
    except (ValueError,OSError) as exc:
        metadata.update(status='failed',error=str(exc).replace(key,'[REDACTED]') if key else str(exc))
        if isinstance(exc,ImageProviderFailure):raise
        raise ImageProviderFailure('output','生图接口未返回有效位图','已保存响应；检查协议或提供方返回内容后，必要时新建任务。') from exc
    finally:write_json(attempt/'attempt.json',metadata)
