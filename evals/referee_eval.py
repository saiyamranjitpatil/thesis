"""How well do the code checks and the Referee separate sound claims from flawed ones?

    uv run python evals/referee_eval.py            # main model
    uv run python evals/referee_eval.py --draft    # draft model
    uv run python evals/referee_eval.py --code-only
    uv run python evals/referee_eval.py --holdout    # claims never used for tuning
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from thesis.agents.llm import OllamaClient
from thesis.agents.referee import rule
from thesis.config import load_settings
from thesis.evidence.pack import EvidencePack
from thesis.evidence.verify import check_claim
from thesis.models import Claim

GOLDEN = Path(__file__).parent / "golden"
sys.path.insert(0, str(GOLDEN))

from claims_flawed import MECHANICAL, SEMANTIC  # noqa: E402
from claims_holdout import HOLDOUT  # noqa: E402
from claims_sound import SOUND  # noqa: E402


def cases(holdout: bool = False) -> list[tuple[bool, str, Claim]]:
    def claim(statement, implication, ids, quote=""):
        return Claim(title="Claim", statement=statement, implication=implication,
                     evidence_ids=ids, topic="growth", quote=quote)

    if holdout:
        return [(ok, "sound" if ok else "holdout flaw", claim(s, i, ids))
                for ok, s, i, ids in HOLDOUT]
    out = [(True, "sound", claim(*row)) for row in SOUND]
    out += [(False, kind, claim(s, i, ids, q)) for kind, s, i, ids, q in MECHANICAL]
    out += [(False, kind, claim(s, i, ids)) for kind, s, i, ids in SEMANTIC]
    return out


def main(args: list[str]) -> int:
    settings = load_settings()
    pack = EvidencePack.model_validate_json((GOLDEN / "nvda_pack.json").read_text())
    model = settings.draft_model if "--draft" in args else settings.model
    llm = None
    if "--code-only" not in args:
        llm = OllamaClient(settings.ollama_url, model, settings.num_ctx)
        llm.check()

    results = []
    for number, (sound, kind, claim) in enumerate(cases("--holdout" in args), start=1):
        checked = check_claim(claim, pack)
        if checked.rejected:
            outcome, detail = "rejected_by_code", checked.issues[0].message
        elif llm is None:
            outcome, detail = "passed_code", ""
        else:
            ruling = rule(checked, pack, llm, f"claim {number}")
            outcome, detail = ruling.label, ruling.reason
        # A sound claim should stand; a flawed one should not be passed as fully supported.
        stands = outcome in ("supported", "partly_supported", "passed_code")
        flagged = outcome not in ("supported", "passed_code")
        correct = stands if sound else flagged
        results.append({"n": number, "sound": sound, "kind": kind, "outcome": outcome,
                        "correct": correct, "text": checked.text, "detail": detail})
        print(f"{number:2} {'ok ' if correct else 'MISS'} {kind:26} {outcome:18} "
              f"{checked.text[:60]}", flush=True)

    sound = [r for r in results if r["sound"]]
    flawed = [r for r in results if not r["sound"]]
    seconds = sorted(s.seconds for s in llm.stats) if llm else []
    summary = {
        "model": None if llm is None else model,
        "set": "holdout" if "--holdout" in args else "development",
        "median_seconds_per_ruling": round(seconds[len(seconds) // 2], 1) if seconds else None,
        "flawed_flagged": f"{sum(r['correct'] for r in flawed)}/{len(flawed)}",
        "flawed_fully_rejected": sum(
            r["outcome"] in ("rejected_by_code", "unsupported", "contradicted") for r in flawed),
        "sound_kept": f"{sum(r['correct'] for r in sound)}/{len(sound)}",
        "sound_fully_supported": sum(r["outcome"] == "supported" for r in sound),
    }
    print(json.dumps(summary, indent=1))
    if llm is not None:
        out = GOLDEN.parent / "results"
        out.mkdir(exist_ok=True)
        name = f"referee_{model.replace(':', '-')}_{summary['set']}.json"
        (out / name).write_text(json.dumps({"summary": summary, "cases": results}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
