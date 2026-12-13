"""Runtime settings. Secrets come from the environment or a git-ignored local file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_local_env(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


@dataclass(frozen=True)
class Settings:
    sec_contact_email: str
    ollama_url: str
    model: str
    draft_model: str
    num_ctx: int
    data_dir: Path

    @property
    def sec_user_agent(self) -> str:
        if not self.sec_contact_email:
            raise RuntimeError(
                "SEC_CONTACT_EMAIL is not set. Copy .env.example to a local env file and fill it in."
            )
        return f"THESIS research prototype {self.sec_contact_email}"


def load_settings() -> Settings:
    _load_local_env(ROOT / ".env")
    return Settings(
        sec_contact_email=os.environ.get("SEC_CONTACT_EMAIL", ""),
        ollama_url=os.environ.get("OLLAMA_URL", "http://localhost:11434"),
        model=os.environ.get("THESIS_MODEL", "qwen3:8b"),
        draft_model=os.environ.get("THESIS_DRAFT_MODEL", "qwen2.5:3b"),
        num_ctx=int(os.environ.get("THESIS_NUM_CTX", "8192")),
        data_dir=Path(os.environ.get("THESIS_DATA_DIR", ROOT / "data")),
    )
