"""Turn SEC company facts into a clean, sourced set of financial facts.

Rules that protect correctness:
* periods are chosen by their actual start and end dates, never by the filing's `fy` field;
* tags are tried in order for every period separately, because companies change tags;
* the most recently filed value wins and a change from the original is noted;
* per-share and share-count values filed before a stock split are dropped, not mixed;
* a missing value stays missing. It is never treated as zero.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from thesis.data.sec import SecClient
from thesis.models import Company, Fact, Financials, Source, Unit

ANNUAL_FORMS = {"10-K", "10-K/A"}
INTERIM_FORMS = {"10-Q", "10-Q/A"}
YEARS = 5


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    tags: tuple[str, ...]
    unit: Unit = "USD"
    instant: bool = False
    per_share: bool = False


METRICS: tuple[Metric, ...] = (
    Metric("revenue", "Revenue", ("RevenueFromContractWithCustomerExcludingAssessedTax",
           "Revenues", "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet")),
    Metric("cost_of_revenue", "Cost of revenue",
           ("CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold")),
    Metric("gross_profit", "Gross profit", ("GrossProfit",)),
    Metric("rd_expense", "R&D expense", ("ResearchAndDevelopmentExpense",)),
    Metric("sga_expense", "SG&A expense", ("SellingGeneralAndAdministrativeExpense",)),
    Metric("operating_income", "Operating income", ("OperatingIncomeLoss",)),
    Metric("interest_expense", "Interest expense",
           ("InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt")),
    Metric("net_income", "Net income", ("NetIncomeLoss", "ProfitLoss")),
    Metric("eps_diluted", "Diluted EPS", ("EarningsPerShareDiluted",), "USD/share",
           per_share=True),
    Metric("diluted_shares", "Diluted shares",
           ("WeightedAverageNumberOfDilutedSharesOutstanding",), "shares", per_share=True),
    Metric("operating_cash_flow", "Operating cash flow",
           ("NetCashProvidedByUsedInOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations")),
    Metric("capex", "Capital expenditure",
           ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets")),
    Metric("buybacks", "Share repurchases", ("PaymentsForRepurchaseOfCommonStock",)),
    Metric("dividends", "Dividends paid",
           ("PaymentsOfDividendsCommonStock", "PaymentsOfDividends")),
    Metric("cash", "Cash and equivalents", ("CashAndCashEquivalentsAtCarryingValue",),
           instant=True),
    Metric("short_term_investments", "Current marketable securities",
           ("MarketableSecuritiesCurrent", "ShortTermInvestments", "DebtSecuritiesCurrent",
            "AvailableForSaleSecuritiesDebtSecuritiesCurrent"), instant=True),
    Metric("receivables", "Accounts receivable", ("AccountsReceivableNetCurrent",), instant=True),
    Metric("inventory", "Inventory", ("InventoryNet",), instant=True),
    Metric("current_assets", "Current assets", ("AssetsCurrent",), instant=True),
    Metric("total_assets", "Total assets", ("Assets",), instant=True),
    Metric("current_liabilities", "Current liabilities", ("LiabilitiesCurrent",), instant=True),
    Metric("debt_current", "Current debt", ("DebtCurrent", "LongTermDebtCurrent"), instant=True),
    Metric("short_term_borrowings", "Short-term borrowings",
           ("ShortTermBorrowings", "CommercialPaper"), instant=True),
    Metric("debt_noncurrent", "Long-term debt",
           ("LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations"), instant=True),
    Metric("equity", "Shareholders' equity", ("StockholdersEquity",), instant=True),
)

BY_KEY = {m.key: m for m in METRICS}


class UnsupportedCompany(RuntimeError):
    """The MVP cannot analyse this company correctly, so it refuses."""


@dataclass
class _Point:
    value: float
    start: date | None
    end: date
    filed: date
    accession: str
    form: str
    concept: str
    original: float

    @property
    def days(self) -> int:
        return (self.end - self.start).days if self.start else 0


def _rows(gaap: dict, metric: Metric) -> Iterable[tuple[int, str, dict]]:
    for rank, tag in enumerate(metric.tags):
        for rows in gaap.get(tag, {}).get("units", {}).values():
            for row in rows:
                if row.get("form") in ANNUAL_FORMS | INTERIM_FORMS:
                    yield rank, tag, row


def _periods(gaap: dict, metric: Metric) -> list[_Point]:
    """One point per (start, end): best tag first, then the latest filing."""
    grouped: dict[tuple[str | None, str], list[tuple[int, str, dict]]] = {}
    for rank, tag, row in _rows(gaap, metric):
        grouped.setdefault((row.get("start"), row["end"]), []).append((rank, tag, row))
    points = []
    for (start, end), candidates in grouped.items():
        best = min(rank for rank, _, _ in candidates)
        same_tag = sorted((c for c in candidates if c[0] == best), key=lambda c: c[2]["filed"])
        _, tag, latest = same_tag[-1]
        points.append(_Point(
            value=float(latest["val"]),
            start=date.fromisoformat(start) if start else None,
            end=date.fromisoformat(end),
            filed=date.fromisoformat(latest["filed"]),
            accession=latest["accn"],
            form=latest["form"],
            concept=tag,
            original=float(same_tag[0][2]["val"]),
        ))
    return points


def split_basis_date(gaap: dict) -> date | None:
    """First filing date that reflects the latest stock split, or None.

    Only share counts are examined: a split multiplies them, ordinary restatements do not.
    """
    history: dict[tuple, list[tuple[str, float]]] = {}
    for _, tag, row in _rows(gaap, BY_KEY["diluted_shares"]):
        history.setdefault((tag, row.get("start"), row["end"]), []).append(
            (row["filed"], float(row["val"])))
    changes: list[date] = []
    for values in history.values():
        values.sort()
        for (_, before), (filed, after) in zip(values, values[1:], strict=False):
            if before and after and max(before / after, after / before) >= 1.4:
                changes.append(date.fromisoformat(filed))
    if not changes:
        return None
    # Restatements of one split appear over about a year; return the first of the latest group.
    latest = max(changes)
    return min(d for d in changes if (latest - d).days <= 400)


def _fiscal_years(gaap: dict) -> dict[date, int]:
    """Map each fiscal year end to its label, using each 10-K's own current period."""
    current: dict[str, tuple[date, int, str]] = {}
    for key in ("revenue", "net_income", "total_assets"):
        for _, _, row in _rows(gaap, BY_KEY[key]):
            if row["form"] in ANNUAL_FORMS and row.get("fy") and row.get("fp") == "FY":
                end = date.fromisoformat(row["end"])
                known = current.get(row["accn"])
                if known is None or end > known[0]:
                    current[row["accn"]] = (end, int(row["fy"]), row["filed"])
    labels: dict[date, int] = {}
    for end, year, _ in sorted(current.values(), key=lambda c: c[2]):
        labels.setdefault(end, year)
    return labels


