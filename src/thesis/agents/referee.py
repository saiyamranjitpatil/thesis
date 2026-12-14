"""The Referee: audits claims one at a time, blind to their author, then sums up."""

from __future__ import annotations

from typing import Literal, get_args

from pydantic import BaseModel

from thesis.agents.analysts import prompt
from thesis.agents.llm import OllamaClient
from thesis.evidence.pack import EvidencePack
from thesis.evidence.verify import CheckedClaim, newer_data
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
    return f"{prompt('referee')}\nCOMPANY: {pack.company.name}\n\nFINANCIAL FACTS\n{table}"


def claim_brief(checked: CheckedClaim, pack: EvidencePack) -> str:
    claim = checked.claim
    parts = ["CLAIM", f"Statement: {checked.text}", f"Implication: {checked.implication}",
             "", "CITED EVIDENCE"]
    parts += [pack.fact_line(f) for ref in claim.evidence_ids if (f := pack.fact(ref))]
    parts += [pack.passage_block(p) for ref in claim.evidence_ids if (p := pack.passage(ref))]
    if later := newer_data(claim.evidence_ids, pack):
        parts += ["", "NEWER DATA for the same measures (not cited by the claim)",
                  *map(pack.fact_line, later)]
    parts += ["", "Reply with JSON."]
    return "\n".join(parts)


def rule(checked: CheckedClaim, pack: EvidencePack, llm: OllamaClient, name: str) -> Ruling:
    return llm.structured(name, shared_prompt(pack), claim_brief(checked, pack), RULING_SCHEMA,
                          Assessment, max_tokens=450, temperature=0.0).ruling()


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
    user = (f"COMPANY: {pack.company.name}\nData not available: {missing}\n\nAUDITED CLAIMS\n"
            + "\n".join(lines) + "\n\nReply with JSON.")
    return llm.structured("synthesis", prompt("synthesis"), user,
                          synthesis_schema([a[0] for a in audited]), Synthesis, max_tokens=900)
