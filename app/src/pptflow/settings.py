"""Non-secret application preferences and a separate image-provider session."""
import json
import os
from threading import Lock
from typing import Literal
from pydantic import Field, model_validator
from .contracts import Model
from .providers import ProviderConfig


class Appearance(Model):
    theme: Literal['system','light','dark'] = 'system'
    accent: Literal['blue','teal','amber'] = 'blue'


class ImageModelConfig(Model):
    protocol: Literal['openai-images'] = 'openai-images'
    endpoint: str = 'https://api.openai.com/v1/images/generations'
    model: str = ''
    size: str = Field(default='1024x1024',min_length=1,max_length=40)
    quality: Literal['auto','low','medium','high'] = 'auto'
    enabled: bool = False
    apiKeyEnv: str = 'PPT_IMAGE_API_KEY'

    @model_validator(mode='after')
    def check_endpoint(self):
        ProviderConfig(model=self.model or 'unconfigured',endpoint=self.endpoint)
        if self.enabled and not self.model.strip():
            raise ValueError('启用生图模型时请填写模型名')
        return self


class ImageModelSession:
    def __init__(self,store):
        self.store=store
        self.lock=Lock()
        self.config=ImageModelConfig.model_validate(store.setting('imageModel') or {})
        self.key=None

    def status(self):
        with self.lock:
            config=self.config.model_dump(mode='json')
            ready=bool(self.config.enabled and self.config.model and (self.key or not self.config.apiKeyEnv or os.environ.get(self.config.apiKeyEnv)))
        return {**config,'ready':ready,'generationAvailable':True,
                'message':('生图配置已保存，可在任务中按需生成插图；保存未发出图片请求。' if ready else
                           '生图配置已保存，启用并填写密钥后可在任务中生成插图。') if config['model'] else '尚未配置生图模型'}

    def credentials(self,expected):
        with self.lock:
            if self.config.model_dump(mode='json')!=expected:
                raise ValueError('生图配置与保存任务不同，请恢复原配置后继续，或基于当前文稿新建任务')
            key=self.key or (os.environ.get(self.config.apiKeyEnv) if self.config.apiKeyEnv else None)
            if not self.config.enabled or not self.config.model or (self.config.apiKeyEnv and not key):
                raise ValueError('请在设置 → 生图模型中启用原模型并填写密钥')
            return key

    def connect(self,data):
        value=json.loads(data)
        if not isinstance(value,dict):
            raise ValueError('生图配置必须为 JSON 对象')
        value=dict(value)
        key=value.pop('key','')
        if not isinstance(key,str) or len(key)>1024 or any(not 33<=ord(c)<=126 for c in key):
            raise ValueError('密钥格式无效')
        with self.lock:
            config=ImageModelConfig.model_validate({**self.config.model_dump(mode='json'),**value})
            self.store.setting('imageModel',config.model_dump(mode='json'))
            if config!=self.config:
                self.key=None
            self.config=config
            if key:
                self.key=key
        return self.status()
