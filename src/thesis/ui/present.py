"""Turns a saved report into plain data for the screens. No Streamlit and no layout here."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from thesis.evidence.pack import EvidencePack
from thesis.evidence.score import LABEL_WEIGHT, MIXED_BAND, Verdict
from thesis.models import Claim, Fact, Financials, Passage, Ruling, Thesis
from thesis.pipeline import Report, ReportClaim
from thesis.runner import Progress

HEADLINES = {
    "favours_bull": "The evidence leans towards the Bull",
    "favours_bear": "The evidence leans towards the Bear",
    "mixed": "The evidence is mixed",
    "insufficient": "There is not enough evidence to compare",
}
# status key -> (word shown, what it means)
STATUS = {
    "supported": ("Supported", "The evidence backs the claim and its conclusion."),
    "partly_supported": ("Partly", "The core holds, but the claim stretches or omits something."),
    "unsupported": ("Not supported", "The evidence does not establish the conclusion."),
    "contradicted": ("Contradicted", "The evidence shows the opposite."),
    "failed_checks": ("Failed checks", "Removed by code before the Referee saw it."),
    "not_audited": ("Not audited", "The Referee could not rule on this claim."),
}
KINDS = {"historical_fact": "Reported history", "management_guidance": "Management guidance",
         "interpretation": "AI interpretation"}
HEADLINE_METRICS = (("revenue", "Revenue", "revenue_growth"),
                    ("operating_margin", "Operating margin", "operating_margin_change"),
                    ("net_income", "Net income", "net_income_growth"),
                    ("free_cash_flow", "Free cash flow", "free_cash_flow_growth"))
QUOTE_MARKS = {"'": "['’‘]", '"': '["“”]', "-": "[-–—]"}


def status_of(claim: ReportClaim) -> str:
    if claim.checked.rejected:
        return "failed_checks"
    return claim.ruling.label if claim.ruling else "not_audited"


def split_quote(text: str, quote: str) -> tuple[str, str, str]:
    """The passage as (before, quote, after); quote is empty if it is not found."""
    words = quote.translate(str.maketrans("’‘“”–—", "''\"\"--")).strip(" .,;:\"'").split()
    if not words:
        return text, "", ""
    pattern = r"\s+".join("".join(QUOTE_MARKS.get(c, re.escape(c)) for c in w) for w in words)
    match = re.search(pattern, text, re.I)
    if not match:
        return text, "", ""
    return text[:match.start()], match.group(0), text[match.end():]


def signed(fact: Fact) -> str:
    text = fact.display.replace(" points", " pts")
    return f"+{text}" if fact.value > 0 else text


def _link(url: str) -> str:
    return url if url.startswith("https://www.sec.gov/") else ""


def _fact(fact: Fact) -> dict[str, Any]:
    source = fact.sources[0] if fact.sources else None
    return {"id": fact.id, "label": fact.label, "period": fact.period, "value": fact.display,
            "calculated": bool(fact.formula), "note": fact.note,
            "form": source.form if source else "", "url": _link(source.url) if source else ""}


def _passage(passage: Passage, quote: str, pack: EvidencePack) -> dict[str, Any]:
    before, found, after = split_quote(passage.text, quote)
    return {"id": passage.id, "section": passage.section,
            "covers": pack.covers(passage), "filed": str(passage.source.filed),
            "form": passage.source.form, "url": _link(passage.source.url),
            "guidance": passage.kind == "guidance", "before": before, "quote": found,
            "after": after}


def _claim(item: ReportClaim, pack: EvidencePack) -> dict[str, Any]:
    claim, status = item.checked.claim, status_of(item)
    facts = [f for ref in claim.evidence_ids if (f := pack.fact(ref))]
    passages = [_passage(p, claim.quote, pack) for ref in claim.evidence_ids
                if (p := pack.passage(ref))]
    word, meaning = STATUS[status]
    return {
        "ref": item.ref, "side": item.side, "status": status, "word": word, "meaning": meaning,
        "title": claim.title, "statement": item.checked.text,
        "implication": item.checked.implication, "kind": KINDS[claim.kind],
        "counterpoint": claim.counterpoint, "disproof": claim.disproof,
        "repaired": item.repaired,
        "reason": item.ruling.reason.replace("does_not_follow", "does not follow")
        if item.ruling else "",
        "materiality": item.ruling.materiality if item.ruling else "",
        "notes": item.ruling.notes if item.ruling else [],
        "scale": item.ruling.scale if item.ruling else [],
        "failures": [i.message for i in item.checked.issues if i.severity == "fail"],
        # the first figure an agent cites is the one its claim rests on
        "key": {"label": facts[0].label, "value": facts[0].display} if facts else None,
        "facts": [_fact(f) for f in facts],
        "passages": sorted(passages, key=lambda p: not p["quote"]),
    }


def _rank(item: ReportClaim) -> tuple:
    """Best supported first, then most material. Claims that failed go last."""
    if item.checked.rejected:
        return (3, 0)
    if item.ruling is None:
        return (2, 0)
    order = {"high": 0, "medium": 1, "low": 2}
    return (1 - LABEL_WEIGHT[item.ruling.label], order[item.ruling.materiality])


def _latest(financials: Financials, metric: str, movement: str) -> tuple[Fact | None, Fact | None]:
    """The latest quarter, or the year to date for measures only reported that way."""
    quarter = financials.interim_period  # "Q3 FY2027"
    if not quarter:
        return None, None
    to_date = {"Q2": "6M", "Q3": "9M"}.get(quarter[:2], quarter[:2]) + quarter[2:]
    for period in (quarter, to_date):
        if fact := financials.get(metric, period):
            return fact, financials.get(movement, period)
    return None, None


def _figures(financials: Financials) -> list[dict[str, str]]:
    out = []
    year = financials.annual_periods[-1] if financials.annual_periods else ""
    for metric, label, movement in HEADLINE_METRICS:
        fact = financials.get(metric, year)
        if fact is None:
            continue
        latest, latest_change = _latest(financials, metric, movement)
        recent = latest_change or latest
        out.append({
            "label": label, "value": fact.display, "period": year,
            "recent": (signed(recent) if latest_change else recent.display) if recent else "",
            "recent_label": ("Latest quarter" if recent.period.startswith("Q") else "Year to date")
            if recent else ""})
    return out


def _verdict(verdict: Verdict) -> dict[str, Any]:
    comparable = verdict.balance != "insufficient"
    return {
        "headline": HEADLINES[verdict.balance], "balance": verdict.balance,
        "bull": verdict.bull.strength, "bear": verdict.bear.strength,
        # -1 is all Bear, +1 is all Bull
        "gap": round(verdict.bull.strength - verdict.bear.strength, 3) if comparable else None,
        "band": MIXED_BAND, "notes": verdict.notes}


def debate_view(report: Report, created: str = "", older_referee: bool = False) -> dict[str, Any]:
    """Everything the Debate screen shows."""
    claims = {side: [_claim(c, report.pack) for c in sorted(report.claims, key=_rank)
                     if c.side == side] for side in ("bear", "bull")}
    company, synthesis = report.financials.company, report.synthesis
    everything = report.claims
    return {
        "mode": "report",
        "company": {"name": company.name, "ticker": company.ticker,
                    "exchange": company.exchange, "industry": company.industry},
        "run": {"id": report.run_id, "model": report.model, "created": created,
                "older_referee": older_referee},
        "figures": _figures(report.financials),
        "trace": {
            "facts": len(report.pack.facts), "passages": len(report.pack.passages),
            "filings": len(report.pack.documents),
            "bear": len(claims["bear"]), "bull": len(claims["bull"]),
            "passed": sum(not c.checked.rejected for c in everything),
            "fixed": sum(c.repaired for c in everything),
            "audited": sum(c.ruling is not None for c in everything),
            "total": len(everything)},
        "verdict": _verdict(report.verdict),
        "summaries": report.summaries,
        "claims": claims,
        "synthesis": synthesis.model_dump() if synthesis else None,
        "problems": report.problems,
    }


def judged_by_older_referee(raw_report: dict) -> bool:
    """True for runs saved before the Referee's explanations were checked by code."""
    rulings = [c["ruling"] for c in raw_report.get("claims", []) if c.get("ruling")]
    return any("notes" not in r for r in rulings)


