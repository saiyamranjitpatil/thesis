import pytest

from thesis.agents.referee import Assessment


@pytest.mark.parametrize("statement,implication,expected", [
    ("supported", "follows", "supported"),
    ("supported", "overstated", "partly_supported"),
    ("supported", "does_not_follow", "unsupported"),
    ("contradicted", "follows", "contradicted"),
    ("unsupported", "overstated", "unsupported"),
])
def test_the_weaker_of_statement_and_conclusion_decides(statement, implication, expected):
    assessment = Assessment(statement_check="a", statement_label=statement,
                            implication_check="b", implication_verdict=implication,
                            materiality="low")
    assert assessment.ruling().label == expected
