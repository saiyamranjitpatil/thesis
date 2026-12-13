"""Keyword search over filing passages using SQLite's built-in full-text index."""

from __future__ import annotations

import sqlite3

from thesis.models import Passage


class PassageIndex:
    def __init__(self, passages: list[Passage]):
        self.passages = passages
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE VIRTUAL TABLE p USING fts5(text, tokenize='porter unicode61')")
        self.db.executemany("INSERT INTO p(rowid, text) VALUES (?, ?)",
                            enumerate((x.text for x in passages), start=1))

    def search(self, terms: tuple[str, ...], limit: int = 8) -> list[tuple[float, Passage]]:
        """Best matches first. Scores are bm25: lower is better."""
        query = " OR ".join(f'"{t}"' for t in terms)
        rows = self.db.execute(
            "SELECT rowid, bm25(p) FROM p WHERE p MATCH ? ORDER BY bm25(p) LIMIT ?",
            (query, limit)).fetchall()
        return [(score, self.passages[rowid - 1]) for rowid, score in rows]