# phase -> headline, in the order the pipeline works
PHASES = {
    "evidence": "Reading the filings",
    "bull": "The Bull is building its case",
    "bear": "The Bear is building its case",
    "checks": "Checking every figure and quote",
    "referee": "The Referee is judging each claim",
    "verdict": "Weighing the evidence",
}
TRACE_ORDER = list(PHASES)
CASE_TOKENS = 1100  # a typical Bull or Bear reply, used only to move the progress ruler
CASE_SPAN = {"bull": 0.18, "bear": 0.14}


def _phase(stages: set[str], claims: list[ReportClaim]) -> str:
    for stage, phase in (("evidence", "evidence"), ("bull", "bull"), ("bear", "bear"),
                         ("claims", "checks")):
        if stage not in stages:
            return phase
    return "referee" if any(status_of(c) == "not_audited" for c in claims) else "verdict"


def _draft_claim(claim: Claim, side: str, number: int) -> dict[str, Any]:
    return {"ref": f"{side}{number}", "side": side, "status": "waiting", "word": "",
            "title": claim.title, "key": None}


def live_view(run: dict, stages: dict[str, Any], progress: Progress | None) -> dict[str, Any]:
    """The Debate screen while it fills in, or after a run stopped early.

    `stages` holds whatever the pipeline has saved so far.
    """
    saved = stages.get("evidence")
    financials = Financials.model_validate(saved["financials"]) if saved else None
    pack = EvidencePack.model_validate(saved["pack"]) if saved else None
    checked = [ReportClaim.model_validate(c) for c in stages.get("claims", {}).get("claims", [])]
    for item in checked:
        if ruling := stages.get(f"ruling {item.ref}"):
            item.ruling = Ruling.model_validate(ruling)
    phase = _phase(set(stages), checked)
    judging = ""
    if progress and phase == "referee":
        if match := re.search(r"auditing claim (\d+)", progress.message):
            pending = [c.ref for c in checked if not c.checked.rejected]
            judging = pending[int(match.group(1)) - 1]
        elif progress.message.startswith("Referee is writing"):
            phase = "verdict"  # some claims could not be judged, and the run moved on

    claims: dict[str, list] = {"bear": [], "bull": []}
    for side, column in claims.items():
        if checked:
            column += [_live_claim(c, pack, c.ref == judging) for c in checked if c.side == side]
        elif side in stages:
            thesis = Thesis.model_validate(stages[side])
            column += [_draft_claim(c, side, n) for n, c in enumerate(thesis.claims)]

    fraction = progress.fraction if progress else 0.0
    if progress and phase in CASE_SPAN:
        fraction += CASE_SPAN[phase] * min(progress.tokens / CASE_TOKENS, 0.95)
    company = financials.company if financials else None
    return {
        "mode": "live" if progress else "stopped",
        "run": {"id": run["id"], "created": run["created"]},
        "company": {"name": company.name if company else run["ticker"], "ticker": run["ticker"],
                    "exchange": company.exchange if company else "",
                    "industry": company.industry if company else ""},
        "figures": _figures(financials) if financials else [],
        "headline": PHASES[phase] if progress else "This run stopped early",
        "detail": _activity(progress) if progress else (
            run["error"] or "The app closed before it finished.") + " Finished steps are kept.",
        "started": progress.started if progress else None,
        "stopping": bool(progress and progress.stopping),
        "fraction": round(fraction, 3),
        "trace": {
            "facts": len(pack.facts) if pack else 0, "passages": len(pack.passages) if pack else 0,
            "bear": len(claims["bear"]), "bull": len(claims["bull"]),
            "passed": sum(not c.checked.rejected for c in checked), "total": len(checked),
            "audited": sum(c.ruling is not None for c in checked),
            "step": TRACE_ORDER.index(phase), "running": progress is not None},
        "claims": claims,
    }


