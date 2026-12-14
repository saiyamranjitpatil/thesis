"""Give an author one chance to fix a claim that failed the code checks."""

from __future__ import annotations

from thesis.agents.analysts import evidence_prompt, prompt, thesis_schema
from thesis.agents.llm import OllamaClient
from thesis.evidence.pack import EvidencePack
from thesis.evidence.verify import CheckedClaim
from thesis.models import Claim


def repair_claim(checked: CheckedClaim, pack: EvidencePack, llm: OllamaClient,
                 name: str) -> Claim:
    schema = thesis_schema(pack.ids)["properties"]["claims"]["items"]
    problems = "\n".join(f"- {i.message}" for i in checked.issues if i.severity != "warn")
    brief = (f"{prompt('analyst')}\n"
             f"This claim failed verification:\nTitle: {checked.claim.title}\n"
             f"Statement: {checked.text}\nImplication: {checked.implication}\n\n"
             f"Problems:\n{problems}\n\n"
             "Rewrite this one claim so every problem is fixed. Remove any figure you cannot "
             "cite exactly, and any reason that belongs to another period. "
             "Reply with JSON for the single claim.")
    return llm.structured(name, evidence_prompt(pack), brief, schema, Claim, max_tokens=600)
