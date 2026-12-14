"""The Referee: audits claims one at a time, blind to their author, then sums up."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Literal, NamedTuple, get_args

from pydantic import BaseModel

from thesis.agents.analysts import prompt
from thesis.agents.llm import OllamaClient
from thesis.evidence.pack import EvidencePack
from thesis.evidence.scale import claim_scales
from thesis.evidence.trends import pace_checks, stale_trends, trends_for
from thesis.evidence.verify import SENTENCE, CheckedClaim, figure_problems, newer_data
from thesis.models import Label, Materiality, Ruling, Synthesis

ImplicationVerdict = Literal["follows", "overstated", "does_not_follow"]
SEVERITY: tuple[Label, ...] = ("supported", "partly_supported", "unsupported", "contradicted")
# The worst label a claim may keep, given how well its conclusion follows.
IMPLICATION_FLOOR: dict[ImplicationVerdict, Label] = {
    "follows": "supported", "overstated": "partly_supported", "does_not_follow": "unsupported"}


class Assessment(BaseModel):
    """The model's two-step judgement, before code combines it."""

    statement_check: str
    statement_label: Label
    implication_check: str
    implication_verdict: ImplicationVerdict
    materiality: Materiality

    def ruling(self) -> Ruling:
        floor = IMPLICATION_FLOOR[self.implication_verdict]
        label = max(self.statement_label, floor, key=SEVERITY.index)
        reason = f"{self.statement_check.strip()} {self.implication_check.strip()}".strip()
        return Ruling(reason=reason, label=label, materiality=self.materiality)


RULING_SCHEMA = {
    "type": "object",
    "properties": {
        "statement_check": {"type": "string"},
        "statement_label": {"type": "string", "enum": list(get_args(Label))},
        "implication_check": {"type": "string"},
        "implication_verdict": {"type": "string", "enum": list(get_args(ImplicationVerdict))},
        "materiality": {"type": "string", "enum": list(get_args(Materiality))},
    },
    "required": ["statement_check", "statement_label", "implication_check",
                 "implication_verdict", "materiality"],
}


def shared_prompt(pack: EvidencePack) -> str:
    """The same for every claim, so the facts table is only processed once."""
    table = "\n".join(map(pack.fact_line, pack.facts))
    system = f"{prompt('referee')}\nCOMPANY: {pack.company.name}\n\nFINANCIAL FACTS\n{table}"
    if trends := trend_lines(pack):
        system += "\n\nTRENDS (calculated by code, treat as correct)\n" + "\n".join(trends)
    return system


def trend_lines(pack: EvidencePack) -> list[str]:
    return [t.describe() for t in trends_for([f.id for f in pack.facts], pack)]


def claim_brief(checked: CheckedClaim, pack: EvidencePack) -> str:
    claim = checked.claim
    parts = ["CLAIM", f"Statement: {checked.text}", f"Implication: {checked.implication}",
             "", "CITED EVIDENCE"]
    parts += [pack.fact_line(f) for ref in claim.evidence_ids if (f := pack.fact(ref))]
    parts += [pack.passage_block(p) for ref in claim.evidence_ids if (p := pack.passage(ref))]
    if later := newer_data(claim.evidence_ids, pack):
        parts += ["", "NEWER DATA for the same measures (not cited by the claim)",
                  *map(pack.fact_line, later)]
    if sizes := claim_scales(claim.title, claim.evidence_ids, pack.facts, pack.scales):
        parts += ["", "SIZE (calculated by code, treat as correct)",
                  *(s.describe() for s in sizes)]
    parts += ["", "Reply with JSON."]
    return "\n".join(parts)


# The model sometimes opens a check with the rating word itself.
RATING_PREFIX = re.compile(r"^\s*(?:(?:supported|partly[_ ]supported|unsupported|contradicted|"
                           r"follows|overstated|does[_ ]not[_ ]follow)\s*(?::|\.?$)\s*)+", re.I)


