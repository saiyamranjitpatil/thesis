"""The research run: a plain sequence of saved stages, one model call at a time."""

from __future__ import annotations

import random
from collections.abc import Callable

from pydantic import BaseModel, Field

from thesis.agents.analysts import run_analyst
from thesis.agents.llm import LLMError, OllamaClient
from thesis.agents.referee import rule, synthesise
from thesis.agents.repair import repair_claim
from thesis.config import Settings
from thesis.data.filings import load_filing_text
from thesis.data.metrics import load_financials
from thesis.data.sec import SecClient
from thesis.evidence.pack import EvidencePack, build_pack
from thesis.evidence.scale import measure_all
from thesis.evidence.score import Audited, Verdict, score
from thesis.evidence.verify import CheckedClaim, check_claim, drop_unbacked_sentences
from thesis.models import Financials, Ruling, Side, Synthesis, Thesis
from thesis.store import Store

Progress = Callable[[str, float], None]


class ReportClaim(BaseModel):
    ref: str  # "A1"... in the order the Referee saw them
    side: Side
    checked: CheckedClaim
    ruling: Ruling | None = None
    repaired: bool = False


class Report(BaseModel):
    run_id: str
    model: str
    financials: Financials
    pack: EvidencePack
    summaries: dict[str, str]
    claims: list[ReportClaim]
    synthesis: Synthesis | None
    verdict: Verdict
    problems: list[str] = Field(default_factory=list)


