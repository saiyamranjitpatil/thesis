"""Does the Referee give the same rating when asked again?

    uv run python evals/consistency.py RUN_ID [RUN_ID ...]

At temperature 0 a repeated question gets an identical answer, which says nothing about how
close a rating was to going the other way. Each claim from the saved runs is therefore judged
several times with some randomness, under different seeds.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

from thesis.agents.llm import OllamaClient
from thesis.agents.referee import rule
from thesis.config import load_settings
from thesis.evidence.pack import EvidencePack
from thesis.evidence.scale import measure_all
from thesis.evidence.verify import CheckedClaim
from thesis.models import Financials
from thesis.store import Store

SEEDS = (1, 2, 3)


class Sampled(OllamaClient):
    """Same client, but every call uses the sampling temperature."""

    sample_temperature = 0.5

    def structured(self, *args, **kwargs):
        kwargs["temperature"] = self.sample_temperature
        return super().structured(*args, **kwargs)


def claims_of(store: Store, run_id: str):
    saved = store.load(run_id, "evidence")
    pack = EvidencePack.model_validate(saved["pack"])
    pack.scales = measure_all(pack.facts, Financials.model_validate(saved["financials"]))
    for item in store.load(run_id, "claims")["claims"]:
        checked = CheckedClaim.model_validate(item["checked"])
        if not checked.rejected:
            yield pack, item["ref"], item["side"], checked


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+")
    parser.add_argument("--db", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    settings = load_settings()
    store = Store(args.db or settings.data_dir / "thesis.sqlite3")

    rows = []
    for run_id in args.runs:
        for pack, ref, side, checked in claims_of(store, run_id):
            labels = []
            for seed in SEEDS:
                llm = Sampled(settings.ollama_url, settings.model, settings.num_ctx, seed=seed)
                labels.append(rule(checked, pack, llm, f"{ref} seed {seed}").label)
            rows.append({"run": run_id, "ref": ref, "side": side,
                         "title": checked.claim.title, "labels": labels})
            print(f"{run_id[:6]} {ref} {side} {labels}", flush=True)

    stands = [{label in ("supported", "partly_supported") for label in r["labels"]} for r in rows]
    summary = {
        "model": settings.model, "claims": len(rows), "samples": len(SEEDS),
        "same_rating_every_time": sum(len(set(r["labels"])) == 1 for r in rows),
        "stands_or_falls_the_same": sum(len(s) == 1 for s in stands),
        "average_agreement": round(sum(
            Counter(r["labels"]).most_common(1)[0][1] / len(SEEDS) for r in rows) / len(rows), 3),
    }
    print(json.dumps(summary, indent=1))
    if args.out:
        args.out.write_text(json.dumps({"summary": summary, "claims": rows}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
