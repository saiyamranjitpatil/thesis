"""How big is a figure next to the company, and is the change unusual for it?

Importance used to be the Referee's opinion, and it called everything "high". Where a claim rests
on a figure, code now decides, using the rough thresholds auditors use for materiality: about 1%
of revenue or assets starts to matter and 5% is clearly large.
"""

from __future__ import annotations

import re

from thesis.evidence.verify import NAMES, base_metric
from thesis.models import Fact, Financials, Scale

BALANCE_SHEET = {"cash", "short_term_investments", "receivables", "inventory", "total_debt",
                 "net_cash", "equity"}
FLOWS = {"revenue", "gross_profit", "rd_expense", "sga_expense", "operating_income",
         "interest_expense", "net_income", "operating_cash_flow", "free_cash_flow", "capex",
         "buybacks", "dividends"}
SHARES_OF_REVENUE = {"gross_margin", "operating_margin", "net_margin", "fcf_margin",
                     "rd_intensity"}
MIN_HISTORY = 3  # earlier years needed before calling a change unusual


def _name(metric: str) -> str:
    names = {"capex": "capital expenditure", "rd_expense": "R&D expense",
             "sga_expense": "SG&A expense", "rd_intensity": "R&D expense",
             "fcf_margin": "free cash flow", "gross_margin": "gross margin",
             "buybacks": "share repurchases"}
    return names.get(metric, metric.replace("_", " "))


def _history(fact: Fact, financials: Financials) -> str:
    """How an annual change compares with the same change in earlier years."""
    earlier = [f for f in financials.series(fact.metric)
               if f.period.startswith("FY") and f.end < fact.end]
    if not fact.period.startswith("FY") or len(earlier) < MIN_HISTORY:
        return ""
    values = [f.value for f in earlier]
    if fact.value > max(values):
        place = "above"
    elif fact.value < min(values):
        place = "below"
    else:
        place = "within"
    unit = " points" if fact.unit == "points" else "%"
    return (f"{place} its range for the {len(values)} years before "
            f"({min(values):+.1f} to {max(values):+.1f}{unit})")


def measure(fact: Fact, financials: Financials) -> Scale | None:
    """None when the figure has no natural size, such as a current ratio."""
    metric = base_metric(fact.metric)
    is_change = fact.metric != metric
    base_name = "total assets" if metric in BALANCE_SHEET else "revenue"
    base = financials.get(base_name.replace(" ", "_"), fact.period)

    if metric in BALANCE_SHEET | FLOWS:
        amount = fact.value
        if is_change:  # a percentage says nothing about size, so use the amount behind it
            values = [f.value for ref in fact.inputs if (f := financials.by_id(ref))]
            if len(values) != 2:
                return None
            amount = values[0] - values[1]
        if base is None or base.value <= 0:
            return None
        share = abs(amount) / base.value * 100
    elif metric in SHARES_OF_REVENUE:
        share = abs(fact.value)
        base_name = "revenue"
        margin = financials.get("operating_margin", fact.period)
        if is_change and margin and margin.value > 0:
            # a point of margin means far more to a thin-margin company
            share, base_name = share / margin.value * 100, "operating income"
    else:
        return None
    return Scale(share=share, base=base_name, is_change=is_change, label=_name(metric),
                 history=_history(fact, financials) if is_change else "")


def measure_all(facts: list[Fact], financials: Financials) -> dict[str, Scale]:
    return {f.id: scale for f in facts if (scale := measure(f, financials))}


def claim_scales(title: str, refs: list[str], facts: list[Fact],
                 scales: dict[str, Scale]) -> list[Scale]:
    """The sizes that decide a claim's importance, largest first.

    Only the measures named in the title count if there are any, so a claim about a small item
    cannot borrow weight from a large figure mentioned beside it. Changes count before levels:
    a claim that inventory surged is about the rise, not the stock.
    """
    cited = [(f, scales[f.id]) for f in facts if f.id in refs and f.id in scales]
    named = [(f, s) for f, s in cited
             if re.search(NAMES.get(base_metric(f.metric), "$^"), title, re.I)]
    chosen = named or cited
    changes = [(f, s) for f, s in chosen if s.is_change]
    latest: dict[str, tuple[Fact, Scale]] = {}
    for f, s in changes or chosen:  # one size per measure: the most recent
        if f.metric not in latest or f.end > latest[f.metric][0].end:
            latest[f.metric] = (f, s)
    return sorted((s for _, s in latest.values()), key=lambda s: -s.share)
