from datetime import date

import pytest

from tests.factories import COMPANY
from thesis.agents.referee import Assessment, finalise
from thesis.evidence.pack import EvidencePack
from thesis.evidence.verify import check_claim
from thesis.models import Claim, Fact, Passage, Source


def fact(ref, period, end, value=21.4e9):
    return Fact(id=ref, metric="inventory", label="Inventory", value=value, unit="USD",
                period=period, end=end)


def passage(ref, form, filed, text):
    return Passage(id=ref, text=text, section=form,
                   source=Source(accession=ref, form=form, filed=filed, url="https://x"))


PACK = EvidencePack(company=COMPANY, facts=[
    fact("F1", "FY2026", date(2026, 1, 25)),
    fact("F2", "Q3 FY2027", date(2026, 10, 25), 39.7e9),
], passages=[
    passage("P1", "8-K", date(2026, 11, 17),
            "Inventory was $39.7 billion, to support our Rubin product ramp."),
    passage("P2", "10-K", date(2026, 2, 25),
            "Inventory rose to support the Blackwell product ramp."),
    passage("P3", "10-Q", date(2026, 12, 9),
            "Compared with fiscal year 2026, inventory reflects the product ramp."),
    passage("P4", "8-K", date(2027, 5, 20), "Inventory rose to support a product ramp."),
])


def check(statement, *ids, quote=""):
    return check_claim(Claim(title="Inventory", statement=statement, evidence_ids=list(ids),
                             topic="supply", quote=quote), PACK)


def severities(checked):
    return [i.severity for i in checked.issues]


LAST_YEAR = "Inventory was $21.40B in FY2026. This is attributed to a product ramp."


@pytest.mark.parametrize("ref,period", [("P1", "Q3 FY2027"), ("P2", "FY2026"), ("P4", "")])
def test_the_period_a_passage_covers(ref, period):
    assert PACK.covers(PACK.passage(ref)) == period


def test_a_later_quarters_reason_cannot_explain_last_year():
    checked = check(LAST_YEAR, "F1", "P1")
    assert severities(checked) == ["cap"]
    assert "FY2026" in checked.issues[0].message and "Q3 FY2027" in checked.issues[0].message
    assert checked.needs_repair and not checked.rejected


@pytest.mark.parametrize("statement,ids", [
    (LAST_YEAR, ("F1", "P2")),                       # the right year's filing
    (LAST_YEAR, ("F1", "P1", "P2")),                 # at least one passage fits
    (LAST_YEAR, ("F1", "P3")),                       # a later filing that discusses that year
    (LAST_YEAR, ("F1", "P4")),                       # period unknown: do not guess
    ("Inventory was $39.70B in Q3 FY2027, driven by a product ramp.", ("F2", "P1")),
    ("Inventory was $21.40B in FY2026.", ("F1", "P1")),  # gives no reason
])
def test_sound_explanations_are_left_alone(statement, ids):
    assert severities(check(statement, *ids)) == []


def test_a_quote_about_another_period_is_noted_but_does_not_limit_the_rating():
    checked = check("Inventory was $21.40B in FY2026.", "F1", "P1",
                    quote="Inventory was $39.7 billion")
    assert severities(checked) == ["warn"]


def test_the_rating_is_limited_whatever_the_referee_says():
    ruling = finalise(Assessment(
        statement_check="The figures match.", statement_label="supported",
        implication_check="A fair reading.", implication_verdict="follows",
        materiality="high"), check(LAST_YEAR, "F1", "P1"), PACK)
    assert ruling.label == "partly_supported"
    assert "passage about Q3 FY2027" in ruling.notes[0]