def _plain(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def repeats(check: str, claim_part: str) -> bool:
    """True if a "check" is just the claim copied back."""
    check, claim_part = _plain(check), _plain(claim_part)
    return bool(check) and (
        check in claim_part
        or SequenceMatcher(None, check, claim_part, autojunk=False).ratio() >= 0.85)


class Check(NamedTuple):
    part: str  # "statement" or "conclusion"
    text: str  # the explanation, without any rating prefix
    passed: bool
    explains: bool


def _checks(a: Assessment, checked: CheckedClaim) -> list[Check]:
    """Copying the claim is harmless when agreeing with it, but is no reason for marking down."""
    out = []
    for part, raw, claim_part, passed in (
            ("statement", a.statement_check, checked.text, a.statement_label == "supported"),
            ("conclusion", a.implication_check, checked.implication,
             a.implication_verdict == "follows")):
        text = RATING_PREFIX.sub("", raw).strip()
        explains = bool(_plain(text)) and (passed or not repeats(text, claim_part))
        out.append(Check(part, text, passed, explains))
    return out


def unbacked_sentences(text: str, checked: CheckedClaim, pack: EvidencePack) -> list[str]:
    """Sentences of an explanation that quote a figure the evidence does not contain."""
    passages = " ".join(p.text for p in pack.passages)
    # an explanation may refer back to the claim's subject without naming it again
    context = f"{checked.text} {checked.implication}"
    return [s for s in SENTENCE.split(text)
            if figure_problems(s, pack.facts, passages, context)]


def _faults(a: Assessment, checked: CheckedClaim, pack: EvidencePack) -> list[str]:
    checks = _checks(a, checked)
    faults = [f"The {c.part} check gave no reason. Write a full sentence saying what the "
              "evidence shows or lacks." for c in checks if not c.explains]
    if any(unbacked_sentences(c.text, checked, pack) for c in checks):
        faults.append("A check quoted a figure that is not in the evidence. Type no figures.")
    return faults


def finalise(a: Assessment, checked: CheckedClaim, pack: EvidencePack) -> Ruling:
    """Combine the two steps, remove what cannot be trusted and apply the trend rule."""
    notes: list[str] = []
    kept: list[str] = []
    removed = False
    for check in _checks(a, checked):
        if not check.explains:
            if not check.passed:
                notes.append(f"The Referee marked down the {check.part} without giving a reason, "
                             "so treat this rating with caution.")
            continue
        bad = unbacked_sentences(check.text, checked, pack)
        removed = removed or bool(bad)
        kept += [s for s in SENTENCE.split(check.text) if s not in bad]
    if removed:
        notes.append("Part of the Referee's explanation quoted a figure that the evidence does "
                     "not contain, so it was removed.")
    if not kept and not notes:
        notes.append("The Referee gave no explanation for this rating.")

    ruling = a.ruling().model_copy(update={"reason": " ".join(kept), "notes": notes})
    claim = checked.claim
    if sizes := claim_scales(claim.title, claim.evidence_ids, pack.facts, pack.scales):
        ruling.materiality = sizes[0].level
        ruling.scale = [s.describe() for s in sizes]
    if stale := stale_trends(checked, pack):
        ruling.label = max(ruling.label, "partly_supported", key=SEVERITY.index)
        ruling.notes += [f"The claim leaves out newer data. {t.describe()}" for t in stale]
    if capped := [i.message for i in checked.issues if i.severity == "cap"]:
        ruling.label = max(ruling.label, "partly_supported", key=SEVERITY.index)
        ruling.notes += capped
    ruling.notes += [i.message for i in checked.issues if i.severity == "warn"]
    if pace := pace_checks(checked, pack):
        if all(t.latest.value <= t.annual.value for t in pace):
            ruling.label = max(ruling.label, "partly_supported", key=SEVERITY.index)
        ruling.notes += [f"Checked by code: {t.describe()}" for t in pace]
    return ruling


def rule(checked: CheckedClaim, pack: EvidencePack, llm: OllamaClient, name: str) -> Ruling:
    system, brief = shared_prompt(pack), claim_brief(checked, pack)

    def ask(user: str, step: str) -> Assessment:
        return llm.structured(step, system, user, RULING_SCHEMA, Assessment,
                              max_tokens=450, temperature=0.0)

    assessment = ask(brief, name)
    if faults := _faults(assessment, checked, pack):
        again = f"{brief}\n\nYour previous reply was rejected. {' '.join(faults)}"
        second = ask(again, f"{name} retry")
        if len(_faults(second, checked, pack)) < len(faults):  # never swap in a worse reply
            assessment = second
    return finalise(assessment, checked, pack)


def synthesis_schema(ids: list[str]) -> dict:
    strings = {"type": "array", "maxItems": 4, "items": {"type": "string"}}
    ref = {"type": "string", "enum": ids}
    pair = {"claim_a": ref, "claim_b": ref, "explanation": {"type": "string"}}
    return {
        "type": "object",
        "properties": {
            "contradictions": {"type": "array", "maxItems": 3, "items": {
                "type": "object", "properties": pair, "required": list(pair)}},
            "missing_information": strings,
            "key_question": {"type": "string"},
            "watch_next": strings,
            "assessment": {"type": "string"},
        },
        "required": ["contradictions", "missing_information", "key_question", "watch_next",
                     "assessment"],
    }


def synthesise(audited: list[tuple[str, CheckedClaim, str, str]], pack: EvidencePack,
               llm: OllamaClient) -> Synthesis:
    """`audited` holds (claim id, claim, label, referee reason)."""
    lines = [f"{ref} [{label}] {c.text} | Implication: {c.implication} | Referee: {reason}"
             for ref, c, label, reason in audited]
    missing = ", ".join(pack.missing) or "none"
    trends = "".join(f"\n{line}" for line in trend_lines(pack)) or " none"
    user = (f"COMPANY: {pack.company.name}\nData not available: {missing}\n"
            f"Trends calculated by code:{trends}\n\nAUDITED CLAIMS\n"
            + "\n".join(lines) + "\n\nReply with JSON.")
    return llm.structured("synthesis", prompt("synthesis"), user,
                          synthesis_schema([a[0] for a in audited]), Synthesis, max_tokens=900)
