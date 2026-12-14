"""Bull and Bear: same evidence, opposite briefs, neither sees the other."""

from __future__ import annotations

from pathlib import Path
from typing import get_args

from thesis.agents.llm import OllamaClient
from thesis.evidence.pack import EvidencePack
from thesis.models import Side, Thesis, Topic

PROMPTS = Path(__file__).parent / "prompts"


def prompt(name: str) -> str:
    return (PROMPTS / f"{name}.txt").read_text(encoding="utf-8")


def thesis_schema(ids: list[str]) -> dict:
    """JSON schema that only allows citations that exist in the pack."""
    text = {"type": "string"}
    claim = {
        # evidence is chosen first so that the wording follows from it
        "fact_ids": {"type": "array", "maxItems": 5, "items": {
            "type": "string", "enum": [i for i in ids if i.startswith("F")]}},
        "passage_ids": {"type": "array", "minItems": 1, "maxItems": 2, "items": {
            "type": "string", "enum": [i for i in ids if i.startswith("P")] or ids}},
        "title": text,
        "statement": text,
        "implication": text,
        "quote": text,
        "counterpoint": text,
        "disproof": text,
        "topic": {"type": "string", "enum": list(get_args(Topic))},
    }
    return {
        "type": "object",
        "properties": {
            "claims": {"type": "array", "minItems": 4, "maxItems": 4, "items": {
                "type": "object", "properties": claim, "required": list(claim)}},
            "summary": text,
        },
        "required": ["claims", "summary"],
    }


def evidence_prompt(pack: EvidencePack) -> str:
    """Identical for every analyst, so Ollama can reuse its work on the evidence."""
    return (f"{prompt('common')}\nCOMPANY: {pack.company.name} ({pack.company.ticker}), "
            f"{pack.company.industry}\n\nEVIDENCE\n{pack.render()}")


def run_analyst(side: Side, pack: EvidencePack, llm: OllamaClient) -> Thesis:
    brief = f"{prompt(side)}\n{prompt('analyst')}\nReply with JSON."
    return llm.structured(side, evidence_prompt(pack), brief, thesis_schema(pack.ids), Thesis,
                          max_tokens=1900)