def _label_year(end: date, labels: dict[date, int]) -> int:
    if end in labels:
        return labels[end]
    if labels:  # step whole years from the nearest labelled year end
        nearest = min(labels, key=lambda known: abs((end - known).days))
        return labels[nearest] + round((end - nearest).days / 365.25)
    return end.year


class _Builder:
    def __init__(self, cik: int):
        self.cik = cik
        self.facts: list[Fact] = []
        self._index: dict[tuple[str, str], Fact] = {}

    def add(self, fact: Fact) -> Fact:
        fact.id = f"F{len(self.facts) + 1}"
        self.facts.append(fact)
        self._index[(fact.metric, fact.period)] = fact
        return fact

    def get(self, metric: str, period: str) -> Fact | None:
        return self._index.get((metric, period))

    def reported(self, metric: Metric, point: _Point, period: str) -> Fact:
        note = ""
        if point.original != point.value:
            note = f"Restated: first reported as {point.original:,.2f}."
        url = (f"https://www.sec.gov/Archives/edgar/data/{self.cik}/"
               f"{point.accession.replace('-', '')}/{point.accession}-index.html")
        return self.add(Fact(
            metric=metric.key, label=metric.label, value=point.value, unit=metric.unit,
            period=period, end=point.end, start=point.start, note=note,
            sources=[Source(accession=point.accession, form=point.form, filed=point.filed,
                            url=url, concept=point.concept)],
        ))

    def derived(self, metric: str, label: str, value: float, unit: Unit, like: Fact,
                formula: str, inputs: list[Fact], note: str = "") -> Fact:
        sources = list({s.accession: s for f in inputs for s in f.sources}.values())
        return self.add(Fact(
            metric=metric, label=label, value=value, unit=unit, period=like.period,
            end=like.end, start=like.start, formula=formula, inputs=[f.id for f in inputs],
            sources=sources, note=note,
        ))


