"""Command line: uv run python -m thesis NVDA [--draft] [--resume RUN_ID]"""

from __future__ import annotations

import argparse
import sys
import time

from thesis.agents.llm import LLMError, OllamaClient
from thesis.config import load_settings
from thesis.data.metrics import UnsupportedCompany
from thesis.data.sec import SecError
from thesis.pipeline import Pipeline
from thesis.store import Store


def main() -> int:
    parser = argparse.ArgumentParser(prog="thesis")
    parser.add_argument("ticker")
    parser.add_argument("--draft", action="store_true", help="use the smaller, faster model")
    parser.add_argument("--resume", metavar="RUN_ID")
    args = parser.parse_args()

    settings = load_settings()
    store = Store(settings.data_dir / "thesis.sqlite3")
    llm = OllamaClient(settings.ollama_url,
                       settings.draft_model if args.draft else settings.model, settings.num_ctx)
    started = time.monotonic()

    def show(message: str, fraction: float) -> None:
        print(f"[{time.monotonic() - started:6.0f}s {fraction:4.0%}] {message}", flush=True)

    try:
        report = Pipeline(settings, store, llm).run(args.ticker, args.resume, show)
    except (LLMError, SecError, UnsupportedCompany, RuntimeError) as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        return 1
    v = report.verdict
    print(f"\nRun {report.run_id}: {v.balance}, {v.confidence} confidence")
    print(f"Bull strength {v.bull.strength}, Bear strength {v.bear.strength}")
    for c in report.claims:
        label = "rejected" if c.checked.rejected else (c.ruling.label if c.ruling else "not run")
        print(f"  {c.ref} {c.side:4} {label:16} {c.checked.claim.title}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
