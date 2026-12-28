"""Active request and historical decision data contracts."""
from typing import Annotated, Literal

from pydantic import Field, model_validator

from ..contracts import Brief, Model, Id
from .skills import VersionRef
from .tools import (CreateDeck, ReviseSlide, ReadSlide, BuildPreview, InspectBuild,
                    RenderOffice, GenerateImage, ReadConversation, ReviewSlide, Finish, Ask)


def matches_saved_outline(metadata,spec):
    pages=metadata.get('outlineSnapshot',{}).get('outline',{}).get('pages',[])
    return not pages or [p['slideId'] for p in pages]==[p['slideId'] for p in spec['deck']['slides']]


class GoalRequest(Model):
    goal: str = Field(min_length=1, max_length=2500)
    driver: Literal['codex'] = 'codex'
    route: Literal['auto','template-fill','svg-native','hybrid','image-slide'] = Field(default='auto',exclude_if=lambda value:value=='auto')
    titlePolicy: Literal['verbatim','semantic'] = Field(default='verbatim',exclude_if=lambda v:v=='verbatim',
        description='Create @33: preserve the exact title by default or allow a meaning-preserving headline.')
    mode: Literal['improve', 'create'] = 'improve'
    brief: Brief | None = None
    workflowRef: VersionRef | None = None
    output: Literal['pptx','pptx_pdf'] = 'pptx'
    visualReview: bool = False
    automatic: bool = False
    firstDraftOnly: bool = Field(default=False,exclude_if=lambda value:not value,
        description='Create only: preserve the first successful PowerPoint publication and its actual quality; inspect without further authoring or automatic repairs.')
    outlineRevision: int | None = Field(default=None,ge=1)
    designStyle: Literal['auto','cobalt','clay','forest'] = Field(default='auto',deprecated=True,
        description='Historical color preference; current Codex authoring uses the frozen template theme.',exclude_if=lambda value:value=='auto')
    compositionStyle: Literal['auto','template','editorial','swiss'] = Field(default='auto',exclude_if=lambda value:value=='auto')
    templateId: str = Field(default='auto',pattern=r'^[a-z][a-z0-9_-]{0,63}$',exclude_if=lambda value:value=='auto')
    layoutFamily: str | None = Field(default=None, pattern=r'^[a-z][a-z0-9_-]{0,63}$', exclude_if=lambda v:v is None)
    layoutOverrides: dict[Id, Annotated[int, Field(strict=True,ge=1)] | None] = Field(default_factory=dict,max_length=80,exclude_if=lambda v:not v)
    strictRegionSlides: list[Id] = Field(default_factory=list,max_length=80,exclude_if=lambda v:not v,
        description='Selected native pages used for a region-only edit/comparison: preserve original text outside the insertion area.')
    reviewSlides: list[Id] | None = Field(default=None,min_length=1,max_length=80,exclude_if=lambda value:value is None)

    @model_validator(mode='before')
    @classmethod
    def legacy_limits(cls, value):
        if isinstance(value, dict):
            return {k: v for k, v in value.items() if k not in ('maxTurns', 'maxModelRequests', 'maxActiveSeconds')}
        return value

    @model_validator(mode='after')
    def review_scope(self):
        if self.titlePolicy!='verbatim' and (self.mode!='create' or self.workflowRef not in (None,'presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72')):
            raise ValueError('按原意提炼标题仅用于 presentation@33 起的新建任务')
        if self.route=='hybrid' and (self.mode!='create' or self.driver!='codex' or self.workflowRef not in (None,'presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72') or self.layoutFamily or self.layoutOverrides):
            raise ValueError('混合背景路线仅用于新版创建，不能同时覆盖逐页版式')
        if (self.layoutFamily or self.layoutOverrides) and (not self.layoutFamily or self.mode!='create' or self.route=='svg-native'
                                     or self.workflowRef not in (None,'presentation@25','presentation@26','presentation@27','presentation@28','presentation@29','presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72')):
            raise ValueError('逐页换版需要当前原版工作流及对应模板')
        if self.strictRegionSlides and (self.mode!='create' or self.route not in ('auto','template-fill') or
                self.workflowRef not in (None,'presentation@25','presentation@26','presentation@27','presentation@28','presentation@29','presentation@30','presentation@31','presentation@32','presentation@33','presentation@34','presentation@35','presentation@36','presentation@37','presentation@38','presentation@39','presentation@40','presentation@41','presentation@42','presentation@43','presentation@44','presentation@45','presentation@46','presentation@47','presentation@48','presentation@49','presentation@50','presentation@51','presentation@52','presentation@53','presentation@54','presentation@55','presentation@56','presentation@57','presentation@58','presentation@59','presentation@60','presentation@61','presentation@62','presentation@63','presentation@64','presentation@65','presentation@66','presentation@67','presentation@68','presentation@69','presentation@70','presentation@71','presentation@72') or len(set(self.strictRegionSlides))!=len(self.strictRegionSlides)):
            raise ValueError('严格局部模式只用于当前原版制作；页面 ID 不能重复')
        if self.reviewSlides is not None and (self.mode!='improve' or len(set(self.reviewSlides))!=len(self.reviewSlides)):
            raise ValueError('单页/选页精修仅用于改善现有文稿，页面ID不可重复')
        return self


Tool = Annotated[CreateDeck | ReviseSlide | ReadSlide | BuildPreview | Finish | Ask, Field(discriminator='tool')]


class Decision(Model):
    reason: str = Field(min_length=1, max_length=300)
    action: Tool


class InspectionDecision(Model):
    reason: str = Field(min_length=1, max_length=300)
    action: Annotated[CreateDeck | ReviseSlide | ReadSlide | BuildPreview | InspectBuild | Finish | Ask, Field(discriminator='tool')]


class ExportDecision(Model):
    reason: str = Field(min_length=1, max_length=300)
    action: Annotated[CreateDeck | ReviseSlide | ReadSlide | BuildPreview | InspectBuild | RenderOffice | Finish | Ask, Field(discriminator='tool')]


class ImageDecision(Model):
    reason: str = Field(min_length=1,max_length=300)
    action: Annotated[CreateDeck | ReviseSlide | ReadSlide | BuildPreview | InspectBuild | RenderOffice | GenerateImage | Finish | Ask,Field(discriminator='tool')]


class ConversationDecision(Model):
    reason: str = Field(min_length=1,max_length=300)
    action: Annotated[CreateDeck | ReviseSlide | ReadSlide | BuildPreview | InspectBuild | RenderOffice | GenerateImage | ReadConversation | Finish | Ask,Field(discriminator='tool')]


class VisualDecision(Model):
    reason: str = Field(min_length=1,max_length=300)
    action: Annotated[CreateDeck | ReviseSlide | ReadSlide | BuildPreview | InspectBuild | RenderOffice | GenerateImage | ReadConversation | ReviewSlide | Finish | Ask,Field(discriminator='tool')]



def run_goal(bench, job, request, metadata, catalog, key_for):
    from .codex_driver import run_codex
    return run_codex(bench, job, request, metadata, catalog)
