import pytest

from thesis.ui.present import judged_by_older_referee, split_quote


def test_a_quote_is_found_despite_curly_marks_and_spacing():
    text = "Before. The company’s  gross margin\nfell. After."
    before, quote, after = split_quote(text, "the company's gross margin fell")
    assert quote == "The company’s  gross margin\nfell"
    assert before + quote + after == text


@pytest.mark.parametrize("quote", ["", "words that are not there"])
def test_a_missing_quote_leaves_the_passage_whole(quote):
    assert split_quote("Some passage.", quote) == ("Some passage.", "", "")


def test_runs_saved_before_code_notes_are_recognised():
    assert judged_by_older_referee({"claims": [{"ruling": {"reason": "x"}}]})
    assert not judged_by_older_referee({"claims": [{"ruling": {"notes": []}}, {"ruling": None}]})
