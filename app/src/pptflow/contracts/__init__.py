"""Version 1 data contracts shared with the Node compiler through JSON Schema."""
from pathlib import Path
from typing import Annotated, Literal
import re
from pydantic import BaseModel, ConfigDict, Field, model_validator
from ..runtime import read_json, sha256, write_json

class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

Id = Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z0-9_.-]*$")]
Color = Annotated[str, Field(pattern=r"^[0-9A-Fa-f]{6}$")]
Positive = Annotated[float, Field(gt=0)]

class Box(Model):
    x: float = Field(ge=0)
    y: float = Field(ge=0)
    w: Positive
    h: Positive

class Brief(Model):
    scene: Literal["research", "competition", "report", "demo"]
    audience: str
    durationMinutes: Positive
    language: str = "zh-CN"
    targetSoftware: str = "PowerPoint"
    purpose: str

class Locator(Model):
    sourceId: Id
    pageIndex: int | None = Field(default=None, ge=0)
    printedPage: str | None = None
    paragraph: str | None = None
    sheet: str | None = None
    cell: str | None = None
    region: Box | None = None

class SourceRef(Model):
    sourceId: Id
    path: str
    origin: str
    sha256: str | None = Field(default=None, pattern=r"^[a-fA-F0-9]{64}$")

class DocBlock(Model):
    blockId: Id
    kind: Literal["text", "table", "image", "formula"]
    locator: Locator
    text: str = ""
    rows: list[list[str | None]] | None = None
    assetRef: Id | None = None
    issues: list[str] = Field(default_factory=list)

class DocIR(Model):
    schemaVersion: Literal[1] = 1
    sourceId: Id
    parser: str
    blocks: list[DocBlock]

class DatasetBinding(Model):
    datasetId: Id
    seriesIndex: int = Field(default=0, ge=0)
    categoryIndex: int = Field(ge=0)


class Claim(Model):
    claimId: Id
    text: str
    kind: Literal["fact", "calculation", "inference", "assumption", "synthetic"]
    evidence: list[Locator] = Field(default_factory=list)
    unit: str | None = None
    period: str | None = None
    formula: str | None = None
    status: Literal["verified", "unverified", "disputed", "synthetic"] = "unverified"
    metric: str | None = None
    scope: str | None = None
    value: float | None = None
    datasetBinding: DatasetBinding | None = None
    inputs: list[Id] = Field(default_factory=list)
    precision: int = Field(default=2, ge=0, le=10)
    reviewNote: str = ""
    qualifier: str = ""


class ClaimConflict(Model):
    conflictId: Id
    claimIds: list[Id] = Field(min_length=2)
    reason: str = Field(min_length=1)
    adoptedClaimId: Id | None = None
    decisionNote: str = ""

    @model_validator(mode='after')
    def decision(self):
        if len(set(self.claimIds))!=len(self.claimIds):raise ValueError('Duplicate conflict claim ID')
        if self.adoptedClaimId and (self.adoptedClaimId not in self.claimIds or not self.decisionNote.strip()):
            raise ValueError('Conflict adoption requires a member claim and decisionNote')
        return self

class ClaimLedger(Model):
    schemaVersion: Literal[1] = 1
    claims: list[Claim] = Field(default_factory=list)
    conflicts: list[ClaimConflict] = Field(default_factory=list)

class TextStyle(Model):
    fontSize: Positive
    color: str
    bold: bool = False
    align: Literal["left", "center", "right"] = "left"
    fontFamily: str = Field(default='',exclude_if=lambda value:not value)
    italic: bool = Field(default=False,exclude_if=lambda value:not value)
    underline: bool = Field(default=False,exclude_if=lambda value:not value)

class ThemeSpec(Model):
    schemaVersion: Literal[1] = 1
    themeId: Id
    revision: int = Field(ge=1)
    fontFamily: str
    colors: dict[str, Color]
    textStyles: dict[str, TextStyle]

class Asset(Model):
    assetId: Id
    kind: Literal["image", "svg"]
    path: str
    sourceId: Id | None = None
    provenance: str
    locator: Locator | None = None
    sha256: str | None = Field(default=None, pattern=r"^[a-fA-F0-9]{64}$")

class AssetManifest(Model):
    schemaVersion: Literal[1] = 1
    assets: list[Asset] = Field(default_factory=list)

class DataSeries(Model):
    name: str
    values: list[float] = Field(min_length=1)

class Dataset(Model):
    datasetId: Id
    categories: list[str] = Field(min_length=1)
    categoryLabel: str | None = Field(default=None,exclude_if=lambda value:value is None)
    series: list[DataSeries] = Field(min_length=1)
    unit: str
    period: str | None = None
    synthetic: bool
    sourceRefs: list[Locator] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_lengths(self):
        if any(len(s.values) != len(self.categories) for s in self.series):
            raise ValueError("Dataset categories and series values must have identical lengths")
        if not self.synthetic and not self.sourceRefs:
            raise ValueError("Real datasets require sourceRefs")
        return self

