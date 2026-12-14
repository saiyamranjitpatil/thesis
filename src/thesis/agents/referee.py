"""The Referee: audits claims one at a time, blind to their author, then sums up."""

from __future__ import annotations

from typing import get_args

from thesis.agents.analysts import prompt
from thesis.agents.llm import OllamaClient
from thesis.evidence.pack import EvidencePack
from thesis.evidence.verify import CheckedClaim
from thesis.models import Label, Materiality, Ruling, Synthesis

RULING_SCHEMA = {
    "type": "object",
    "properties": {
        "reason": {"type": "string"},
        "label": {"type": "string", "enum": list(get_args(Label))},
        "materiality": {"type": "string", "enum": list(get_args(Materiality))},
    },
    "required": ["reason", "label", "materiality"],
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
    parts += ["", "Reply with JSON."]
    return "\n".join(parts)


def rule(checked: CheckedClaim, pack: EvidencePack, llm: OllamaClient, name: str) -> Ruling:
    return llm.structured(name, shared_prompt(pack), claim_brief(checked, pack), RULING_SCHEMA,
                          Ruling, max_tokens=350, temperature=0.0)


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