def _derive_period(b: _Builder, period: str) -> None:
    """Ratios and totals within one period."""
    def pair(x: str, y: str) -> tuple[Fact, Fact] | None:
        a, c = b.get(x, period), b.get(y, period)
        return (a, c) if a and c else None

    def margin(key: str, label: str, numerator: str) -> None:
        if (p := pair(numerator, "revenue")) and p[1].value > 0:
            b.derived(key, label, 100 * p[0].value / p[1].value, "percent", p[1],
                      f"{numerator} / revenue", list(p))

    if b.get("gross_profit", period) is None and (p := pair("revenue", "cost_of_revenue")):
        b.derived("gross_profit", "Gross profit", p[0].value - p[1].value, "USD", p[0],
                  "revenue - cost_of_revenue", list(p))
    margin("gross_margin", "Gross margin", "gross_profit")
    margin("operating_margin", "Operating margin", "operating_income")
    margin("net_margin", "Net margin", "net_income")
    margin("rd_intensity", "R&D as share of revenue", "rd_expense")

    if p := pair("operating_cash_flow", "capex"):
        fcf = b.derived("free_cash_flow", "Free cash flow", p[0].value - p[1].value, "USD", p[0],
                        "operating_cash_flow - capex", list(p))
        margin("fcf_margin", "Free cash flow margin", "free_cash_flow")
        income = b.get("net_income", period)
        if income and income.value > 0:
            b.derived("cash_conversion", "Free cash flow / net income", fcf.value / income.value,
                      "ratio", fcf, "free_cash_flow / net_income", [fcf, income])


def _derive_balance(b: _Builder, period: str) -> None:
    get = lambda key: b.get(key, period)  # noqa: E731
    current, noncurrent = get("debt_current"), get("debt_noncurrent")
    cash, investments, equity = get("cash"), get("short_term_investments"), get("equity")
    debt = None
    if noncurrent:
        parts = [f for f in (current, noncurrent) if f]
        borrowings = get("short_term_borrowings")
        # "DebtCurrent" already includes short-term borrowings; other current tags do not.
        if borrowings and not (current and current.sources[0].concept == "DebtCurrent"):
            parts.insert(0, borrowings)
        debt = b.derived(
            "total_debt", "Total debt", sum(f.value for f in parts), "USD", noncurrent,
            " + ".join(f.metric for f in parts), parts,
            "" if current else "Current portion not reported; long-term debt only.")
    if debt and cash:
        parts = [f for f in (cash, investments, debt) if f]
        liquid = cash.value + (investments.value if investments else 0)
        b.derived("net_cash", "Net cash (debt)", liquid - debt.value, "USD", cash,
                  "cash + current securities - total_debt", parts,
                  "" if investments else "No current securities reported; cash only.")
    if debt and equity and equity.value > 0:
        b.derived("debt_to_equity", "Debt / equity", debt.value / equity.value, "ratio", equity,
                  "total_debt / equity", [debt, equity])
    assets, liabilities = get("current_assets"), get("current_liabilities")
    if assets and liabilities and liabilities.value > 0:
        b.derived("current_ratio", "Current ratio", assets.value / liabilities.value, "ratio",
                  assets, "current_assets / current_liabilities", [assets, liabilities])


GROWTH = (
    ("revenue", "Revenue growth"), ("gross_profit", "Gross profit growth"),
    ("operating_income", "Operating income growth"), ("net_income", "Net income growth"),
    ("operating_cash_flow", "Operating cash flow growth"), ("capex", "Capital expenditure growth"),
    ("inventory", "Inventory growth"), ("receivables", "Receivables growth"),
    ("diluted_shares", "Diluted share count change"), ("rd_expense", "R&D expense growth"),
)
MARGINS = (("gross_margin", "Gross margin"), ("operating_margin", "Operating margin"),
           ("net_margin", "Net margin"))


def _derive_change(b: _Builder, period: str, prior: str) -> None:
    for key, label in GROWTH:
        now, before = b.get(key, period), b.get(key, prior)
        if now and before and before.value > 0:  # growth from a loss or zero is meaningless
            b.derived(f"{key}_growth", f"{label} vs {prior}",
                      100 * (now.value / before.value - 1), "percent", now,
                      f"{key} / {key}[{prior}] - 1", [now, before])
    for key, label in MARGINS:
        now, before = b.get(key, period), b.get(key, prior)
        if now and before:
            b.derived(f"{key}_change", f"{label} change vs {prior} (points)",
                      now.value - before.value, "percent", now,
                      f"{key} - {key}[{prior}]", [now, before],
                      "Difference in percentage points.")


