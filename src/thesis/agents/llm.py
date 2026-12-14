"""Structured calls to a local Ollama model."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    pass


@dataclass
class CallStats:
    label: str
    model: str
    seconds: float
    prompt_tokens: int
    output_tokens: int
    attempts: int


@dataclass
class OllamaClient:
    url: str
    model: str
    num_ctx: int = 8192
    seed: int = 7
    timeout_s: float = 900.0
    stats: list[CallStats] = field(default_factory=list)
    on_token: Callable[[str, int], None] | None = None
    transport: httpx.BaseTransport | None = None

    def check(self) -> None:
        """Fail early with a useful message if Ollama or the model is missing."""
        try:
            with self._http(10) as http:
                names = [m["name"] for m in http.get("/api/tags").raise_for_status()
                         .json()["models"]]
        except (httpx.HTTPError, KeyError, ValueError) as exc:
            raise LLMError(f"Ollama is not reachable at {self.url}. Start the Ollama app.") from exc
        if self.model not in names:
            raise LLMError(f"Model {self.model} is not installed. Run: ollama pull {self.model}")

    def _http(self, timeout: float) -> httpx.Client:
        return httpx.Client(base_url=self.url, timeout=timeout, transport=self.transport)

    def _stream(self, body: dict, label: str) -> tuple[str, dict]:
        pieces: list[str] = []
        try:
            with self._http(self.timeout_s) as http:
                with http.stream("POST", "/api/chat", json=body) as response:
                    if response.status_code != 200:
                        response.read()
                        raise LLMError(f"Ollama error {response.status_code}: {response.text}")
                    for line in response.iter_lines():
                        if not line:
                            continue
                        data = json.loads(line)
                        if "error" in data:
                            raise LLMError(f"Ollama error: {data['error']}")
                        pieces.append(data.get("message", {}).get("content", ""))
                        if self.on_token:
                            self.on_token(label, len(pieces))
                        if data.get("done"):
                            return "".join(pieces), data
        except httpx.HTTPError as exc:
            raise LLMError(f"Ollama request failed ({type(exc).__name__}).") from exc
        raise LLMError("Ollama stopped before finishing its reply.")

    def structured(self, label: str, system: str, user: str, schema: dict, out: type[T],
                   max_tokens: int = 1600, temperature: float = 0.2) -> T:
        """Return a validated object, retrying once with the validation error."""
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        started, problem = time.monotonic(), ""
        for attempt in (1, 2):
            body = {"model": self.model, "messages": messages, "stream": True, "format": schema,
                    "keep_alive": "10m",
                    "options": {"num_ctx": self.num_ctx, "temperature": temperature,
                                "seed": self.seed, "num_predict": max_tokens}}
            if "qwen3" in self.model:  # thinking mode is far too slow on this hardware
                body["think"] = False
            content, final = self._stream(body, label)
            used = final.get("prompt_eval_count", 0)
            if used >= self.num_ctx - 16:
                raise LLMError(f"{label}: the evidence did not fit in the model's context.")
            try:
                result = out.model_validate_json(content)
            except ValidationError as exc:
                cut = " It was cut off; be shorter." if final.get("done_reason") == "length" else ""
                problem = f"{exc.error_count()} schema errors.{cut}"
                messages += [{"role": "assistant", "content": content},
                             {"role": "user", "content": f"That reply was invalid: {problem} "
                              f"{str(exc)[:600]} Reply again with valid JSON only."}]
                continue
            self.stats.append(CallStats(label, self.model, time.monotonic() - started, used,
                                        final.get("eval_count", 0), attempt))
            return result
        raise LLMError(f"{label}: no valid reply after a retry ({problem})")
