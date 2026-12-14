from datetime import date

import pytest

from tests.factories import COMPANY
from thesis.agents.referee import Assessment, claim_brief, finalise
from thesis.evidence.pack import EvidencePack
from thesis.evidence.scale import claim_scales, measure, measure_all
from thesis.evidence.verify import CheckedClaim
from thesis.models import Claim, Fact, Financials

YEARS = ("FY2022", "FY2023", "FY2024", "FY2025", "FY2026")


def build():
    facts = []

    def add(metric, period, value, unit="USD", inputs=()):
        fact = Fact(id=f"F{len(facts) + 1}", metric=metric, label=metric, value=value, unit=unit,
                    period=period, end=date(int(period[-4:]), 12, 31), inputs=list(inputs))
        facts.append(fact)
        return fact.id

    series = {"revenue": (100e9, 110e9, 120e9, 130e9, 150e9),
              "total_assets": (200e9,) * 5,
              "inventory": (0.30e9, 0.33e9, 0.36e9, 0.40e9, 0.60e9),
              "capex": (5e9, 6e9, 9e9, 10e9, 20e9),
              "operating_margin": (4.0, 4.0, 4.0, 4.0, 4.0)}
    for metric, values in series.items():
        unit = "percent" if metric == "operating_margin" else "USD"
        ids = [add(metric, y, v, unit) for y, v in zip(YEARS, values, strict=True)]
        if metric in ("inventory", "capex"):
            for n in range(1, 5):
                add(f"{metric}_growth", YEARS[n], (values[n] / values[n - 1] - 1) * 100,
                    "percent", (ids[n], ids[n - 1]))
    add("gross_margin_change", "FY2026", -0.5, "points")
    add("current_ratio", "FY2026", 2.0, "ratio")
    return Financials(company=COMPANY, facts=facts, annual_periods=list(YEARS))


FIN = build()
PACK = EvidencePack(company=COMPANY, facts=FIN.facts, passages=[],
                    scales=measure_all(FIN.facts, FIN))


def ref(metric, period="FY2026"):
    return FIN.get(metric, period).id


def ruling(title, *metrics):
    claim = Claim(title=title, statement="s", evidence_ids=[ref(m) for m in metrics],
                  topic="growth")
    checked = CheckedClaim(claim=claim, text="The figures rose.", implication="It matters.")
    return checked, finalise(Assessment(
        statement_check="The figures match.", statement_label="supported",
        implication_check="A fair reading.", implication_verdict="follows",
        materiality="high"), checked, PACK)


def test_a_dramatic_percentage_on_a_tiny_amount_is_small():
    scale = measure(FIN.get("inventory_growth", "FY2026"), FIN)
    assert scale.level == "low" and scale.share == pytest.approx(0.1)
    assert "above its range for the 3 years before" in scale.history


def test_a_large_change_is_high():
    assert measure(FIN.get("capex_growth", "FY2026"), FIN).level == "high"


def test_a_small_margin_move_is_large_for_a_thin_margin_company():
    scale = measure(FIN.get("gross_margin_change", "FY2026"), FIN)
    assert scale.share == pytest.approx(12.5) and scale.base == "operating income"


def test_too_little_history_says_nothing_about_unusual():
    assert measure(FIN.get("capex_growth", "FY2025"), FIN).history == ""


def test_ratios_without_a_size_are_not_measured():
    assert measure(FIN.get("current_ratio", "FY2026"), FIN) is None


def test_code_overrules_the_referees_importance_and_shows_why():
    _, result = ruling("Inventory surges", "inventory_growth", "inventory")
    assert result.materiality == "low"
    assert result.scale == [
        "Change in inventory: 0.1% of total assets; above its range for the 3 years before "
        "(+9.1 to +11.1%)."]


def test_a_small_claim_cannot_borrow_weight_from_a_figure_beside_it():
    _, result = ruling("Inventory surges", "inventory_growth", "revenue")
    assert result.materiality == "low"


def test_the_referee_keeps_its_opinion_when_nothing_can_be_measured():
    _, result = ruling("Liquidity is healthy", "current_ratio")
    assert result.materiality == "high" and result.scale == []


def test_the_referee_is_shown_the_size():
    checked, _ = ruling("Inventory surges", "inventory_growth")
    assert "SIZE (calculated by code" in claim_brief(checked, PACK)


def test_the_most_recent_figure_is_used_for_each_measure():
    refs = [ref("capex", "FY2022"), ref("capex")]
    sizes = claim_scales("Capex", refs, PACK.facts, PACK.scales)
    assert sizes[0].share == pytest.approx(13.33, abs=0.01)