class Positioned(Model):
    id: Id
    boxPt: Box

class Text(Positioned):
    type: Literal["text"]
    text: str | None = None
    textFrom: Literal["headline"] | None = None
    style: str = "body"

    @model_validator(mode="after")
    def check_text(self):
        if (self.text is None) == (self.textFrom is None):
            raise ValueError("Set exactly one of text or textFrom")
        return self

class Table(Positioned):
    type: Literal["table"]
    rows: list[list[str | float]] = Field(min_length=2)
    fontSize: Positive = 17
    columnWidths: list[Positive] | None = None
    @model_validator(mode="after")
    def check_rows(self):
        width = len(self.rows[0])
        if not width or any(len(row) != width for row in self.rows):
            raise ValueError("Table rows must have the same nonzero width")
        if self.columnWidths and (len(self.columnWidths) != width or abs(sum(self.columnWidths)-self.boxPt.w) > 0.01):
            raise ValueError("Table columnWidths must match columns and table width in pt")
        self.rows=[[str(value) for value in row] for row in self.rows]
        return self

class Chart(Positioned):
    type: Literal["chart"]
    chartType: Literal["bar", "line"]
    dataRef: Id
    showValues: bool | None = Field(default=None, strict=True, exclude_if=lambda value:value is None)
    editability: Literal["data"] = "data"

class Shape(Positioned):
    type: Literal["shape"]
    shape: Literal["rect", "roundRect", "ellipse", "chevron", "rightArrow", "downArrow", "hexagon", "parallelogram", "triangle"] = "rect"
    fill: str
    line: str | None = None
    text: str | None = None
    style: str = "body"

class Image(Positioned):
    type: Literal["image"]
    assetRef: Id
    fit: Literal["contain", "cover"] = "cover"

class ConversionRef(Model):
    path: str
    sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")

class Svg(Positioned):
    type: Literal["svg"]
    assetRef: Id
    conversionRef: ConversionRef

class Connector(Model):
    id: Id
    type: Literal["connector"]
    sourceElementId: Id
    targetElementId: Id
    color: str = "accent"
    widthPt: Positive = 2

Element = Annotated[Text | Table | Chart | Shape | Image | Connector | Svg, Field(discriminator="type")]

class SlideSpec(Model):
    slideId: Id
    role: str
    layoutId: Id | None = None
    headline: str
    background: str = "paper"
    notes: str = ""
    claimIds: list[Id] = Field(default_factory=list)
    elements: list[Element] = Field(default_factory=list)

class Canvas(Model):
    widthPt: Positive = 960
    heightPt: Positive = 540
    @model_validator(mode="after")
    def ppt_limit(self):
        if not all(72 <= value <= 4032 for value in (self.widthPt, self.heightPt)):
            raise ValueError("PowerPoint canvas must be 1–56 inches")
        return self

class DeckSpec(Model):
    schemaVersion: Literal[1] = 1
    deckId: Id
    revision: int = Field(ge=1)
    canvas: Canvas
    themeRef: str
    slides: list[SlideSpec] = Field(min_length=1)

class RevisionOperation(Model):
    slideId: Id
    elementId: Id
    op: Literal["setText", "setStyle", "setBox", "replaceAsset", "updateData", "replaceSlide", "addElement", "removeElement", "setOrder"]
    value: dict | str

class RevisionPatch(Model):
    schemaVersion: Literal[1] = 1
    baseRevision: int = Field(ge=1)
    operations: list[RevisionOperation] = Field(min_length=1)
    manual: bool = Field(default=False,exclude_if=lambda value:not value)

class BuildManifest(Model):
    schemaVersion: Literal[1] = 1
    buildId: str
    deckId: Id
    revision: int
    status: Literal["running", "built", "rendered", "audited", "failed"]
    inputSha256: str
    startedAt: str
    finishedAt: str | None = None
    error: str | None = None
    outputSha256: str | None = None
    files: dict[str, str] = Field(default_factory=dict)
    fileHashes: dict[str, str] = Field(default_factory=dict)

def contained(project, relative):
    path = Path(relative)
    target = (Path(project) / path).resolve()
    if path.is_absolute() or not target.is_relative_to(Path(project).resolve()):
        raise ValueError(f"Project resource must stay inside project: {relative}")
    if not target.is_file():
        raise ValueError(f"Missing project resource: {relative}")
    return target

