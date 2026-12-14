"""Does an explanation come from the same period as the figures it explains?

"Inventory grew 112% in FY2026, attributed to a product ramp" is wrong if the passage about the
ramp describes a later quarter, even though every figure and every word can be found.
"""

from __future__ import annotations

import re

from thesis.evidence.pack import EvidencePack
from thesis.models import Passage

CAUSE = re.compile(
    r"\b(?:attribut\w+ to|(?:due|owing|thanks) to|driven by|because(?: of)?|caused by|led by|"
    r"result\w* (?:of|from)|stem\w* from|explained by|reflect(?:s|ed|ing)|supported by|"
    r"on the back of)\b(?P<reason>[^.;]*)", re.I)
FISCAL = re.compile(r"\b(?:(Q[1-4]|[369]M)\s?)?FY\s?(\d{4})\b")
SENTENCE = re.compile(r"(?<=[.!?;])\s+(?=[A-Z\"'])")
COMMON = {"the", "and", "for", "its", "their", "with", "that", "this", "from", "into", "such",
          "company", "increase", "increased", "decrease", "growth", "growing", "higher", "lower",
          "strong", "continued", "overall", "fiscal", "year", "quarter"}


def _stems(text: str) -> set[str]:
    words = re.findall(r"[a-z][a-z-]{2,}", text.lower())
    return {w[:6] for w in words if w not in COMMON}


def _year(period: str) -> str:
    match = FISCAL.search(period)
    return match.group(2) if match else ""


def _periods(text: str) -> set[str]:
    return {" ".join(filter(None, (m.group(1), f"FY{m.group(2)}"))) for m in FISCAL.finditer(text)}


def _only_past_years(text: str, pack: EvidencePack, refs: list[str]) -> str:
    """The latest year if every period is a full fiscal year, else ""."""
    periods = _periods(text) or {
        f.period for r in refs if (f := pack.fact(r)) and not f.period.startswith("at ")}
    if not periods or any(not p.startswith("FY") for p in periods):
        return ""
    return max(periods)


def _other_period(passage: Passage, year: str, pack: EvidencePack) -> str:
    """The passage's period if it clearly is not `year`."""
    covers = pack.covers(passage)
    if not covers or covers == year:
        return ""
    # a later filing may still talk about the earlier year
    if re.search(rf"\bfiscal (?:year )?{_year(year)}\b|\bFY\s?{_year(year)}\b", passage.text, re.I):
        return ""
    return covers


def explanation_mismatches(statement: str, refs: list[str], pack: EvidencePack) -> list[str]:
    """Reasons given for one period that the cited passages only give for another."""
    passages = [p for r in refs if (p := pack.passage(r))]
    found = []
    previous = ""
    for sentence in SENTENCE.split(statement):
        match = CAUSE.search(sentence)
        # "This growth is attributed to..." takes its period from the sentence before
        scope = sentence if _periods(sentence) else f"{previous} {sentence}"
        previous = scope
        if not match:
            continue
        year = _only_past_years(scope, pack, refs)
        reason = _stems(match.group("reason"))
        if not year or not reason:
            continue
        backing = [p for p in passages
                   if len(reason & _stems(p.text)) >= max(1, round(0.6 * len(reason)))]
        others = [_other_period(p, year, pack) for p in backing]
        if backing and all(others):
            found.append(f"The reason given for {year} comes from a passage about {others[0]}.")
    return found


def quote_mismatch(quote: str, statement: str, refs: list[str], pack: EvidencePack) -> str:
    """Set when a quotation with figures describes a different period from the claim."""
    year = _only_past_years(statement, pack, refs)
    if not year or not re.search(r"\d", quote):
        return ""
    wanted = " ".join(quote.lower().split())
    for ref in refs:
        passage = pack.passage(ref)
        if passage and wanted in " ".join(passage.text.lower().split()):
            if other := _other_period(passage, year, pack):
                return f"The quotation is about {other}, but the claim's figures are for {year}."
    return ""
