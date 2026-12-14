"""Does the latest quarter agree with the last full year? Calculated, never judged by a model."""

from __future__ import annotations

import re

from pydantic import BaseModel

from thesis.evidence.pack import EvidencePack
from thesis.evidence.verify import DOWN, UP, CheckedClaim, base_metric
from thesis.models import Fact

# measure -> the fact that records how it moved
MOVEMENT = {
    "revenue": "revenue_growth", "net_income": "net_income_growth",
    "gross_margin": "gross_margin_change", "operating_margin": "operating_margin_change",
}
# Wording about the present or future. A claim that only reports a past year is left alone.
ONGOING = re.compile(r"\b(could|may|might|will|would|can|is|are|remains?|current\w*|now|ongoing|"
                     r"continu\w*|risks?|pressures?)\b", re.I)


SPEEDING_UP = re.compile(r"\b(accelerat\w+|sped up|speed\w* up)\b", re.I)


class Trend(BaseModel):
    annual: Fact
    latest: Fact

    @property
    def reversed(self) -> bool:
        return self.annual.value * self.latest.value < 0

    def describe(self) -> str:
        name = self.latest.metric.rsplit("_", 1)[0].replace("_", " ").capitalize()
        if self.latest.metric.endswith("_change"):
            compared = (f"{name} changed by {self.latest.value:+.1f} points in "
                        f"{self.latest.period}, after {self.annual.value:+.1f} points in "
                        f"{self.annual.period}")
        else:
            compared = (f"{name} growth was {self.latest.display} in {self.latest.period}, "
                        f"against {self.annual.display} in {self.annual.period}")
        if self.reversed:
            return f"{compared}: the direction has reversed."
        if self.latest.metric.endswith("_growth") and self.latest.value > 0:
            pace = "faster" if self.latest.value > self.annual.value else "slower"
            return f"{compared}: the latest quarter is growing {pace}."
        return f"{compared}: same direction."


def trends_for(cited: list[str], pack: EvidencePack) -> list[Trend]:
    """Trends for the measures a claim cites."""
    families = {base_metric(f.metric) for ref in cited if (f := pack.fact(ref))}
    out = []
    for family, movement in MOVEMENT.items():
        if family not in families:
            continue
        rows = [f for f in pack.facts if f.metric == movement]
        annual = max((f for f in rows if f.period.startswith("FY")),
                     key=lambda f: f.end, default=None)
        latest = max((f for f in rows if f.period.startswith("Q")),
                     key=lambda f: f.end, default=None)
        if annual and latest and latest.end > annual.end:
            out.append(Trend(annual=annual, latest=latest))
    return out


def stale_trends(checked: CheckedClaim, pack: EvidencePack) -> list[Trend]:
    """Reversed trends that the claim still presents as current without saying so."""
    cited = checked.claim.evidence_ids
    words = f"{checked.text} {checked.implication}"
    if not ONGOING.search(words):
        return []
    return [t for t in trends_for(cited, pack)
            if t.reversed and t.latest.id not in cited
            and (DOWN if t.annual.value < 0 else UP).search(words)]


def pace_checks(checked: CheckedClaim, pack: EvidencePack) -> list[Trend]:
    """Growth trends to state when a claim says growth is speeding up."""
    if not SPEEDING_UP.search(f"{checked.text} {checked.implication}"):
        return []
    return [t for t in trends_for(checked.claim.evidence_ids, pack)
            if t.latest.metric.endswith("_growth")]