class OfficeSource(Model):
    path: str
    sha256: str
    snapshot: str
    snapshotSha256: str
    filename: str
    preservedObjects: int = 0

class Project(Model):
    schemaVersion: Literal[1] = 1
    brief: Brief
    sources: list[SourceRef] = Field(default_factory=list)
    documents: list[DocIR] = Field(default_factory=list)
    ledger: ClaimLedger = Field(default_factory=ClaimLedger)
    theme: ThemeSpec
    assetManifest: AssetManifest = Field(default_factory=AssetManifest)
    datasets: list[Dataset] = Field(default_factory=list)
    deck: DeckSpec
    officeSource: OfficeSource | None = Field(default=None,exclude_if=lambda value:value is None)

    @model_validator(mode="after")
    def references(self):
        def indexed(items, key, label):
            result = {getattr(item,key): item for item in items}
            if len(result) != len(items):
                raise ValueError(f"Duplicate {label} ID")
            return result
        sources = indexed(self.sources, "sourceId", "source")
        claims = indexed(self.ledger.claims, "claimId", "claim")
        assets = indexed(self.assetManifest.assets, "assetId", "asset")
        datasets = indexed(self.datasets, "datasetId", "dataset")
        indexed(self.deck.slides, "slideId", "slide")
        if self.deck.themeRef != f"{self.theme.themeId}@{self.theme.revision}":
            raise ValueError("deck.themeRef must match the theme ID and revision")
        required_colors = {"paper", "dark", "white", "ink", "soft", "line", "muted", "accent", "gold"}
        if missing := required_colors - self.theme.colors.keys():
            raise ValueError("Theme missing compiler colors: " + ", ".join(sorted(missing)))
        def location(loc):
            if loc.sourceId not in sources:
                raise ValueError(f"Unknown evidence source: {loc.sourceId}")
        for document in self.documents:
            if document.sourceId not in sources:
                raise ValueError("Unknown DocIR source: " + document.sourceId)
            indexed(document.blocks, "blockId", "block")
            for block in document.blocks:
                location(block.locator)
                if block.locator.sourceId != document.sourceId:
                    raise ValueError("DocIR block locator must reference its document source")
                if block.assetRef and block.assetRef not in assets:
                    raise ValueError("DocIR block references unknown asset: " + block.assetRef)
        for claim in claims.values():
            if any(i not in claims for i in claim.inputs):raise ValueError('Unknown calculation input: '+claim.claimId)
            if claim.datasetBinding and claim.datasetBinding.datasetId not in datasets:
                raise ValueError('Unknown claim dataset: '+claim.claimId)
            for loc in claim.evidence:
                location(loc)
            if claim.status == "verified" and claim.kind == "fact" and not claim.evidence:
                raise ValueError(f"Verified fact needs evidence: {claim.claimId}")
        indexed(self.ledger.conflicts,'conflictId','conflict')
        for conflict in self.ledger.conflicts:
            if any(i not in claims for i in conflict.claimIds):raise ValueError('Unknown conflict claim')
        for dataset in datasets.values():
            for loc in dataset.sourceRefs:
                location(loc)
        for asset in assets.values():
            if asset.sourceId and asset.sourceId not in sources:
                raise ValueError("Unknown asset source: " + asset.sourceId)
            if asset.locator:
                location(asset.locator)
                if asset.sourceId != asset.locator.sourceId:
                    raise ValueError("Asset locator must reference its asset source")
        def color(value):
            if value not in self.theme.colors and not re.fullmatch(r"[a-fA-F0-9]{6}",value):
                raise ValueError("Unknown theme color: " + value)
        for style in self.theme.textStyles.values():
            color(style.color)
        for slide in self.deck.slides:
            color(slide.background)
            local = indexed(slide.elements, "id", f"element in slide {slide.slideId}")
            for claim in slide.claimIds:
                if claim not in claims:
                    raise ValueError(f"{slide.slideId}: unknown claim {claim}")
            for e in slide.elements:
                at = f"{slide.slideId}/{e.id}"
                if hasattr(e, "boxPt"):
                    box = e.boxPt
                    if box.x + box.w > self.deck.canvas.widthPt + .01 or box.y + box.h > self.deck.canvas.heightPt + .01:
                        raise ValueError(at + ": boxPt exceeds canvas")
                if isinstance(e, (Text, Shape)) and e.style not in self.theme.textStyles:
                    raise ValueError(at + ": unknown text style " + e.style)
                if isinstance(e, Chart) and e.dataRef not in datasets:
                    raise ValueError(at + ": unknown dataset " + e.dataRef)
                if isinstance(e, Image) and (e.assetRef not in assets or assets[e.assetRef].kind != "image"):
                    raise ValueError(at + ": image requires image asset " + e.assetRef)
                if isinstance(e, Svg) and (e.assetRef not in assets or assets[e.assetRef].kind != "svg"):
                    raise ValueError(at + ": svg requires svg asset " + e.assetRef)
                if isinstance(e, Shape):
                    color(e.fill)
                    if e.line: color(e.line)
                if isinstance(e, Connector):
                    color(e.color)
                    if e.sourceElementId == e.targetElementId or not all(isinstance(local.get(k),Shape) for k in (e.sourceElementId,e.targetElementId)):
                        raise ValueError(at + ": connector requires two different shape endpoints on this slide")
        return self

