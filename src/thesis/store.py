"""Saved runs. Each stage is written as soon as it finishes, so a failed run can resume."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, ticker TEXT NOT NULL, model TEXT NOT NULL,
    created TEXT NOT NULL, status TEXT NOT NULL, error TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS stages (
    run_id TEXT NOT NULL, name TEXT NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY (run_id, name));
"""


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with self._connect() as db:
            db.executescript(SCHEMA)

    def _connect(self):
        # closing() because sqlite3's own context manager commits but does not close
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        return closing(db)

    def create(self, ticker: str, model: str) -> str:
        run_id = uuid.uuid4().hex[:12]
        with self._connect() as db:
            db.execute("INSERT INTO runs VALUES (?, ?, ?, ?, 'running', '')",
                       (run_id, ticker.upper(), model,
                        datetime.now().isoformat(timespec="seconds")))
        return run_id

    def set_status(self, run_id: str, status: str, error: str = "") -> None:
        with self._connect() as db:
            db.execute("UPDATE runs SET status = ?, error = ? WHERE id = ?",
                       (status, error, run_id))

    def save(self, run_id: str, name: str, payload: Any) -> None:
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO stages VALUES (?, ?, ?)",
                       (run_id, name, json.dumps(payload, default=str)))

    def load(self, run_id: str, name: str) -> Any | None:
        with self._connect() as db:
            row = db.execute("SELECT payload FROM stages WHERE run_id = ? AND name = ?",
                             (run_id, name)).fetchone()
        return json.loads(row["payload"]) if row else None

    def stages(self, run_id: str) -> dict[str, Any]:
        """Everything saved so far for a run."""
        with self._connect() as db:
            rows = db.execute("SELECT name, payload FROM stages WHERE run_id = ?",
                              (run_id,)).fetchall()
        return {r["name"]: json.loads(r["payload"]) for r in rows}

    def run(self, run_id: str) -> dict | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return dict(row) if row else None

    def runs(self, limit: int = 30) -> list[dict]:
        with self._connect() as db:
            rows = db.execute("SELECT * FROM runs ORDER BY created DESC LIMIT ?",
                              (limit,)).fetchall()
        return [dict(r) for r in rows]
