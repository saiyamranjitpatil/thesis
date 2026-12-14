"""Small SEC EDGAR client: identified, rate limited, cached on disk."""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import httpx

from thesis.config import Settings

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
ARCHIVE_URL = "https://www.sec.gov/Archives/edgar/data/{cik}/{accession}/{document}"

MIN_INTERVAL_S = 0.25  # well under the SEC limit of 10 requests per second
DAY = 86_400.0


class SecError(RuntimeError):
    """A request to the SEC failed in a way the caller should report."""


class UnknownTicker(SecError):
    pass


class SecClient:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None):
        self.cache_dir: Path = settings.data_dir / "cache" / "sec"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._http = httpx.Client(
            headers={"User-Agent": settings.sec_user_agent, "Accept-Encoding": "gzip, deflate"},
            timeout=60.0,
            transport=transport,
            follow_redirects=True,
        )
        self._last_request = 0.0

    def get_text(self, url: str, max_age_s: float | None = None) -> str:
        """Return the body of `url`. `max_age_s=None` means a cached copy never expires."""
        path = self.cache_dir / hashlib.sha256(url.encode()).hexdigest()[:32]
        if path.exists() and (max_age_s is None or time.time() - path.stat().st_mtime < max_age_s):
            return path.read_text(encoding="utf-8")
        try:
            body = self._download(url)
        except SecError:
            if path.exists():  # stale data beats no data; filings do not change once published
                return path.read_text(encoding="utf-8")
            raise
        tmp = path.with_suffix(".tmp")
        tmp.write_text(body, encoding="utf-8")
        tmp.replace(path)
        return body

    def _download(self, url: str) -> str:
        problem = "no attempt made"
        for attempt in range(3):
            wait = MIN_INTERVAL_S - (time.monotonic() - self._last_request)
            if wait > 0:
                time.sleep(wait)
            self._last_request = time.monotonic()
            try:
                response = self._http.get(url)
            except httpx.HTTPError as exc:
                problem = f"network error ({type(exc).__name__})"
            else:
                if response.status_code == 200:
                    return response.text
                problem = f"HTTP {response.status_code}"
                if response.status_code == 404:
                    break
            if attempt < 2:
                time.sleep(2.0 * (attempt + 1))
        raise SecError(f"SEC request failed: {problem} for {url}")

    def companies(self) -> list[tuple[str, str]]:
        """Every (ticker, registered name) the SEC lists, largest companies first."""
        rows = json.loads(self.get_text(TICKERS_URL, max_age_s=7 * DAY)).values()
        return [(row["ticker"].upper(), row["title"]) for row in rows]

    def lookup(self, ticker: str) -> tuple[int, str]:
        """Resolve a ticker to (CIK, registered name)."""
        wanted = ticker.strip().upper().replace(".", "-")
        for row in json.loads(self.get_text(TICKERS_URL, max_age_s=7 * DAY)).values():
            if row["ticker"].upper() == wanted:
                return int(row["cik_str"]), row["title"]
        raise UnknownTicker(f"{wanted!r} is not in the SEC ticker list.")

    def submissions(self, cik: int) -> dict:
        return json.loads(self.get_text(SUBMISSIONS_URL.format(cik=cik), max_age_s=DAY))

    def company_facts(self, cik: int) -> dict:
        return json.loads(self.get_text(FACTS_URL.format(cik=cik), max_age_s=DAY))

    def document(self, cik: int, accession: str, document: str) -> str:
        return self.get_text(self.document_url(cik, accession, document))

    @staticmethod
    def document_url(cik: int, accession: str, document: str) -> str:
        return ARCHIVE_URL.format(cik=cik, accession=accession.replace("-", ""), document=document)
