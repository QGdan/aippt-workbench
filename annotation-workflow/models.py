"""Versioned staging-only visual annotation contracts. Pydantic v2 emits standard JSON Schema."""
from typing import Annotated, Generic, Literal, TypeVar
from pydantic import BaseModel, ConfigDict, Field, create_model, model_validator

VERSION="overview-visual/1"
PROTOCOL="overview-agent/1"
SHA=Annotated[str,Field(pattern=r"^[0-9a-f]{64}$")]
RID=Annotated[str,Field(pattern=r"^[0-9a-f]{32}$")]
Pos=Annotated[int,Field(ge=1)]
S=TypeVar("S")
class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid", strict=True)
class Evidence(Strict):
    source_page:Pos
    sheet_position:Pos
    sheet_sha256:SHA
    bbox_xywh_px:Annotated[list[Annotated[int,Field(ge=0)]],Field(min_length=4,max_length=4)]
class Decision(Strict,Generic[S]):
    status:Literal["observed","inferred","needs-review","unobservable"]
    values:Annotated[list[S],Field(max_length=12)]
    pages:Annotated[list[Pos],Field(min_length=1,max_length=12)]
    reason:Annotated[str,Field(min_length=2,max_length=200)]
    @model_validator(mode="after")
    def consistent(self):
        if len(set(self.values))!=len(self.values) or len(set(self.pages))!=len(self.pages):raise ValueError("重复候选值／证据页")
        if (self.status in ("observed","inferred"))!=bool(self.values):raise ValueError("有据值与状态冲突；不可判时 values=[] 并说明原因")
        if not self.reason.strip():raise ValueError("reason 不能为空")
        return self
V={
"scene":"report pitch defense training teaching event product research portfolio introduction meeting other",
"audience":"management customer reviewer student public staff expert investor other",
"style":"academic business editorial traditional minimalist flat festive technology illustrative formal playful other",
"palette":"white black gray blue green gold red yellow orange purple cyan pink brown dark light mixed multicolor monochrome other",
"canvas":"landscape portrait square ultra-wide approximately-16:9 approximately-4:3 other",
"visualGrammar":"top-title side-title center-title fixed-footer numbered-page grid large-photo recurring-band recurring-brand-motif ornament plain-background texture whitespace variable-grid other",
"typography":"large-title prominent-heading small-caption serif-like sans-like calligraphic-like bold-accent mixed-hierarchy weak-hierarchy visible-Chinese visible-Latin other",
"quality":"consistent variable clear-hierarchy weak-hierarchy dense moderate sparse low-contrast visible-clipping blurred mixed-density mixed-quality other",
"role":"cover contents section content narrative comparison process timeline hierarchy relationship data-evidence table case-study image-focus quotation summary conclusion closing other",
"relation":"single-focus parallel comparison sequence time-series hierarchy network cause-effect part-whole spatial trend examples headline-detail none-visible other",
"visualFootprint":"full-bleed left-image right-image top-image center-image left-text right-text top-title split-half unequal-columns multi-column stacked grid cards band centered large-whitespace other",
"backgroundDependency":"plain-appearance decorative-background photo-background repeating-family-motif continuous-with-frame brand-like-element unclear-separation other",
"paletteCompatibility":"visually-neutral uses-accent fixed-color-looking photo-colors color-coded-series dark-on-light light-on-dark mixed other",
"slots":"heading-region body-text-region caption-region hero-image-region small-image-region icon-region numeric-region chart-region table-region no-clear-region other",
"objects":"visible-text photo-like icon-like shape-like chart-like table-like diagram-like map-like full-image-like decoration other",
"qualityEvidence":"readable-for-role readable-detail tiny-text blur blocked visible-clipping low-contrast stretched clean visible-placeholder crowded sparse other",
}
V={k:v.split() for k,v in V.items()}
FD=["scene","audience","style","palette","canvas","visualGrammar","typography","quality"]
PD=["role","relation","visualFootprint","backgroundDependency","paletteCompatibility","slots","objects","qualityEvidence"]
NATIVE=["editable","minimum-font","source-font","master","token-mapping","background-independence","replaceable-slot","object-path","animation","usage-rights","exact-canvas","source-palette","other"]
class Native(Strict):
    status:Literal["not-checked","needs-original","needs-rights"]
    requested_fields:Annotated[list[Literal[tuple(NATIVE)]],Field(max_length=15)]
    reason:Annotated[str,Field(max_length=200)]
    @model_validator(mode="after")
    def valid(self):
        if (self.status=="not-checked") != (not self.requested_fields):raise ValueError("native 请求状态和字段不一致")
        if self.status!="not-checked" and len(self.reason.strip())<2:raise ValueError("须说明实际核查需求")
        if self.status=="needs-rights" and self.requested_fields!=["usage-rights"]:raise ValueError("授权须单独核许可证据")
        if self.status=="needs-original" and "usage-rights" in self.requested_fields:raise ValueError("打开PPT不能验证授权")
        return self
def labels(name,fields):
    return create_model(name,__base__=Strict,**{k:(Decision[Literal[tuple(V[k])]],...) for k in fields})
FamilyLabels=labels("FamilyLabels",FD)
PageLabels=labels("PageLabels",PD)
class Base(Strict):
    schema_version:Literal["overview-visual/1"]
    protocol:Literal["overview-agent/1"]
    manifest_id:SHA
    snapshot:Pos
    resource_id:RID
    source_sha256:SHA
    reading:Literal["sheet","crop","mixed"]
    evidence:Annotated[list[Evidence],Field(min_length=1,max_length=40)]
    native:Native
    @model_validator(mode="after")
    def field_evidence(self):
        ids={e.source_page for e in self.evidence}
        if len(ids)!=len(self.evidence):raise ValueError("同一原页证据重复")
        for field in type(self.labels).model_fields:
            c=getattr(self.labels,field)
            if any(x in c.reason.lower() for x in ("可编辑","可替换","可跨套","商业授权","可商用","原生图表","原生表格","shape id","native chart","native table","commercial license","editable","cross-family")):
                raise ValueError(field+" 视觉理由不能作原生/权利声明；这类事项写入独立 native 请求")
            if not set(c.pages)<=ids:raise ValueError(field+" 引用了未绑定的证据页")
            if field in ("scene","audience") and c.status=="observed":raise ValueError("场景/受众是适用性推断，不是原作者事实")
        if self.kind=="page":
            if ids!={self.source_page}:raise ValueError("页记录只能引用本页")
            if len(self.labels.role.values)>1:raise ValueError("只填一个首要职责")
        return self
class FamilyRow(Base):
    kind:Literal["family"]
    source_page:None
    labels:FamilyLabels
class PageRow(Base):
    kind:Literal["page"]
    source_page:Pos
    labels:PageLabels

def check(row):
    if not isinstance(row,dict) or row.get("kind") not in ("page","family"):raise ValueError("kind 必须为 page/family")
    return (PageRow if row["kind"]=="page" else FamilyRow).model_validate(row).model_dump()
