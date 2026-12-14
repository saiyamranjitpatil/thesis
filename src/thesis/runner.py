"""Runs research in a background thread, so closing or leaving the page never loses it."""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from thesis.agents.llm import OllamaClient
from thesis.config import Settings
from thesis.data.metrics import load_financials
from thesis.data.sec import SecClient
from thesis.pipeline import Pipeline
from thesis.store import Store


class Stopped(RuntimeError):
    """The user stopped the run. Finished stages are kept."""


class Busy(RuntimeError):
    pass


@dataclass
class Progress:
    run_id: str
    ticker: str
    started: float  # epoch seconds
    message: str = "Starting"
    fraction: float = 0.0
    tokens: int = 0  # written so far in the current model call
    stopping: bool = False


class Runner:
    """One run at a time: two models in memory would not fit on this machine."""

    def __init__(self, settings: Settings, store: Store,
                 make_llm: Callable[[], OllamaClient] | None = None,
                 sec: SecClient | None = None):
        self.settings, self.store = settings, store
        self._make_llm = make_llm or (lambda: OllamaClient(
            settings.ollama_url, settings.model, settings.num_ctx))
        self._sec = sec
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._progress: Progress | None = None

    @property
    def current(self) -> Progress | None:
        """The run in progress, or None."""
        return self._progress if self._thread and self._thread.is_alive() else None

    def start(self, ticker: str) -> str:
        """Check that the company and the model are usable, then start. Returns the run id."""
        self._refuse_if_busy()
        llm = self._make_llm()
        llm.check()
        sec = self._sec or SecClient(self.settings)
        load_financials(sec, ticker)  # refuses unsupported companies; the result is cached
        return self._launch(self.store.create(ticker, llm.model), ticker, llm, sec)

    def resume(self, run_id: str) -> None:
        self._refuse_if_busy()
        run = self.store.run(run_id)
        if run is None:
            raise ValueError("That run no longer exists.")
        llm = self._make_llm()
        llm.check()
        self._launch(run_id, run["ticker"], llm, self._sec or SecClient(self.settings))

    def stop(self) -> None:
        if progress := self.current:
            progress.stopping = True

    def wait(self, timeout: float | None = None) -> None:
        if self._thread:
            self._thread.join(timeout)

    def _refuse_if_busy(self) -> None:
        if current := self.current:
            raise Busy(f"{current.ticker} is still running. Wait for it or stop it first.")

    def _launch(self, run_id: str, ticker: str, llm: OllamaClient, sec: SecClient) -> str:
        with self._lock:
            self._refuse_if_busy()
            progress = Progress(run_id, ticker.upper(), time.time())
            self._progress = progress
            self._thread = threading.Thread(
                target=self._work, args=(progress, llm, sec), daemon=True)
            self._thread.start()
        return run_id

    def _work(self, progress: Progress, llm: OllamaClient, sec: SecClient) -> None:
        events: list[dict] = []

        def check_stop() -> None:
            if progress.stopping:
                raise Stopped("You stopped this run.")

        def on_token(_label: str, count: int) -> None:
            check_stop()
            progress.tokens = count

        def on_progress(message: str, fraction: float) -> None:
            check_stop()
            progress.message, progress.fraction, progress.tokens = message, fraction, 0
            events.append({"at": round(time.time() - progress.started, 1), "message": message})

        llm.on_token = on_token
        awake = _keep_awake()
        try:
            Pipeline(self.settings, self.store, llm, sec).run(
                progress.ticker, progress.run_id, on_progress)
        except Exception:  # noqa: BLE001 - the pipeline has already saved the reason
            pass
        finally:
            earlier = self.store.load(progress.run_id, "timing") or []
            self.store.save(progress.run_id, "timing", [*earlier, {
                "seconds": round(time.time() - progress.started, 1), "events": events}])
            if awake:
                awake.terminate()


def _keep_awake() -> subprocess.Popen | None:
    """Stop macOS sleeping mid-run. Ends with the run, or with this process."""
    if not shutil.which("caffeinate"):
        return None
    return subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
