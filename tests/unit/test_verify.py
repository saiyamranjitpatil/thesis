from datetime import date

import pytest

from tests.factories import COMPANY
from thesis.evidence.pack import EvidencePack
from thesis.evidence.verify import (
    check_claim,
    drop_unbacked_sentences,
    newer_data,
    render_statement,
)
from thesis.models import Claim, Fact, Passage, Source

SOURCE = Source(accession="a", form="10-K", filed=date(2026, 1, 1), url="https://x")


def fact(ref, metric, value, unit="USD"):
    return Fact(id=ref, metric=metric, label=metric, value=value, unit=unit, period="FY2026",
                end=date(2026, 1, 25))


PACK = EvidencePack(
    company=COMPANY,
    facts=[fact("F1", "revenue", 215_938e6), fact("F2", "revenue_growth", 65.47, "percent"),
           fact("F3", "gross_margin_change", -3.9, "points"),
           fact("F4", "net_cash", 41_200e6)],
    passages=[Passage(id="P1", text="Three customers represented 23% of revenue. We expect "
                      "supply to remain tight.", section="10-K", source=SOURCE),
              Passage(id="P2", text="Outlook: revenue is expected to be $91.0 billion.",
                      section="Earnings release", kind="guidance", source=SOURCE)])


def claim(statement, ids=("F1",), quote="", title="T", implication=""):
    return Claim(title=title, statement=statement, evidence_ids=list(ids), topic="growth",
                 quote=quote, implication=implication)


def layers(c):
    return {i.layer for i in check_claim(c, PACK).issues if i.severity == "fail"}


def test_placeholders_become_exact_values_without_doubled_units():
    text, used, unknown = render_statement("Revenue was ${F1} billion, up {F2}%.", PACK)
    assert text == "Revenue was $215.94B, up 65.5%."
    assert used == ["F1", "F2"] and not unknown


@pytest.mark.parametrize("statement,ids", [
    ("Revenue was {F1} in FY2026.", ["F1"]),
    ("Revenue was $215.9 billion.", ["F1"]),
    ("Revenue grew 65% in FY2026.", ["F2"]),
    ("Three customers made up 23% of revenue.", ["P1"]),
])
def test_supported_figures_pass(statement, ids):
    assert not layers(claim(statement, ids))


@pytest.mark.parametrize("statement,ids,layer", [
    ("Revenue was $250 billion.", ["F1"], 2),
    ("Revenue grew 75%.", ["F2"], 2),
    ("Revenue was {F9}.", ["F1"], 1),
    ("Gross margin expanded {F3}.", ["F3"], 4),
    ("The debt-to-equity ratio was {F4}.", ["F4"], 2),
    ("Revenue was {F1} in FY2025.", ["F1"], 2),
    ("Revenue is expected to reach {F1}.", ["F1"], 4),
])
def test_bad_claims_are_rejected_at_the_right_layer(statement, ids, layer):
    assert layer in layers(claim(statement, ids))


def test_invented_and_misattributed_quotes_are_rejected():
    assert 3 in layers(claim("Supply is tight.", ["P1"], quote="revenue will triple"))
    assert not layers(claim("Supply is tight.", ["P1"], quote="supply to remain tight"))


def test_labels_are_assigned_by_code():
    kind = lambda c: check_claim(c, PACK).claim.kind  # noqa: E731
    assert kind(claim("Revenue was {F1}.")) == "historical_fact"
    assert kind(claim("Management expects $91.0 billion.", ["P2"])) == "management_guidance"
    assert kind(claim("Supply may remain tight.", ["P1"])) == "interpretation"


def test_braces_that_repeat_a_typed_figure_or_cite_a_passage_are_cleaned_up():
    text, used, unknown = render_statement(
        "Gross margin declined by 3.9 points {F3}, as noted {P1}.", PACK)
    assert text == "Gross margin declined by 3.9 points, as noted." and not unknown
    assert used == ["F3", "P1"]
    assert render_statement("Gross margin declined by {F3}.", PACK)[0].endswith("by 3.9 points.")


def test_invented_figure_in_a_title_or_implication_is_caught():
    assert 2 in layers(claim("Revenue was {F1}.", title="Revenue up 90%"))
    assert 2 in layers(claim("Revenue was {F1}.", implication="Sales could reach $400 billion."))


def test_unbacked_sentences_are_dropped_from_summaries():
    kept = drop_unbacked_sentences("Growth is strong. Revenue will hit $900 billion.", PACK)
    assert kept == "Growth is strong."


def test_a_genuine_quote_is_credited_to_its_real_passage():
    checked = check_claim(claim("Supply is tight.", ["P1"],
                                quote="expected to be $91.0 billion"), PACK)
    assert "P2" in checked.claim.evidence_ids and not checked.rejected


def test_a_correctly_typed_figure_is_credited_to_its_fact():
    checked = check_claim(claim("Revenue was $215.94B in FY2026.", ["P1"]), PACK)
    assert "F1" in checked.claim.evidence_ids and not checked.rejected


@pytest.mark.parametrize("statement", [
    "Revenue was $215.94B in FY2025.",   # wrong period
    "Debt was $215.94B in FY2026.",      # wrong measure
    "Revenue was $215.90B in FY2026.",   # not the displayed value
])
def test_attribution_is_strict(statement):
    assert 2 in layers(claim(statement, ["P1"]))


def test_short_and_long_unit_words_match_the_passage():
    assert not layers(claim("Management guides to $91.0B.", ["P2"]))


def test_newer_figures_are_found_for_measures_cited_by_year():
    later = fact("F9", "gross_margin_change", 1.4, "points").model_copy(
        update={"period": "Q3 FY2027"})
    pack = PACK.model_copy(update={"facts": [*PACK.facts, later]})
    assert [f.id for f in newer_data(["F3"], pack)] == ["F9"]
    assert newer_data(["F1"], pack) == []
