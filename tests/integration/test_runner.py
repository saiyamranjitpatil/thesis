"""Background runs: start, refuse, stop, continue. No network and no Ollama."""

import threading

import pytest

from tests.integration.test_pipeline import FINANCIALS, PACK, Scripted
from thesis.agents.llm import LLMError
from thesis.config import Settings
from thesis.data.metrics import UnsupportedCompany
from thesis.runner import Busy, Progress, Runner
from thesis.store import Store
from thesis.ui.present import live_view, recent_runs


class Paused(Scripted):
    """Waits inside the Bear's reply until released, as a slow model would."""

    def __init__(self):
        super().__init__()
        self.reached, self.release = threading.Event(), threading.Event()

    def structured(self, label, *args, **kwargs):
        self.on_token(label, 5)
        if label == "bear":
            self.reached.set()
            self.release.wait(5)
            self.on_token(label, 6)
        return super().structured(label, *args, **kwargs)


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setattr("thesis.runner._keep_awake", lambda: None)
    monkeypatch.setattr("thesis.runner.load_financials", lambda sec, ticker: FINANCIALS)
    monkeypatch.setattr("thesis.pipeline.load_financials", lambda sec, ticker: FINANCIALS)
    monkeypatch.setattr("thesis.pipeline.load_filing_text", lambda sec, cik: None)
    monkeypatch.setattr("thesis.pipeline.build_pack", lambda financials, text: PACK)
    store = Store(tmp_path / "db.sqlite3")
    settings = Settings("t@example.com", "", "m", "d", 8192, tmp_path)
    return lambda llm: Runner(settings, store, lambda: llm, sec=object())


def test_a_run_finishes_in_the_background_and_records_its_timing(make):
    runner = make(Scripted())
    run_id = runner.start("TEST")
    runner.wait(10)
    assert runner.current is None
    assert runner.store.run(run_id)["status"] == "complete"
    assert runner.store.load(run_id, "timing")[0]["events"][0]["message"].startswith("Reading")


def test_only_one_run_at_a_time_and_stopping_keeps_finished_stages(make):
    llm = Paused()
    runner = make(llm)
    run_id = runner.start("TEST")
    assert llm.reached.wait(5)
    with pytest.raises(Busy):
        runner.start("OTHER")
    runner.stop()
    llm.release.set()
    runner.wait(10)
    run = runner.store.run(run_id)
    assert (run["status"], run["error"]) == ("failed", "You stopped this run.")
    assert runner.store.load(run_id, "bull") and not runner.store.load(run_id, "bear")

    runner.resume(run_id)
    runner.wait(10)
    assert runner.store.run(run_id)["status"] == "complete"
    assert llm.calls.count("bull") == 1
    assert len(runner.store.load(run_id, "timing")) == 2


def test_an_unusable_company_or_model_never_creates_a_run(make, monkeypatch):
    class Missing(Scripted):
        def check(self):
            raise LLMError("Ollama is not reachable.")

    runner = make(Missing())
    with pytest.raises(LLMError):
        runner.start("TEST")

    def refuse(sec, ticker):
        raise UnsupportedCompany("A bank.")

    monkeypatch.setattr("thesis.runner.load_financials", refuse)
    with pytest.raises(UnsupportedCompany):
        make(Scripted()).start("BANK")
    assert runner.store.runs() == []


def test_the_live_view_fills_in_as_stages_are_saved(make):
    runner = make(Scripted())
    run_id = runner.start("TEST")
    runner.wait(10)
    run, stages = runner.store.run(run_id), runner.store.stages(run_id)
    order = ["evidence", "bull", "bear", "claims", "ruling A1"]
    headlines = []
    for n in range(len(order) + 1):
        message = "Referee is auditing claim 2 of 8" if n == len(order) else "Working"
        view = live_view(run, {k: stages[k] for k in order[:n]},
                         Progress(run_id, "TEST", 0.0, message))
        headlines.append(view["headline"])
    assert headlines == [
        "Reading the filings", "The Bull is building its case", "The Bear is building its case",
        "Checking every figure and quote", "The Referee is judging each claim",
        "The Referee is judging each claim"]
    by_ref = {c["ref"]: c["status"] for side in view["claims"].values() for c in side}
    assert by_ref["A1"] == "supported" and by_ref["A2"] == "judging" and by_ref["A3"] == "waiting"


def test_the_start_screen_lists_finished_and_unfinished_runs(make):
    runner = make(Scripted())
    done = runner.start("TEST")
    runner.wait(10)
    runner.store.create("NEVER", "m")  # failed before any evidence
    stuck = runner.store.create("TEST", "m")
    runner.store.save(stuck, "evidence", runner.store.load(done, "evidence"))
    rows = {r["id"]: r for r in recent_runs(runner.store.runs(), runner.store.load)}
    assert set(rows) == {done, stuck}
    assert rows[stuck]["headline"] == "Unfinished" and rows[done]["gap"] is not None
