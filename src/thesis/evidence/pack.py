"""Choose the facts and passages the agents are allowed to see and cite."""

from __future__ import annotations

from pydantic import BaseModel, Field

from thesis.evidence.search import PassageIndex
from thesis.models import Company, Fact, FilingText, Financials, Passage, Scale, Source

PASSAGE_BUDGET_CHARS = 13_500  # about 3,400 tokens
MAX_FILING_LAG_DAYS = 100

# (topic, search terms) in priority order; chosen to feed both sides of the argument.
TOPICS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Outlook", ("outlook", "expected to be", "guidance", "next quarter")),
    ("Demand and growth", ("demand", "revenue increased", "revenue was up", "growth driven by")),
    ("Margins", ("gross margin", "operating expenses", "pricing", "cost increases")),
    ("Competition", ("competition", "competitors", "competitive position", "market share")),
    ("Concentration", ("percentage of total revenue", "direct customer", "limited number of",
                       "concentration")),
    ("Advantages", ("competitive advantage", "platform", "ecosystem", "brand", "scale",
                    "leadership")),
    ("Supply and inventory", ("supply", "inventory provisions", "purchase obligations",
                              "capacity", "suppliers")),
    ("Regulation and legal", ("export controls", "tariffs", "antitrust", "litigation",
                              "regulatory")),
    ("Capital and liquidity", ("liquidity", "capital resources", "repurchase", "debt",
                               "commitments")),
)

# Risk-factor text is mostly hypothetical, so it should not answer these topics.
NOT_FROM_RISK_FACTORS = {"Outlook", "Demand and growth", "Margins", "Advantages",
                         "Capital and liquidity"}

# metric -> how many of the most recent fiscal years to show
ANNUAL_ROWS: tuple[tuple[str, int], ...] = (
    ("revenue", 5), ("revenue_growth", 3), ("gross_margin", 3), ("gross_margin_change", 1),
    ("operating_margin", 3), ("operating_margin_change", 1),
    ("net_income", 3), ("net_income_growth", 2), ("net_margin", 1),
    ("eps_diluted", 2), ("operating_cash_flow", 2), ("capex", 2), ("capex_growth", 1),
    ("free_cash_flow", 3), ("cash_conversion", 2), ("rd_intensity", 1), ("inventory", 2),
    ("inventory_growth", 1), ("receivables", 2), ("receivables_growth", 1), ("buybacks", 1),
    ("dividends", 1), ("diluted_shares_growth", 1), ("interest_expense", 1),
    ("current_ratio", 1), ("debt_to_equity", 1), ("total_debt", 2), ("net_cash", 1),
)
INTERIM_ROWS = ("revenue", "revenue_growth", "gross_margin", "gross_margin_change",
                "operating_margin", "operating_margin_change", "net_income",
                "net_income_growth", "eps_diluted")
YTD_ROWS = ("revenue_growth", "operating_cash_flow", "free_cash_flow", "capex_growth")
BALANCE_ROWS = ("cash", "short_term_investments", "inventory", "receivables", "total_debt",
                "net_cash", "current_ratio")


