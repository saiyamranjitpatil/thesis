from datetime import date

from thesis.data.filings import chunk, extract_passages, find_section, to_lines
from thesis.evidence.pack import select_passages
from thesis.models import Passage, Source

SOURCE = Source(accession="a", form="10-K", filed=date(2026, 1, 1), url="https://x")
PROSE = "We design chips and software for customers around the world. " * 8

HTML = f"""<html><body>
<div style="display:none">hidden text</div>
<p>Item 1. Business</p><p>4</p><p>Item 1A. Risk Factors</p><p>12</p>
<h2>Item 1. Business</h2><p>{PROSE}</p><p>{PROSE}</p>
<table><tr><td>Revenue 2026</td><td>1,234,567</td><td>2,345,678</td><td>3,456,789</td></tr></table>
<h2>Item 1A. Risk Factors</h2><p>Demand may fall. {PROSE}</p><p>{PROSE}</p>
<h2>Item 1B. Unresolved Staff Comments</h2><p>None.</p>
</body></html>"""


def test_table_of_contents_is_skipped_and_tables_removed():
    lines = to_lines(HTML)
    body = " ".join(find_section(lines, r"item\s*1\s*\.\s*business", r"item\s*1a\b"))
    assert "We design chips" in body
    assert "1,234,567" not in body and "hidden" not in body and "Demand may fall" not in body


def test_passages_keep_the_filing_wording():
    passages, problems = extract_passages(HTML, SOURCE, "10-K")
    assert {p.section for p in passages} == {"10-K · Business", "10-K · Risk factors"}
    assert any("Demand may fall." in p.text for p in passages)
    assert any("Management discussion" in p for p in problems)


def test_whole_document_fallback_is_flagged():
    passages, problems = extract_passages(f"<p>{PROSE}</p>", SOURCE, "10-K")
    assert passages and any("whole document" in p for p in problems)


def test_chunks_respect_size_and_drop_fragments():
    assert chunk(["short"]) == []
    assert all(len(c) < 1700 for c in chunk([PROSE] * 6))


def test_selection_stays_within_budget():
    passages = [Passage(text=f"{i} demand competition supply " + PROSE, section="10-K · Business",
                        source=SOURCE) for i in range(40)]
    chosen = select_passages(passages, budget=3000)
    assert 0 < sum(len(p.text) for p in chosen) <= 3000