def _activity(progress: Progress) -> str:
    if progress.stopping:
        return "Stopping after the current step"
    if progress.message.startswith(("Asking", "Reading")):
        return progress.message
    # nothing is written while the model is still taking in the evidence
    return f"Writing, about {progress.tokens * 6 // 10} words" if progress.tokens \
        else "Reading the evidence"


def _live_claim(item: ReportClaim, pack: EvidencePack, judging: bool) -> dict[str, Any]:
    view = _claim(item, pack)
    if view["status"] == "not_audited":
        view.update(status="judging" if judging else "waiting", word="Judging" if judging else "")
    return view


def recent_runs(runs: list[dict], load: Callable[[str, str], Any], limit: int = 6) -> list[dict]:
    """Saved runs for the start screen. Runs that never got any evidence are left out."""
    out = []
    for run in runs:
        evidence = load(run["id"], "evidence")
        if evidence is None:
            continue
        report = load(run["id"], "report") if run["status"] == "complete" else None
        verdict = _verdict(Verdict.model_validate(report["verdict"])) if report else None
        out.append({"id": run["id"], "ticker": run["ticker"], "created": run["created"],
                    "name": evidence["financials"]["company"]["name"],
                    "headline": verdict["headline"] if verdict else "Unfinished",
                    "gap": verdict["gap"] if verdict else None,
                    "older": bool(report) and judged_by_older_referee(report)})
        if len(out) == limit:
            break
    return out
