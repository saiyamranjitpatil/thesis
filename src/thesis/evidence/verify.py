"""Code checks that run before any model judges a claim. A failure here is final.

1. every cited ID exists;
2. every figure matches a cited fact (value, name and period) or appears in a cited passage;
3. a quotation appears word for word in a cited passage;
4. direction words agree with the figures, and reported results are not called forecasts;
5. an explanation comes from a passage about the same period (limits the rating, not final).
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from thesis.evidence.pack import EvidencePack
from thesis.evidence.periods import explanation_mismatches, quote_mismatch
from thesis.models import Claim, ClaimKind, Fact, format_value

# fail: rejected. cap: at most partly supported. warn: shown, no effect on the rating.
Severity = Literal["fail", "cap", "warn"]

PLACEHOLDER = re.compile(r"[(\[]?\$?\{\s*([FP]\d+)\s*\}"
                         r"(\s*(?:%|percent\b|percentage points\b|points\b|billion\b|million\b|"
                         r"x\b))?[)\]]?")
NUMBER = re.compile(
    r"(?<![\w.])(-?\$?\s?-?\d[\d,]*(?:\.\d+)?)\s?(%|percentage points\b|points\b|percent\b|"
    r"trillion\b|billion\b|million\b|[TBMx]\b)?(?!\w)", re.I)
# Digits that name things rather than measure them.
LABELS = re.compile(
    r"\b(?:FY|CY)\s?\d{2,4}\b|\b(?:Q[1-4]|[369]M|H\d{1,3}|10-[KQ]|8-K|5G|3D|A\d{2,3}|B\d{2,3})\b|"
    r"\b(?:19|20)\d{2}\b|\b(?:January|February|March|April|May|June|July|August|September|"
    r"October|November|December)\s+\d{1,2}\b", re.I)
PERIOD = re.compile(r"\b(?:Q[1-4]|[369]M)?\s?FY\d{4}\b")
SENTENCE = re.compile(r"(?<=[.!?;])\s+(?=[A-Z\"'])")
SCALE = {"trillion": 1e12, "t": 1e12, "billion": 1e9, "b": 1e9, "million": 1e6, "m": 1e6}
UP = re.compile(r"\b(increas\w+|grew|grow\w+|rose|ris\w+|expand\w+|improv\w+|up|higher|"
                r"surg\w+|doubl\w+|accelerat\w+)\b", re.I)
DOWN = re.compile(r"\b(decreas\w+|declin\w+|fell|fall\w+|shr[au]nk\w*|contract(?:ed|ing|ion)|"
                  r"compress\w+|down|lower|drop\w+|deteriorat\w+|deceler\w+)\b", re.I)
FORWARD = re.compile(r"\b(will|expected|expects|projected|forecast\w*|is set to|poised|outlook|"
                     r"guid\w+)\b", re.I)

# What a sentence must mention before a figure of each metric may appear in it.
NAMES = {
    "revenue": r"revenue|sales|top.line", "gross_profit": r"gross profit",
    "gross_margin": r"margin", "operating_margin": r"margin", "net_margin": r"margin",
    "operating_income": r"operating (income|profit)", "net_income": r"income|profit|earnings",
    "eps_diluted": r"eps|per.share|earnings", "diluted_shares": r"share",
    "operating_cash_flow": r"operating|cash flow|cash from", "free_cash_flow": r"free cash|fcf",
    "fcf_margin": r"free cash|fcf", "cash_conversion": r"conver|free cash|fcf",
    "capex": r"capital (expenditure|spending|investment)|capex",
    "rd_expense": r"r&d|research", "rd_intensity": r"r&d|research",
    "sga_expense": r"sg&a|selling|administrative", "interest_expense": r"interest",
    "buybacks": r"repurchas|buyback|bought back", "dividends": r"dividend",
    "cash": r"cash", "short_term_investments": r"securities|investments",
    "receivables": r"receivable", "inventory": r"inventor", "total_debt": r"debt|borrow",
    "net_cash": r"net (cash|debt)", "debt_to_equity": r"debt.to.equity|debt/equity|leverage",
    "current_ratio": r"current ratio|liquidity", "equity": r"equity",
}


class Issue(BaseModel):
    layer: int
    severity: Severity
    message: str


class CheckedClaim(BaseModel):
    claim: Claim
    text: str  # statement with fact values inserted
    implication: str = ""
    issues: list[Issue] = Field(default_factory=list)

    @property
    def rejected(self) -> bool:
        return any(i.severity == "fail" for i in self.issues)

    @property
    def needs_repair(self) -> bool:
        return any(i.severity in ("fail", "cap") for i in self.issues)


def base_metric(metric: str) -> str:
    return re.sub(r"_(growth|change)$", "", metric)


def numbers_in(text: str) -> list[tuple[str, float, str, int]]:
    """(as written, value, unit word, decimals) for each measured figure."""
    found = []
    for match in NUMBER.finditer(LABELS.sub(" ", text)):
        raw, unit = match.group(1), (match.group(2) or "").lower()
        digits = raw.replace("$", "").replace(",", "").replace(" ", "")
        if not unit and "$" not in raw and "." not in digits and abs(float(digits)) <= 12:
            continue  # small counts such as "three customers" or "2 segments"
        decimals = len(digits.partition(".")[2])
        found.append((match.group(0).strip(), float(digits), unit, decimals))
    return found


def _same_value(value: float, unit: str, decimals: int, fact: Fact) -> bool:
    if unit in ("%", "percent"):
        if fact.unit not in ("percent", "points"):
            return False
        step = 1.0
    elif unit in ("points", "percentage points"):
        if fact.unit != "points":
            return False
        step = 1.0
    elif unit in SCALE:
        if fact.unit not in ("USD", "shares"):
            return False
        step = SCALE[unit]
    else:
        step = 1.0
    # allow the precision the writer chose, never looser than one percent
    allowed = max(0.51 * 10 ** -decimals * step, 1e-9)
    allowed = min(allowed, max(abs(fact.value) * 0.01, 0.051))
    return abs(abs(value * step) - abs(fact.value)) <= allowed


def _already_written(before: str, fact: Fact) -> bool:
    """True if the figure was typed just ahead of its own placeholder."""
    recent = SENTENCE.split(before)[-1][-60:]
    return any(_same_value(v, u, d, fact) for _, v, u, d in numbers_in(recent))


def render_statement(statement: str, pack: EvidencePack) -> tuple[str, list[str], list[str]]:
    """Insert fact values. Returns (text, ids referenced, unknown placeholders)."""
    used: list[str] = []
    unknown: list[str] = []
    out, position = "", 0
    for match in PLACEHOLDER.finditer(statement):
        out += statement[position:match.start()]
        position = match.end()
        ref = match.group(1)
        fact = pack.fact(ref)
        if ref.startswith("P") and pack.passage(ref):
            used.append(ref)  # a citation marker, not something to display
        elif fact is None:
            unknown.append(ref)
            out += match.group(0)
        else:
            used.append(ref)
            if not _already_written(out, fact):
                value = fact.value
                if value < 0 and DOWN.search(out[-24:]):
                    value = -value  # "declined by 3.9 points", not "by -3.9 points"
                if out and not out[-1].isspace() and out[-1] not in "($":
                    out += " "
                out = out.removesuffix("$") + format_value(value, fact.unit)
    out += statement[position:]
    out = re.sub(r"\s+([,.;:])", r"\1", re.sub(r"\s{2,}", " ", out))
    return out.strip(), used, unknown


def _normal(text: str) -> str:
    text = text.lower().translate(str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"',
                                                 "–": "-", "—": "-"}))
    return re.sub(r"\s+", " ", text).strip(" .,;:\"'")


def _period_after(sentence: str, written: str) -> str:
    """The period in wording such as "$60.92B in FY2024", or ""."""
    match = re.search(re.escape(written) + r"\s+(?:in|for|during)\s+(" + PERIOD.pattern[2:-2]
                      + r")\b", sentence)
    return match.group(1).strip() if match else ""


def _named(fact: Fact, sentence: str) -> bool:
    return bool(re.search(NAMES.get(base_metric(fact.metric), "."), sentence, re.I))


def attribute_figures(text: str, cited: list[Fact], pack: EvidencePack) -> list[str]:
    """Ids of facts the writer quoted correctly but did not list.

    Deliberately strict: the figure must be written exactly as the fact displays it, in a
    sentence that names the measure and the period.
    """
    found: list[str] = []
    for sentence in SENTENCE.split(text):
        periods = {p.strip() for p in PERIOD.findall(sentence)}
        for written, value, unit, decimals in numbers_in(sentence):
            if any(_same_value(value, unit, decimals, f) and _named(f, sentence) for f in cited):
                continue
            after = _period_after(sentence, written)
            bare = written.lstrip("-")
            for f in pack.facts:
                in_period = f.period == after if after else (
                    f.period in periods or f.period.startswith("at "))
                if f.display.lstrip("-") == bare and in_period and _named(f, sentence):
                    found.append(f.id)
                    break
    return found


def _unit_family(unit: str) -> str:
    """"B" and "billion" are the same unit, as are "%" and "percent"."""
    unit = unit.lower()
    return {"b": "billion", "m": "million", "t": "trillion", "percent": "%",
            "percentage points": "points"}.get(unit, unit)


def figure_problems(text: str, facts: list[Fact], passage_text: str,
                    context: str = "") -> list[str]:
    """Figures in `text` that the cited evidence does not back."""
    quoted = [(v, u) for _, v, u, _ in numbers_in(passage_text)]
    problems = []
    for sentence in SENTENCE.split(text):
        figures = numbers_in(sentence)
        periods = {p.strip() for p in PERIOD.findall(sentence)}
        for written, value, unit, decimals in figures:
            same = [f for f in facts if _same_value(value, unit, decimals, f)]
            named = [f for f in same if re.search(
                NAMES.get(base_metric(f.metric), "."), f"{sentence} {context}", re.I)]
            if named:
                after = _period_after(sentence, written)
                if after and not any(f.period == after or f.period.startswith("at ")
                                     for f in named):
                    problems.append(f"The figure '{written}' is for {named[0].period}, "
                                    f"not {after}.")
                    continue
                one_to_one = len(figures) == 1 and len(periods) == 1
                if one_to_one and not any(f.period in periods or f.period.startswith("at ")
                                          for f in named):
                    problems.append(f"The figure '{written}' is for {named[0].period}, "
                                    f"not {periods.pop()}.")
                continue
            if any(value == v and (not unit or _unit_family(unit) == _unit_family(u))
                   for v, u in quoted):
                continue
            if same:
                problems.append(f"The figure '{written}' is {same[0].label.lower()}, which the "
                                "sentence describes as something else.")
            else:
                problems.append(f"The figure '{written}' is not in the cited evidence.")
    return problems


def newer_data(cited: list[str], pack: EvidencePack) -> list[Fact]:
    """Later quarterly or year-to-date figures for measures a claim cites by fiscal year."""
    annual = {base_metric(f.metric) for ref in cited
              if (f := pack.fact(ref)) and f.period.startswith("FY")}
    return [f for f in pack.facts
            if base_metric(f.metric) in annual and f.period[:2] in ("Q1", "Q2", "Q3", "6M", "9M")
            and f.id not in cited]


def classify(text: str, cited_facts: list[Fact], guidance: bool) -> ClaimKind:
    if guidance and FORWARD.search(text):
        return "management_guidance"
    if cited_facts and not FORWARD.search(text) and not re.search(r"\b(may|might|could)\b", text):
        return "historical_fact"
    return "interpretation"


def check_claim(claim: Claim, pack: EvidencePack) -> CheckedClaim:
    issues: list[Issue] = []

    def add(layer: int, severity: Severity, message: str) -> None:
        if all(i.message != message for i in issues):
            issues.append(Issue(layer=layer, severity=severity, message=message))

    text, used, unknown = render_statement(claim.statement, pack)
    implication, more_used, more_unknown = render_statement(claim.implication, pack)
    title, _, _ = render_statement(claim.title, pack)
    cited = list(dict.fromkeys(claim.evidence_ids + used + more_used))
    missing = [r for r in cited if r not in pack.ids] + unknown + more_unknown
    if missing:
        add(1, "fail", f"Cites evidence that does not exist: {', '.join(sorted(set(missing)))}.")
    facts = [f for ref in cited if (f := pack.fact(ref))]
    for part in (text, implication, title):
        added = attribute_figures(part, facts, pack)
        cited += [r for r in added if r not in cited]
        facts = [f for ref in cited if (f := pack.fact(ref))]
    quote = _normal(claim.quote)
    if quote and not any(_normal(p.text).find(quote) >= 0
                         for ref in cited if (p := pack.passage(ref))):
        source = next((p for p in pack.passages if quote in _normal(p.text)), None)
        if source:  # the words are genuine, so cite where they really come from
            cited.append(source.id)
    passages = [p for ref in cited if (p := pack.passage(ref))]
    passage_text = " ".join(p.text for p in passages)

    for part, context in ((text, ""), (implication, text), (title, text)):
        for message in figure_problems(part, facts, passage_text, context):
            add(2, "fail", message)

    if quote and quote not in _normal(passage_text):
        add(3, "fail", "The quotation does not appear in the filings.")

    changes = [f for f in facts if f.metric.endswith(("_growth", "_change"))]
    if changes and all(base_metric(f.metric) in NAMES for f in changes):
        rising = all(f.value > 0 for f in changes)
        falling = all(f.value < 0 for f in changes)
        if falling and UP.search(text) and not DOWN.search(text):
            add(4, "fail", "Describes a rise, but the cited change is negative.")
        if rising and DOWN.search(text) and not UP.search(text):
            add(4, "fail", "Describes a fall, but the cited change is positive.")

    guidance = any(p.kind == "guidance" for p in passages)
    if facts and not passages and FORWARD.search(text):
        add(4, "fail", "Presents reported figures as a forecast.")

    for message in explanation_mismatches(text, cited, pack):
        add(5, "cap", message)
    if message := quote_mismatch(claim.quote, text, cited, pack):
        add(5, "warn", message)

    checked = claim.model_copy(update={
        "evidence_ids": cited, "title": title, "kind": classify(text, facts, guidance)})
    return CheckedClaim(claim=checked, text=text, implication=implication, issues=issues)


def drop_unbacked_sentences(text: str, pack: EvidencePack) -> str:
    """For summaries and caveats: keep only sentences whose figures the pack can back."""
    rendered, _, unknown = render_statement(text, pack)
    everything = " ".join(p.text for p in pack.passages)
    kept = [s for s in SENTENCE.split(rendered)
            if not figure_problems(s, pack.facts, everything) and "{" not in s]
    return "" if unknown else " ".join(kept).strip()
