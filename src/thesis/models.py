"""Shared data models. Every number shown to a user or a model is a `Fact`."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

Unit = Literal["USD", "USD/share", "shares", "percent", "ratio"]


class Source(BaseModel):
    accession: str
    form: str
    filed: date
    url: str
    concept: str = ""


class Fact(BaseModel):
    id: str = ""
    metric: str
    label: str
    value: float
    unit: Unit
    period: str  # "FY2026", "Q3 FY2027", "9M FY2027", "at 2026-10-25"
    end: date
    start: date | None = None
    sources: list[Source] = Field(default_factory=list)
    formula: str = ""  # set for values calculated by THESIS
    inputs: list[str] = Field(default_factory=list)  # ids of the facts used
    note: str = ""  # restatement, definition change, partial coverage

    @property
    def display(self) -> str:
        return format_value(self.value, self.unit)


def format_value(value: float, unit: Unit) -> str:
    sign = "-" if value < 0 else ""
    v = abs(value)
    if unit == "percent":
        return f"{sign}{v:.1f}%"
    if unit == "ratio":
        return f"{sign}{v:.2f}x"
    if unit == "USD/share":
        return f"{sign}${v:,.2f}"
    prefix = "$" if unit == "USD" else ""
    for size, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if v >= size:
            return f"{sign}{prefix}{v / size:,.2f}{suffix}"
    return f"{sign}{prefix}{v:,.0f}"


class Company(BaseModel):
    ticker: str
    cik: int
    name: str
    sic: str = ""
    industry: str = ""
    exchange: str = ""
    fiscal_year_end: str = ""


class Financials(BaseModel):
    company: Company
    facts: list[Fact]
    annual_periods: list[str]
    interim_period: str = ""
    missing: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    def get(self, metric: str, period: str) -> Fact | None:
        return next((f for f in self.facts if f.metric == metric and f.period == period), None)

    def by_id(self, fact_id: str) -> Fact | None:
        return next((f for f in self.facts if f.id == fact_id), None)

    def series(self, metric: str) -> list[Fact]:
        return sorted((f for f in self.facts if f.metric == metric), key=lambda f: f.end)


class Passage(BaseModel):
    id: str = ""
    text: str
    section: str  # "10-K · Risk factors"
    kind: Literal["filing", "guidance"] = "filing"
    source: Source
    topic: str = ""


class FilingText(BaseModel):
    passages: list[Passage]
    documents: list[Source]
    warnings: list[str] = Field(default_factory=list)