def build_financials(company: Company, payload: dict) -> Financials:
    gaap = payload.get("facts", {}).get("us-gaap")
    if not gaap:
        raise UnsupportedCompany(
            f"{company.name} does not report under US GAAP, which THESIS requires.")

    points = {m.key: _periods(gaap, m) for m in METRICS}
    labels = _fiscal_years(gaap)
    basis = split_basis_date(gaap)
    warnings: list[str] = []
    if basis:
        warnings.append(
            "A stock split was detected. Per-share values filed before "
            f"{basis.isoformat()} are omitted so bases are not mixed.")
        for m in METRICS:
            if m.per_share:
                points[m.key] = [p for p in points[m.key] if p.filed >= basis]

    def annual(p: _Point, m: Metric) -> bool:
        return p.form in ANNUAL_FORMS | INTERIM_FORMS and (m.instant or 340 <= p.days <= 380)

    year_ends = sorted({p.end for p in points["revenue"]
                        if annual(p, BY_KEY["revenue"])
                        and (p.form in ANNUAL_FORMS or p.end in labels)})[-YEARS:]
    if not year_ends:
        raise UnsupportedCompany(f"No annual revenue found in 10-K filings for {company.name}.")

    b = _Builder(company.cik)
    annual_labels = [f"FY{_label_year(end, labels)}" for end in year_ends]
    for end, period in zip(year_ends, annual_labels, strict=True):
        for m in METRICS:
            matches = [p for p in points[m.key] if p.end == end and annual(p, m)]
            if matches:
                b.reported(m, max(matches, key=lambda p: p.filed), period)
        _derive_period(b, period)
        _derive_balance(b, period)
    for prior, period in zip(annual_labels, annual_labels[1:], strict=False):
        _derive_change(b, period, prior)

    interim = _add_interim(b, points, year_ends[-1], labels)

    latest = annual_labels[-1]
    optional = {"short_term_borrowings"}
    missing = [m.label for m in METRICS if m.key not in optional
               and b.get(m.key, latest) is None and b.get(m.key, interim or latest) is None]
    age = (date.today() - year_ends[-1]).days
    if age > 500:
        warnings.append(f"The latest annual data ended {year_ends[-1]}; it may be stale.")
    return Financials(company=company, facts=b.facts, annual_periods=annual_labels,
                      interim_period=interim, missing=missing, warnings=warnings)


def _add_interim(b: _Builder, points: dict[str, list[_Point]], last_year_end: date,
                 labels: dict[date, int]) -> str:
    """Latest quarter (and year to date) after the last 10-K, against the year before."""
    quarters = [p for p in points["revenue"] if 75 <= p.days <= 105 and p.end > last_year_end]
    if not quarters:
        return ""
    end = max(p.end for p in quarters)
    number = max(1, min(3, round((end - last_year_end).days / 91.3)))
    year = _label_year(last_year_end, labels) + 1

    def year_ago(p: _Point) -> bool:
        return 350 <= (end - p.end).days <= 380

    spans = [(f"Q{number} FY{year}", f"Q{number} FY{year - 1}", 75, 105)]
    if number > 1:
        months = number * 3
        spans.append((f"{months}M FY{year}", f"{months}M FY{year - 1}",
                      months * 30 - 20, months * 30 + 20))

    for period, prior, low, high in spans:
        for m in METRICS:
            if m.instant:
                continue
            for label, keep in ((prior, year_ago), (period, lambda p: p.end == end)):
                matches = [p for p in points[m.key] if low <= p.days <= high and keep(p)]
                if matches:
                    b.reported(m, max(matches, key=lambda p: p.filed), label)
        _derive_period(b, prior)
        _derive_period(b, period)
        _derive_change(b, period, prior)

    stamp = f"at {end.isoformat()}"
    for m in METRICS:
        if m.instant:
            matches = [p for p in points[m.key] if p.end == end]
            if matches:
                b.reported(m, max(matches, key=lambda p: p.filed), stamp)
    _derive_balance(b, stamp)
    return spans[0][0]


def check_supported(ticker: str, cik: int, submissions: dict) -> Company:
    sic = str(submissions.get("sic") or "")
    name = submissions.get("name", ticker)
    if sic.startswith("6"):
        raise UnsupportedCompany(
            f"{name} is a financial or real-estate company (SIC {sic}). "
            "Its statements need different measures, which THESIS does not support yet.")
    forms = set(submissions.get("filings", {}).get("recent", {}).get("form", []))
    if "10-K" not in forms:
        raise UnsupportedCompany(f"{name} has no recent 10-K filing (foreign filers are not "
                                 "supported yet).")
    exchanges = submissions.get("exchanges") or [""]
    return Company(ticker=ticker.upper(), cik=cik, name=name, sic=sic,
                   industry=submissions.get("sicDescription", ""), exchange=exchanges[0] or "",
                   fiscal_year_end=submissions.get("fiscalYearEnd") or "")


def load_financials(client: SecClient, ticker: str) -> Financials:
    cik, _ = client.lookup(ticker)
    company = check_supported(ticker, cik, client.submissions(cik))
    return build_financials(company, client.company_facts(cik))
