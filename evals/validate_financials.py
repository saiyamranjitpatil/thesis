"""Check every reported figure against the tagged values inside the original filing.

This reads the filing document itself (inline XBRL), which is independent of the
company-facts API that THESIS extracts from.

    uv run python evals/validate_financials.py NVDA WMT AAPL
"""

from __future__ import annotations

import sys
from collections import defaultdict
from datetime import date

from lxml import etree

from thesis.config import load_settings
from thesis.data.metrics import load_financials
from thesis.data.sec import SecClient

NS_IX = "http://www.xbrl.org/2013/inlineXBRL"
NS_XBRLI = "http://www.xbrl.org/2003/instance"


def tagged_values(document: str) -> dict[tuple, set[float]]:
    """{(concept, start, end): values} for contexts without any dimension."""
    root = etree.fromstring(document.encode(), etree.XMLParser(recover=True, huge_tree=True))
    contexts: dict[str, tuple[date | None, date]] = {}
    for ctx in root.iter(f"{{{NS_XBRLI}}}context"):
        if ctx.find(f".//{{{NS_XBRLI}}}segment") is not None:
            continue
        period = ctx.find(f"{{{NS_XBRLI}}}period")
        instant = period.findtext(f"{{{NS_XBRLI}}}instant")
        if instant:
            contexts[ctx.get("id")] = (None, date.fromisoformat(instant.strip()[:10]))
        else:
            contexts[ctx.get("id")] = tuple(
                date.fromisoformat(period.findtext(f"{{{NS_XBRLI}}}{k}").strip()[:10])
                for k in ("startDate", "endDate"))
    values: dict[tuple, set[float]] = defaultdict(set)
    for node in root.iter(f"{{{NS_IX}}}nonFraction"):
        span = contexts.get(node.get("contextRef"))
        if span is None:
            continue
        text = "".join(node.itertext()).strip().replace(",", "").replace("\xa0", "")
        if node.get("format", "").endswith(("fixed-zero", "zerodash")):
            text = "0"
        try:
            value = float(text) * 10 ** int(node.get("scale") or 0)
        except ValueError:
            continue
        if node.get("sign") == "-":
            value = -value
        values[(node.get("name").split(":")[-1], *span)].add(value)
    return values


def validate(client: SecClient, ticker: str) -> tuple[int, int, list[str]]:
    financials = load_financials(client, ticker)
    cik = financials.company.cik
    recent = client.submissions(cik)["filings"]["recent"]
    documents = dict(zip(recent["accessionNumber"], recent["primaryDocument"], strict=True))
    cache: dict[str, dict] = {}
    checked, skipped, failures = 0, 0, []
    for fact in (f for f in financials.facts if not f.formula):
        source = fact.sources[0]
        if source.accession not in documents:
            skipped += 1
            continue
        if source.accession not in cache:
            cache[source.accession] = tagged_values(
                client.document(cik, source.accession, documents[source.accession]))
        found = cache[source.accession].get((source.concept, fact.start, fact.end))
        if not found:
            skipped += 1
            continue
        checked += 1
        tolerance = max(abs(fact.value) * 1e-6, 0.005)
        if not any(abs(abs(v) - abs(fact.value)) <= tolerance for v in found):
            failures.append(f"{fact.period} {fact.label}: ours {fact.value} filing {found}")
    return checked, skipped, failures


def main(tickers: list[str]) -> int:
    client = SecClient(load_settings())
    total = bad = 0
    for ticker in tickers:
        checked, skipped, failures = validate(client, ticker)
        total, bad = total + checked, bad + len(failures)
        print(f"{ticker}: {checked} values checked, {len(failures)} mismatched, "
              f"{skipped} not locatable in the filing")
        for line in failures:
            print("   ", line)
    accuracy = f"{100 * (total - bad) / total:.2f}% of {total}" if total else "nothing checked"
    print(f"accuracy: {accuracy}")
    return 1 if bad or not total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:] or ["NVDA", "WMT", "AAPL", "MSFT", "COST"]))
