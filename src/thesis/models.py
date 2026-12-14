"""Shared data models. Every number shown to a user or a model is a `Fact`."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, model_validator

Unit = Literal["USD", "USD/share", "shares", "percent", "points", "ratio"]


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
    if unit == "points":
        return f"{sign}{v:.1f} points"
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


Side = Literal["bull", "bear"]
ClaimKind = Literal["historical_fact", "management_guidance", "interpretation"]
Topic = Literal["growth", "profitability", "cash_flow", "balance_sheet", "competition",
                "concentration", "supply", "regulation", "capital_return", "outlook", "moat"]


class Claim(BaseModel):
    title: str
    statement: str  # what the evidence shows
    implication: str = ""  # why it matters; always AI interpretation
    evidence_ids: list[str] = Field(min_length=1)
    topic: Topic
    quote: str = ""
    counterpoint: str = ""
    disproof: str = ""
    kind: ClaimKind = "interpretation"  # assigned by code, never by the model

    @model_validator(mode="before")
    @classmethod
    def merge_citations(cls, data):
        """Models cite figures and passages separately; store them as one list."""
        if isinstance(data, dict) and "evidence_ids" not in data:
            refs = [*data.get("fact_ids", []), *data.get("passage_ids", [])]
            data = {**data, "evidence_ids": list(dict.fromkeys(refs))}
        return data


class Thesis(BaseModel):
    summary: str
    claims: list[Claim] = Field(min_length=3, max_length=5)


Label = Literal["supported", "partly_supported", "unsupported", "contradicted"]
Materiality = Literal["high", "medium", "low"]

MATTERS, LARGE = 1.0, 5.0  # percent of revenue, assets or income


class Scale(BaseModel):
    """The size of one fact relative to the company."""

    share: float  # percent
    base: str  # what it is a percentage of
    is_change: bool
    label: str
    history: str = ""

    @property
    def level(self) -> Materiality:
        return "high" if self.share >= LARGE else "medium" if self.share >= MATTERS else "low"

    def describe(self) -> str:
        share = f"{self.share:.1f}%" if self.share >= 0.1 else "less than 0.1%"
        subject = f"change in {self.label}" if self.is_change else self.label
        text = f"{subject[0].upper()}{subject[1:]}: {share} of {self.base}"
        return f"{text}; {self.history}." if self.history else f"{text}."


class Ruling(BaseModel):
    reason: str  # the Referee's words
    label: Label
    materiality: Materiality
    notes: list[str] = Field(default_factory=list)  # written by code, not the model
    # sizes behind `materiality`; empty when it is the Referee's opinion
    scale: list[str] = Field(default_factory=list)


class Contradiction(BaseModel):
    claim_a: str
    claim_b: str
    explanation: str


class Synthesis(BaseModel):
    contradictions: list[Contradiction] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    key_question: str
    watch_next: list[str] = Field(default_factory=list)
    assessment: str
