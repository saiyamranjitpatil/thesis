from datetime import date

from tests.factories import COMPANY
from thesis.agents.referee import Assessment, finalise
from thesis.evidence.pack import EvidencePack
from thesis.evidence.trends import stale_trends, trends_for
from thesis.evidence.verify import CheckedClaim
from thesis.models import Claim, Fact


def fact(ref, metric, value, unit, period, end):
    return Fact(id=ref, metric=metric, label=metric.replace("_", " "), value=value, unit=unit,
                period=period, end=end)


PACK = EvidencePack(company=COMPANY, passages=[], facts=[
    fact("F1", "operating_margin", 60.4, "percent", "FY2026", date(2026, 1, 31)),
    fact("F2", "operating_margin_change", -2.0, "points", "FY2026", date(2026, 1, 31)),
    fact("F3", "operating_margin_change", 3.7, "points", "Q3 FY2027", date(2026, 10, 25)),
    fact("F4", "revenue_growth", 65.5, "percent", "FY2026", date(2026, 1, 31)),
    fact("F5", "revenue_growth", 103.2, "percent", "Q3 FY2027", date(2026, 10, 25)),
])


def checked(text, implication, ids):
    claim = Claim(title="t", statement=text, implication=implication, evidence_ids=ids,
                  topic="profitability")
    return CheckedClaim(claim=claim, text=text, implication=implication)


STALE = checked("Operating margin decreased 2.0 points to 60.4% in FY2026.",
                "Margin compression could reduce profitability.", ["F1", "F2"])


def assessment(statement_check, implication_check):
    return Assessment(statement_check=statement_check, statement_label="supported",
                      implication_check=implication_check, implication_verdict="follows",
                      materiality="high")


def test_a_reversed_trend_caps_the_rating_and_says_why():
    ruling = finalise(assessment("The figures match the facts.", "A fair reading."), STALE, PACK)
    assert ruling.label == "partly_supported"
    assert "+3.7 points in Q3 FY2027, after -2.0 points" in ruling.notes[0]


def test_a_claim_that_cites_the_newer_figure_is_not_capped():
    claim = checked(STALE.text, STALE.implication, ["F1", "F2", "F3"])
    assert not stale_trends(claim, PACK)


def test_a_claim_that_only_reports_the_past_year_is_not_capped():
    claim = checked("Operating margin was 60.4% in FY2026, a change of -2.0 points.",
                    "Profit per sale was lower than the year before.", ["F1", "F2"])
    assert not stale_trends(claim, PACK)


def test_faster_growth_is_stated():
    assert "growing faster" in trends_for(["F4"], PACK)[0].describe()


def test_marking_down_by_repeating_the_claim_is_not_a_reason():
    parrot = assessment(STALE.text, STALE.implication).model_copy(
        update={"statement_label": "unsupported", "implication_verdict": "does_not_follow"})
    ruling = finalise(parrot, STALE, PACK)
    assert ruling.reason == ""
    assert sum("without giving a reason" in n for n in ruling.notes) == 2


def test_agreeing_by_restating_the_claim_is_kept():
    ruling = finalise(assessment(f"supported: {STALE.text}", "follows: A fair reading."),
                      STALE, PACK)
    assert ruling.reason == f"{STALE.text} A fair reading."


def test_a_bare_rating_word_is_not_an_explanation():
    ruling = finalise(assessment("supported", "follows"), STALE, PACK)
    assert ruling.reason == ""
    assert any("no explanation" in n for n in ruling.notes)


def test_a_correct_figure_is_kept_even_if_the_measure_is_not_named_again():
    ruling = finalise(assessment("It fell to 60.4% that year.", "A fair reading."), STALE, PACK)
    assert "60.4%" in ruling.reason


def test_a_sentence_with_a_wrong_figure_is_removed():
    ruling = finalise(
        assessment("Operating income a year earlier was $62.4B.", "The reading is fair."),
        STALE, PACK)
    assert ruling.reason == "The reading is fair."
    assert any("removed" in n for n in ruling.notes)


def test_code_states_the_pace_when_a_claim_says_growth_is_accelerating():
    claim = checked("Revenue grew 103.2% in Q3 FY2027.", "Growth is accelerating.", ["F5", "F4"])
    ruling = finalise(assessment("The figures match.", "Not shown to be accelerating."),
                      claim, PACK)
    assert ruling.label == "supported"
    assert "growing faster" in ruling.notes[-1]
