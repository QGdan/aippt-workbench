from typing import Literal
from pydantic import Field
from ..contracts import Model,Id


class ImportInput(Model):
    file: str
    sourceId: Id
    origin: str
    selection: str | None = None
    xparseJson: str | None = None
    providerPdf: str | None = None


class PipelineInput(Model):
    schemaVersion: Literal[1] = 1
    provider: str | None = None
    seedPlan: str
    instruction: str = Field(min_length=1)
    imports: list[ImportInput] = Field(default_factory=list)
    theme: str | None = None
    layouts: str | None = None
    stopAfter: Literal['model','plan','build','preview','render','audit'] = 'audit'
    editProbe: bool = True