class EvidencePack(BaseModel):
    company: Company
    facts: list[Fact]
    passages: list[Passage]
    documents: list[Source] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    scales: dict[str, Scale] = Field(default_factory=dict)  # fact id -> size next to the company

    def fact(self, ref: str) -> Fact | None:
        return next((f for f in self.facts if f.id == ref), None)

    def passage(self, ref: str) -> Passage | None:
        return next((p for p in self.passages if p.id == ref), None)

    @property
    def ids(self) -> list[str]:
        return [f.id for f in self.facts] + [p.id for p in self.passages]

    def covers(self, p: Passage) -> str:
        """The reporting period a passage describes ("FY2026", "Q3 FY2027"), or "" if unsure."""
        wanted = "FY" if p.source.form.startswith("10-K") else "Q"
        ended = [f for f in self.facts if f.end <= p.source.filed
                 and f.period.startswith(("FY", "Q"))]
        if not ended:
            return ""
        latest = max(ended, key=lambda f: f.end)
        # a much older period means the figures for this filing are not available yet
        if (p.source.filed - latest.end).days > MAX_FILING_LAG_DAYS:
            return ""
        if wanted == "FY" and not latest.period.startswith("FY"):
            return ""
        return latest.period

    def fact_line(self, f: Fact) -> str:
        return f"{f.id} | {f.label} | {f.period} | {f.display}"

    def passage_block(self, p: Passage) -> str:
        tag = "MANAGEMENT GUIDANCE" if p.kind == "guidance" else p.section
        period = f", covers {covers}" if (covers := self.covers(p)) else ""
        return f"{p.id} [{tag}{period}, filed {p.source.filed}]\n{p.text}"

    def render(self, refs: list[str] | None = None) -> str:
        """The evidence as prompt text, optionally limited to some references."""
        facts = [f for f in self.facts if refs is None or f.id in refs]
        passages = [p for p in self.passages if refs is None or p.id in refs]
        parts = ["FINANCIAL FACTS (from SEC filings)", *map(self.fact_line, facts)]
        if passages:
            parts += ["", "FILING PASSAGES", *(self.passage_block(p) for p in passages)]
        if refs is None and self.missing:
            parts += ["", "NOT AVAILABLE: " + ", ".join(self.missing)]
        return "\n".join(parts)


def select_facts(financials: Financials) -> list[Fact]:
    years = financials.annual_periods
    chosen: list[Fact] = []
    for metric, count in ANNUAL_ROWS:
        chosen += [f for period in years[-count:] if (f := financials.get(metric, period))]
    interim = financials.interim_period
    if interim:
        chosen += [f for m in INTERIM_ROWS if (f := financials.get(m, interim))]
        ytd = next((f.period for f in financials.facts
                    if f.period.endswith(interim.split()[-1]) and f.period[:2] in ("6M", "9M")),
                   None)
        if ytd:
            chosen += [f for m in YTD_ROWS if (f := financials.get(m, ytd))]
        latest = next((f.period for f in financials.facts if f.period.startswith("at ")), None)
        if latest:
            chosen += [f for m in BALANCE_ROWS if (f := financials.get(m, latest))]
    return chosen


def _is_prose(text: str) -> bool:
    """False for table remnants; the figures already come from XBRL."""
    words = text.split()
    lettered = sum(any(c.isalpha() for c in w) for w in words)
    return (sum(c.isdigit() for c in text) < 0.09 * len(text)
            and lettered >= 0.78 * len(words))


def select_passages(passages: list[Passage],
                    budget: int = PASSAGE_BUDGET_CHARS) -> list[Passage]:
    """Round-robin across topics until the budget is spent, favouring recent documents."""
    passages = [p for p in passages if _is_prose(p.text)]
    if not passages:
        return []
    index = PassageIndex(passages)
    ranked: dict[str, list[Passage]] = {}
    for topic, terms in TOPICS:
        hits = index.search(terms, limit=12)

        def score(hit: tuple[float, Passage], topic: str = topic) -> float:
            value, passage = hit
            boost = 1.0
            if "Management discussion" in passage.section:
                boost *= 1.35
            if passage.source.form in ("10-Q", "8-K"):
                boost *= 1.15
            if "Risk factors" in passage.section and topic in NOT_FROM_RISK_FACTORS:
                boost *= 0.4
            if topic == "Outlook" and passage.kind == "guidance":
                boost *= 2.5
            return value * boost

        ranked[topic] = [p for _, p in sorted(hits, key=score)]

    chosen: list[Passage] = []
    seen: set[str] = set()
    used = 0
    for _round in range(3):
        for topic, _ in TOPICS:
            for candidate in ranked[topic]:
                key = candidate.text[:200]
                if key in seen or used + len(candidate.text) > budget:
                    continue
                seen.add(key)
                used += len(candidate.text)
                chosen.append(candidate.model_copy(update={"topic": topic}))
                break
    return chosen


def build_pack(financials: Financials, text: FilingText) -> EvidencePack:
    passages = select_passages(text.passages)
    for number, passage in enumerate(passages, start=1):
        passage.id = f"P{number}"
    return EvidencePack(
        company=financials.company, facts=select_facts(financials), passages=passages,
        documents=text.documents, missing=financials.missing,
        warnings=financials.warnings + text.warnings)
