"""Versioned task contracts shared by direct workbench actions and the goal agent."""
from typing import Literal
import re
from pydantic import ConfigDict, Field, field_validator, model_validator
from ..contracts import Model, Id


def _hide_legacy_limits(schema):
    for name in ('turnLimit', 'requestLimit', 'activeLimit'):
        schema.get('properties', {}).pop(name, None)


class SavedTask(Model):
    # Old snapshots retain these fields; current task contracts do not advertise them.
    model_config = ConfigDict(json_schema_extra=_hide_legacy_limits)
    schemaVersion: Literal[1] = 1
    id: str = Field(pattern=r'^[0-9a-f]{32}$')
    action: Literal['upload','plan','patch','build','render','ai-plan','ai-revise','ai-apply','agent','outline-create','outline-chat','outline-save','editor-undo','editor-redo','slide-edit','office-import','template-analyze']
    status: Literal['running','completed','attention','failed','interrupted','paused','cancelled','waiting_input','waiting_credentials','waiting_environment','needs_reconcile']
    stage: str
    revision: int = Field(ge=1)
    expectedToken: str = Field(pattern=r'^[0-9a-f]{64}$')
    requestSha256: str = Field(pattern=r'^[0-9a-f]{64}$')
    createdAt: str
    updatedAt: str
    lastSeq: int = Field(ge=1)
    activeStep: str | None = None
    completedStep: str | None = None
    message: str | None = None
    result: dict | None = None
    error: dict | None = None
    controlRequested: Literal['pause','cancel'] | None = None
    pausedFrom: str | None = None
    goal: str | None = Field(default=None, max_length=2500)
    parentRunId: str | None = Field(default=None, pattern=r'^[0-9a-f]{32}$')
    rootRunId: str | None = Field(default=None, pattern=r'^[0-9a-f]{32}$')
    roundNumber: int | None = Field(default=None, ge=1)
    turnLimit: int | None = Field(default=None, ge=2)
    requestLimit: int | None = Field(default=None, ge=1)
    activeLimit: int | None = Field(default=None, ge=30)
    activeSeconds: float = Field(default=0, ge=0)
    progress: dict | None = None


class SavedTaskEvent(Model):
    seq: int = Field(ge=1)
    type: str
    payload: dict
    createdAt: str


class TaskReply(Model):
    action: Literal['reply']
    revision: int = Field(ge=1)
    questionStep: str = Field(pattern=r'^turn-[0-9]{2,}$')
    answer: str = Field(min_length=1, max_length=4000)

    @field_validator('answer')
    @classmethod
    def usable_answer(cls, value):
        value = value.strip()
        if not value:
            raise ValueError('请输入补充信息')
        return value


class TaskControl(Model):
    action: Literal['pause','cancel']
    revision: int = Field(ge=1)


class TaskRebase(Model):
    revision: int = Field(ge=1)
    projectToken: str = Field(pattern=r'^[0-9a-f]{64}$')


class TaskFollowup(Model):
    revision: int = Field(ge=1)
    projectToken: str = Field(pattern=r'^[0-9a-f]{64}$')
    instruction: str = Field(min_length=1, max_length=2500)
    mode: Literal['improve','create'] = 'improve'
    output: Literal['pptx','pptx_pdf'] = 'pptx'
    visualReview: bool = False
    savedDraft: bool = Field(default=False,exclude_if=lambda value:not value)
    repairSlides: list[Id] | None = Field(default=None,min_length=1,max_length=80,exclude_if=lambda value:value is None)

    @model_validator(mode='after')
    def valid_saved_draft(self):
        if self.savedDraft != (self.repairSlides is not None):raise ValueError('已保存稿续作必须明确目标页面')
        if self.savedDraft and (self.mode!='create' or len(set(self.repairSlides))!=len(self.repairSlides)):raise ValueError('已保存稿续作必须为 create 且目标页面不可重复')
        return self

    @field_validator('instruction')
    @classmethod
    def usable_instruction(cls, value):
        value = value.strip()
        if not value:
            raise ValueError('请输入下一轮要求')
        return value


def pending_question(run):
    result = run.get('result') or {}
    if run['action'] != 'agent' or run['status'] not in ('waiting_input', 'attention') or result.get('status') != 'needs_input':
        return None
    step = result.get('questionStep') or (run.get('completedStep') or '').removesuffix(':decision')
    if not re.fullmatch(r'turn-[0-9]{2,}', step):
        return None
    return dict(step=step, question=result['question'])