def load_project(project):
    root = Path(project).resolve()
    spec = Project.model_validate(read_json(root / "project.json"))
    if spec.officeSource:
        for path,digest in [(spec.officeSource.path,spec.officeSource.sha256),(spec.officeSource.snapshot,spec.officeSource.snapshotSha256)]:
            if sha256(contained(root,path))!=digest:raise ValueError('Office 来源文件已改变，请重新导入')
    for item in [*spec.sources, *spec.assetManifest.assets]:
        path = contained(root, item.path)
        if item.sha256 and sha256(path) != item.sha256.lower():
            raise ValueError("Resource hash mismatch: " + item.path)
    return spec

def export_schemas():
    from ..runtime import APP
    from ..layouts import LayoutCatalog, LayoutContent
    from ..ingest.models import PdfSelection, DataSelections
    from ..planning.models import PlanningInput, Outline, AssetPlan
    from ..providers import ProviderConfig
    from ..providers.diagnostics import DiagnosticRequest
    from ..providers.tasks import MaterialDigest
    from ..planning.draft_models import DraftPage,DraftContent,OutlineResponse,OutlineGenerateRequest,OutlineChatRequest,OutlineSaveRequest,OutlineSnapshot
    from ..pipeline.models import PipelineInput
    from ..agent.models import SavedTask, SavedTaskEvent, TaskReply, TaskControl, TaskFollowup, TaskRebase
    from ..agent.memory import MemoryItem,ProjectMemory
    from ..agent.vision import VisualIssue,VisualOpinion
    from ..agent.capabilities import CapabilityTest
    from ..agent.goal import VisualDecision
    from ..agent.skills import VisualSkillInvocation,VisualSkillDecision
    from ..agent.conversation import ConversationAnswer, ConversationRound, ConversationContext
    from ..agent.goal import GoalRequest, Decision, InspectionDecision, ExportDecision, ImageDecision, ConversationDecision
    from ..agent.skills import SkillSpec, WorkflowStage, WorkflowSpec, SkillBundle, SkillInvocation, SkillDecision, InspectionSkillInvocation, InspectionSkillDecision, ExportSkillInvocation, ExportSkillDecision, ImageSkillInvocation, ImageSkillDecision, ConversationSkillInvocation, ConversationSkillDecision
    from ..agent.quality import QualityIssue, QualityCheck, QualityReport
    from ..template_index import TemplateLabels
    from ..planning.materials import ReadingNotes,CondensedNotes
    from ..settings import Appearance, ImageModelConfig
    for cls in (Brief, SourceRef, DocIR, ClaimLedger, ThemeSpec, DeckSpec,
                AssetManifest, BuildManifest, RevisionPatch, OfficeSource, Project, LayoutCatalog, LayoutContent, PdfSelection, DataSelections,
                PlanningInput, Outline, AssetPlan, ProviderConfig, MaterialDigest, PipelineInput, SavedTask, SavedTaskEvent, Appearance, ImageModelConfig, GoalRequest, Decision,
                SkillSpec, WorkflowStage, WorkflowSpec, SkillBundle, SkillInvocation, SkillDecision, TaskReply, TaskControl,
                TaskFollowup, TaskRebase,MemoryItem,ProjectMemory,VisualIssue,VisualOpinion,CapabilityTest,VisualDecision,VisualSkillInvocation,VisualSkillDecision,ConversationAnswer, ConversationRound, ConversationContext,
                InspectionDecision, InspectionSkillInvocation, InspectionSkillDecision, QualityIssue, QualityCheck, QualityReport,
                ExportDecision, ExportSkillInvocation, ExportSkillDecision,ImageDecision,ImageSkillInvocation,ImageSkillDecision,
                ConversationDecision,ConversationSkillInvocation,ConversationSkillDecision,DiagnosticRequest,TemplateLabels,ReadingNotes,CondensedNotes,DraftPage,DraftContent,OutlineResponse,OutlineGenerateRequest,OutlineChatRequest,OutlineSaveRequest,OutlineSnapshot):
        write_json(APP / "schemas" / (cls.__name__ + ".schema.json"), cls.model_json_schema())
