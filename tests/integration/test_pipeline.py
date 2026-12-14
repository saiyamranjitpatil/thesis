"""The whole workflow with a scripted model and pre-saved evidence: no network, no Ollama."""

import pytest

from tests.factories import COMPANY, payload, year
from thesis.agents.llm import LLMError
from thesis.agents.referee import Assessment
from thesis.config import Settings
from thesis.data.metrics import build_financials
from thesis.evidence.pack import build_pack
from thesis.models import Claim, FilingText, Passage, Source, Synthesis, Thesis
from thesis.pipeline import Pipeline
from thesis.store import Store

FINANCIALS = build_financials(COMPANY, payload(Revenues=[year(2024, 100e9), year(2025, 150e9)]))
SOURCE = Source(accession="a", form="10-K", filed="2026-01-01", url="https://x")
PACK = build_pack(FINANCIALS, FilingText(documents=[SOURCE], passages=[Passage(
    text="Demand for our platform remains strong and competition is intense. " * 5,
    section="10-K · Business", source=SOURCE)]))
REVENUE = next(f.id for f in PACK.facts if f.metric == "revenue" and f.period == "FY2025")


def claim(statement):
    return Claim(title="Revenue", statement=statement, evidence_ids=[REVENUE], topic="growth")


class Scripted:
    model = "scripted"

    def __init__(self, fail_on=None, repair_works=True):
        self.calls, self.fail_on, self.repair_works = [], fail_on, repair_works

    def check(self):
        pass

    def structured(self, label, *args, **kwargs):
        self.calls.append(label)
        if label == self.fail_on:
            raise LLMError("model crashed")
        good = claim(f"Revenue was {{{REVENUE}}} in FY2025.")
        bad = claim("Revenue was $999.00B in FY2025.")
        if label in ("bull", "bear"):
            return Thesis(summary="Solid. Sales may hit $7 trillion.",
                          claims=[good, good, good, bad if label == "bear" else good])
        if label.startswith("repair"):
            return good if self.repair_works else bad
        if label.startswith("ruling"):
            return Assessment(statement_check="Matches.", statement_label="supported",
                              implication_check="Reasonable.", implication_verdict="follows",
                              materiality="high")
        return Synthesis(key_question="Will it last?", assessment="Evidence is limited.")


def make(tmp_path, llm):
    settings = Settings("t@example.com", "", "m", "d", 8192, tmp_path)
    store = Store(tmp_path / "db.sqlite3")
    run_id = store.create("TEST", llm.model)
    store.save(run_id, "evidence", {"financials": FINANCIALS.model_dump(mode="json"),
                                    "pack": PACK.model_dump(mode="json")})
    return Pipeline(settings, store, llm), store, run_id


def test_complete_run_repairs_the_bad_claim_and_cleans_summaries(tmp_path):
    llm = Scripted()
    pipeline, store, run_id = make(tmp_path, llm)
    report = pipeline.run("TEST", run_id)
    assert store.run(run_id)["status"] == "complete"
    assert [c.ref for c in report.claims] == [f"A{n}" for n in range(1, 9)]
    assert sum(c.repaired for c in report.claims) == 1
    assert not any(c.checked.rejected for c in report.claims)
    assert report.summaries["bull"] == "Solid."
    assert report.verdict.balance == "mixed"


def test_an_unfixable_claim_stays_rejected_and_is_never_audited(tmp_path):
    llm = Scripted(repair_works=False)
    pipeline, _, run_id = make(tmp_path, llm)
    report = pipeline.run("TEST", run_id)
    rejected = [c for c in report.claims if c.checked.rejected]
    assert len(rejected) == 1 and rejected[0].ruling is None
    assert sum(c.startswith("ruling") for c in llm.calls) == 7


def test_a_failed_run_resumes_without_repeating_finished_stages(tmp_path):
    pipeline, store, run_id = make(tmp_path, Scripted(fail_on="bear"))
    with pytest.raises(LLMError):
        pipeline.run("TEST", run_id)
    assert store.run(run_id)["status"] == "failed"
    pipeline.llm = Scripted()
    pipeline.run("TEST", run_id)
    assert "bull" not in pipeline.llm.calls and "bear" in pipeline.llm.calls


def test_missing_assessment_still_gives_a_partial_report(tmp_path):
    pipeline, _, run_id = make(tmp_path, Scripted(fail_on="synthesis"))
    report = pipeline.run("TEST", run_id)
    assert report.synthesis is None and report.problems
