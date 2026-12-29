"""Content outline contracts, independent of layout compilation and chat transport."""
from typing import Literal
from pydantic import Field,model_validator
from ..contracts import Model,Brief,Id
from ..photo_crop import PhotoSubjects


class ArtIntent(Model):
    role: Literal['opening','scene','decision','analysis','compare','mechanism','editorial','reference','close','demonstrate','exercise']
    evidence: str = Field(min_length=1,max_length=300,description='Primary source evidence or visual relationship, not a template name.')
    transition: str = Field(min_length=1,max_length=240,description='What changes for the reader from the preceding page, or the opening premise.')


class DraftPage(Model):
    slideId: Id
    title: str = Field(min_length=1,max_length=160)
    objective: str = Field(min_length=1,max_length=600)
    bullets: list[str] = Field(default_factory=list,max_length=10)
    visualSuggestion: str = Field(default='',max_length=600)
    artIntent: ArtIntent | None = Field(default=None,exclude_if=lambda value:value is None)
    notes: str = Field(default='',max_length=1800)
    sourceIds: list[Id] = Field(default_factory=list)


class DraftContent(Model):
    title: str = Field(min_length=1,max_length=200)
    brief: Brief
    narrative: str = Field(min_length=1,max_length=1500)
    pages: list[DraftPage] = Field(min_length=1,max_length=80)
    limitations: list[str] = Field(default_factory=list,max_length=20)

    @model_validator(mode='after')
    def unique_pages(self):
        ids=[p.slideId for p in self.pages]
        if len(ids)!=len(set(ids)):raise ValueError('大纲页面ID重复')
        return self


class OutlineResponse(Model):
    message: str = Field(min_length=1,max_length=1800)
    outline: DraftContent


class OutlineGenerateRequest(Model):
    brief: Brief
    instruction: str = Field(default='',max_length=5000)
    pageCount: int | None = Field(default=None,ge=1,le=80)
    outlineRevision: int = Field(default=0,ge=0)


class OutlineChatRequest(Model):
    outlineRevision: int = Field(ge=1)
    message: str = Field(min_length=1,max_length=5000)


class OutlineSaveRequest(Model):
    photoSubjects: PhotoSubjects | None = None
    outlineRevision: int = Field(ge=1)
    outline: DraftContent


class OutlineSnapshot(Model):
    photoSubjects: PhotoSubjects = Field(default_factory=dict,exclude_if=lambda v:not v)
    revision: int = Field(ge=1)
    outline: DraftContent
    messages: list[dict] = Field(default_factory=list)
    sourceFingerprint: str
    updatedAt: str
    runId: str
    skills: list[str]
    materialReading: dict | None = None
