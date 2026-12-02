"""Planning inputs keep narrative intent and material tasks beside actual page content."""
from typing import Literal
from pydantic import Field
from ..contracts import Model,Id,Brief,ClaimLedger,Locator,ConversionRef


class PlanningPage(Model):
    slideId: Id
    layoutId: Id
    headline: str = Field(min_length=1)
    label: str = Field(min_length=1)
    footer: str = Field(min_length=1)
    objective: str = Field(min_length=1)
    speakerNotes: str = Field(min_length=1)
    durationSeconds: float = Field(gt=0)
    section: Literal['main','appendix'] = 'main'
    claimIds: list[Id] = Field(default_factory=list)
    slots: dict[Id,dict] = Field(default_factory=dict)


class ClaimCell(Model):
    claimRef: Id
    field: Literal['text','value'] = 'value'
    decimals: int = Field(default=1,ge=0,le=10)
    suffix: str = ''


class AssetTask(Model):
    taskId: Id
    slideId: Id
    slot: Id | None = None
    kind: Literal['chart','table','image','svg','diagram']
    chartType: Literal['bar','line'] = 'bar'
    purpose: str = Field(min_length=1)
    required: bool = True
    claimIds: list[Id] = Field(default_factory=list)
    assetRef: Id | None = None
    dataRef: Id | None = None
    conversionRef: ConversionRef | None = None
    rows: list[list[str | float | ClaimCell]] | None = None
    relationship: dict | None = None
    visualDirection: str = ''


class PlanningInput(Model):
    schemaVersion: Literal[1] = 1
    catalogRef: str
    brief: Brief | None = None
    narrative: str = Field(min_length=1)
    ledger: ClaimLedger
    slides: list[PlanningPage] = Field(min_length=1)
    assetTasks: list[AssetTask] = Field(default_factory=list)


class OutlinePage(Model):
    slideId: Id
    role: str
    headline: str
    objective: str
    section: Literal['main','appendix']
    durationSeconds: float
    claimIds: list[Id]
    evidence: list[Locator]
    bodyBlocks: list[dict]
    speakerNotes: str
    visualTaskIds: list[Id]
    limitations: list[str]


class Outline(Model):
    schemaVersion: Literal[1] = 1
    narrative: str
    mainSeconds: float
    appendixSeconds: float
    budgetSeconds: float
    slides: list[OutlinePage]
    sourceReviewNotes: list[str]


class AssetPlan(Model):
    schemaVersion: Literal[1] = 1
    tasks: list[dict]
