"""Explicit source selections and provider-to-original page bindings."""
from typing import Literal
from pydantic import Field,model_validator
from ..contracts import Model,Id,Locator


class SeriesSelection(Model):
    name: str = Field(min_length=1)
    cells: str = Field(pattern=r'^[A-Z]+[1-9][0-9]*:[A-Z]+[1-9][0-9]*$')


class DatasetSelection(Model):
    datasetId: Id
    sheet: str | None = None
    categories: str = Field(pattern=r'^[A-Z]+[1-9][0-9]*:[A-Z]+[1-9][0-9]*$')
    series: list[SeriesSelection] = Field(min_length=1)
    unit: str = Field(min_length=1)
    unitCell: str = Field(pattern=r'^[A-Z]+[1-9][0-9]*$')
    period: str = Field(min_length=1)
    periodCells: str = Field(pattern=r'^[A-Z]+[1-9][0-9]*:[A-Z]+[1-9][0-9]*$')
    upstreamRefs: list[Locator] = Field(default_factory=list)


class DataSelections(Model):
    schemaVersion: Literal[1] = 1
    datasets: list[DatasetSelection] = Field(min_length=1)


class PdfPage(Model):
    pageIndex: int = Field(ge=0)
    printedPage: str | None = None


class PdfSelection(Model):
    schemaVersion: Literal[1] = 1
    sourceSha256: str = Field(pattern=r'^[a-f0-9]{64}$')
    pages: list[PdfPage] = Field(min_length=1)
    inputPdfSha256: str | None = Field(default=None,pattern=r'^[a-f0-9]{64}$')
    resultSha256: str | None = Field(default=None,pattern=r'^[a-f0-9]{64}$')
    @model_validator(mode='after')
    def unique(self):
        if len({p.pageIndex for p in self.pages})!=len(self.pages): raise ValueError('Duplicate original pageIndex')
        return self