class Pipeline:
    def __init__(self, settings: Settings, store: Store, llm: OllamaClient,
                 sec: SecClient | None = None):
        self.settings, self.store, self.llm = settings, store, llm
        self._sec = sec

    @property
    def sec(self) -> SecClient:
        if self._sec is None:
            self._sec = SecClient(self.settings)
        return self._sec

    def _stage(self, run_id: str, name: str, make: Callable[[], dict]) -> dict:
        saved = self.store.load(run_id, name)
        if saved is None:
            saved = make()
            self.store.save(run_id, name, saved)
        return saved

    def run(self, ticker: str, run_id: str | None = None,
            progress: Progress = lambda message, fraction: None) -> Report:
        """Run, or resume `run_id`. On failure the run is marked and the error re-raised."""
        run_id = run_id or self.store.create(ticker, self.llm.model)
        self.store.set_status(run_id, "running")
        try:
            report = self._run(ticker, run_id, progress)
        except BaseException as exc:
            self.store.set_status(run_id, "failed", str(exc) or type(exc).__name__)
            raise
        self.store.save(run_id, "report", report.model_dump(mode="json"))
        self.store.set_status(run_id, "complete")
        progress("Report ready", 1.0)
        return report

    def evidence(self, ticker: str, run_id: str,
                 progress: Progress) -> tuple[Financials, EvidencePack]:
        def make() -> dict:
            progress("Reading SEC financial data", 0.02)
            financials = load_financials(self.sec, ticker)
            progress("Reading the 10-K, 10-Q and earnings release", 0.06)
            text = load_filing_text(self.sec, financials.company.cik)
            pack = build_pack(financials, text)
            return {"financials": financials.model_dump(mode="json"),
                    "pack": pack.model_dump(mode="json")}

        saved = self._stage(run_id, "evidence", make)
        financials = Financials.model_validate(saved["financials"])
        pack = EvidencePack.model_validate(saved["pack"])
        pack.scales = measure_all(pack.facts, financials)
        return financials, pack

    def _run(self, ticker: str, run_id: str, progress: Progress) -> Report:
        financials, pack = self.evidence(ticker, run_id, progress)
        self.llm.check()
        problems: list[str] = []

        theses: dict[Side, Thesis] = {}
        for side, at in (("bull", 0.10), ("bear", 0.28)):
            progress(f"{side.title()} is building its case", at)
            theses[side] = Thesis.model_validate(self._stage(
                run_id, side,
                lambda side=side: run_analyst(side, pack, self.llm).model_dump(mode="json")))

        claims = self._checked_claims(run_id, theses, pack, progress, problems)
        self._audit(run_id, claims, pack, progress, problems)
        synthesis = self._synthesise(run_id, claims, pack, progress, problems)

        audited = [Audited(side=c.side, rejected=c.checked.rejected, ruling=c.ruling,
                           has_figure=any(r.startswith("F")
                                          for r in c.checked.claim.evidence_ids))
                   for c in claims]
        summaries = {side: drop_unbacked_sentences(t.summary, pack) for side, t in theses.items()}
        return Report(
            run_id=run_id, model=self.llm.model, financials=financials, pack=pack,
            summaries=summaries, claims=claims, synthesis=synthesis,
            verdict=score(audited, len(pack.missing)), problems=problems)

    def _checked_claims(self, run_id: str, theses: dict[Side, Thesis], pack: EvidencePack,
                        progress: Progress, problems: list[str]) -> list[ReportClaim]:
        def make() -> dict:
            out = []
            for side, thesis in theses.items():
                for number, claim in enumerate(thesis.claims, start=1):
                    checked, repaired = check_claim(claim, pack), False
                    if checked.needs_repair:
                        progress(f"Asking {side.title()} to fix claim {number}", 0.42)
                        try:
                            retry = check_claim(repair_claim(
                                checked, pack, self.llm, f"repair {side} {number}"), pack)
                        except LLMError as exc:
                            problems.append(str(exc))
                        else:
                            # never trade a usable claim for one that still has problems
                            if not retry.needs_repair or (
                                    checked.rejected and not retry.rejected):
                                checked, repaired = retry, True
                    out.append({"side": side, "repaired": repaired,
                                "checked": checked.model_dump(mode="json")})
            # Shuffle so the Referee cannot tell authorship from position.
            random.Random(run_id).shuffle(out)
            for number, item in enumerate(out, start=1):
                item["ref"] = f"A{number}"
            return {"claims": out}

        return [ReportClaim.model_validate(c)
                for c in self._stage(run_id, "claims", make)["claims"]]

    def _audit(self, run_id: str, claims: list[ReportClaim], pack: EvidencePack,
               progress: Progress, problems: list[str]) -> None:
        pending = [c for c in claims if not c.checked.rejected]
        for number, item in enumerate(pending, start=1):
            progress(f"Referee is auditing claim {number} of {len(pending)}",
                     0.45 + 0.4 * (number - 1) / len(pending))
            try:
                item.ruling = Ruling.model_validate(self._stage(
                    run_id, f"ruling {item.ref}",
                    lambda item=item: rule(item.checked, pack, self.llm,
                                           f"ruling {item.ref}").model_dump(mode="json")))
            except LLMError as exc:
                problems.append(f"Claim {item.ref} was not audited: {exc}")
        if pending and not any(c.ruling for c in pending):
            raise LLMError("The Referee could not audit any claim.")

    def _synthesise(self, run_id: str, claims: list[ReportClaim], pack: EvidencePack,
                    progress: Progress, problems: list[str]) -> Synthesis | None:
        audited = [(c.ref, c.checked, c.ruling.label, " ".join([c.ruling.reason, *c.ruling.notes]))
                   for c in claims if c.ruling]
        if not audited:
            problems.append("No claim passed the checks, so no written assessment was made.")
            return None
        progress("Referee is writing the assessment", 0.88)
        try:
            saved = self._stage(run_id, "synthesis",
                                lambda: synthesise(audited, pack, self.llm)
                                .model_dump(mode="json"))
        except LLMError as exc:
            problems.append(f"The written assessment is unavailable: {exc}")
            return None
        result = Synthesis.model_validate(saved)
        clean = lambda text: drop_unbacked_sentences(text, pack)  # noqa: E731
        return result.model_copy(update={
            "assessment": clean(result.assessment),
            "key_question": clean(result.key_question),
            "missing_information": [t for x in result.missing_information if (t := clean(x))],
            "watch_next": [t for x in result.watch_next if (t := clean(x))],
            "contradictions": [c.model_copy(update={"explanation": clean(c.explanation)})
                               for c in result.contradictions if c.claim_a != c.claim_b],
        })
