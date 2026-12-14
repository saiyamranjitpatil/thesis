from thesis.evidence.score import Audited, score
from thesis.models import Ruling


def claims(side, labels, rejected=0):
    out = [Audited(side=side, rejected=False, has_figure=True,
                   ruling=Ruling(reason="r", label=label, materiality="high"))
           for label in labels]
    return out + [Audited(side=side, rejected=True, has_figure=True)] * rejected


def test_better_evidenced_case_tips_the_balance():
    verdict = score(claims("bull", ["supported"] * 4)
                    + claims("bear", ["supported", "unsupported", "unsupported", "contradicted"]))
    assert verdict.balance == "favours_bull"
    assert verdict.bull.strength == 1.0 and verdict.bear.strength == 0.25


def test_equally_evidenced_cases_are_mixed():
    both = ["supported", "supported", "partly_supported", "unsupported"]
    assert score(claims("bull", both) + claims("bear", both)).balance == "mixed"


def test_too_little_surviving_evidence_gives_no_balance():
    verdict = score(claims("bull", ["supported"], 3) + claims("bear", ["unsupported"] * 4))
    assert verdict.balance == "insufficient" and verdict.confidence == "low"


def test_many_rejections_lower_confidence_and_are_disclosed():
    verdict = score(claims("bull", ["supported"] * 4) + claims("bear", ["supported"] * 2, 2))
    assert verdict.confidence == "low"
    assert any("drafting errors" in note for note in verdict.notes)


def test_a_claim_without_figures_counts_for_less():
    words = [Audited(side="bull", rejected=False, has_figure=False,
                     ruling=Ruling(reason="r", label="supported", materiality="high"))] * 4
    assert score(words).bull.strength == 0.75


def test_a_verdict_resting_on_one_ruling_is_low_confidence():
    verdict = score(claims("bull", ["supported"] * 3 + ["unsupported"])
                    + claims("bear", ["supported"] * 2 + ["unsupported"] * 2))
    assert verdict.balance == "favours_bull" and verdict.confidence == "low"
    assert any("one Referee ruling" in note for note in verdict.notes)
