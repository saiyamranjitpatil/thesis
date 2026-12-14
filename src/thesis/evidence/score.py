"""Scores are arithmetic on the Referee's labels and the code checks, never model output.

The balance says whose case is better evidenced. It is not a view on the share price.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from thesis.models import Label, Ruling

CLAIMS_PER_SIDE = 4
LABEL_WEIGHT: dict[Label, float] = {
    "supported": 1.0, "partly_supported": 0.5, "unsupported": 0.0, "contradicted": 0.0}
MATERIALITY_WEIGHT = {"high": 1.0, "medium": 0.7, "low": 0.4}
PASSAGE_ONLY_WEIGHT = 0.75  # no reported figure behind the claim
MIXED_BAND = 0.15

Balance = Literal["favours_bull", "mixed", "favours_bear", "insufficient"]
Confidence = Literal["high", "medium", "low"]


class Audited(BaseModel):
    """What scoring needs to know about one claim."""

    side: Literal["bull", "bear"]
    rejected: bool
    has_figure: bool
    ruling: Ruling | None = None


class SideScore(BaseModel):
    claims: int
    rejected: int
    stands: int  # supported or partly supported
    strength: float  # 0 to 1, weighted by materiality and type of evidence
    grounding: float  # share of claims that survived audit


class Verdict(BaseModel):
    balance: Balance
    confidence: Confidence
    bull: SideScore
    bear: SideScore
    notes: list[str]


def _side(claims: list[Audited]) -> SideScore:
    strength = grounded = 0.0
    stands = 0
    for c in claims:
        if c.rejected or c.ruling is None:
            continue
        weight = LABEL_WEIGHT[c.ruling.label]
        grounded += weight
        stands += weight > 0
        strength += (weight * MATERIALITY_WEIGHT[c.ruling.materiality]
                     * (1.0 if c.has_figure else PASSAGE_ONLY_WEIGHT))
    count = max(len(claims), 1)
    return SideScore(
        claims=len(claims), rejected=sum(c.rejected for c in claims), stands=stands,
        strength=round(strength / max(len(claims), CLAIMS_PER_SIDE), 3),
        grounding=round(grounded / count, 3))


def _balance(bull: SideScore, bear: SideScore) -> Balance:
    if bull.stands + bear.stands < 3:
        return "insufficient"
    difference = bull.strength - bear.strength
    if abs(difference) < MIXED_BAND:
        return "mixed"
    return "favours_bull" if difference > 0 else "favours_bear"


def _fragile(claims: list[Audited], balance: Balance) -> bool:
    """True if reversing any single ruling would change the balance."""
    for index, claim in enumerate(claims):
        if claim.ruling is None or claim.rejected:
            continue
        other = "unsupported" if LABEL_WEIGHT[claim.ruling.label] else "supported"
        flipped = list(claims)
        flipped[index] = claim.model_copy(update={
            "ruling": claim.ruling.model_copy(update={"label": other})})
        if _balance(_side([x for x in flipped if x.side == "bull"]),
                    _side([x for x in flipped if x.side == "bear"])) != balance:
            return True
    return False


def score(claims: list[Audited], missing_metrics: int = 0) -> Verdict:
    bull = _side([c for c in claims if c.side == "bull"])
    bear = _side([c for c in claims if c.side == "bear"])
    notes: list[str] = []
    standing = bull.stands + bear.stands
    balance = _balance(bull, bear)
    if balance == "insufficient":
        notes.append("Too few claims survived the audit to compare the two cases.")

    surviving = standing / max(len(claims), 1)
    if balance == "insufficient" or surviving < 0.5:
        confidence: Confidence = "low"
    elif surviving >= 0.75 and missing_metrics <= 2:
        confidence = "high"
    else:
        confidence = "medium"
    for name, side in (("Bull", bull), ("Bear", bear)):
        if side.rejected >= 2:
            confidence = "low"
            notes.append(f"{side.rejected} {name} claims failed the automated checks, so the "
                         "balance may reflect drafting errors more than the company.")
    if balance != "insufficient" and _fragile(claims, balance):
        confidence = "low"
        notes.append("Reversing one Referee ruling would change the balance.")
    if missing_metrics > 2:
        notes.append(f"{missing_metrics} financial measures were not available.")
    return Verdict(balance=balance, confidence=confidence, bull=bull, bear=bear, notes=notes)
