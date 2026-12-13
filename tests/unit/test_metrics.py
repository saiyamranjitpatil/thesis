import pytest

from tests.factories import COMPANY, instant, payload, row, year
from thesis.data.metrics import UnsupportedCompany, build_financials, check_supported


def test_growth_and_margins_are_calculated_from_sourced_facts():
    f = build_financials(COMPANY, payload(
        Revenues=[year(2024, 100), year(2025, 150)],
        CostOfRevenue=[year(2024, 40), year(2025, 75)]))
    assert f.get("revenue_growth", "FY2025").value == pytest.approx(50)
    assert f.get("gross_margin", "FY2025").value == pytest.approx(50)
    assert f.get("gross_margin_change", "FY2025").value == pytest.approx(-10)
    growth = f.get("revenue_growth", "FY2025")
    assert [f.by_id(i).metric for i in growth.inputs] == ["revenue", "revenue"]
    assert growth.sources and growth.formula


def test_tag_change_between_years_is_followed():
    f = build_financials(COMPANY, payload(
        RevenueFromContractWithCustomerExcludingAssessedTax=[year(2024, 100)],
        Revenues=[year(2025, 120)]))
    assert [x.value for x in f.series("revenue")] == [100, 120]


def test_restated_value_wins_and_is_noted():
    f = build_financials(COMPANY, payload(Revenues=[
        year(2024, 100), year(2024, 90, filed="2026-02-15", accn="0000-2025", fy=2025),
        year(2025, 120)]))
    fact = f.get("revenue", "FY2024")
    assert fact.value == 90 and "100.00" in fact.note


def test_missing_values_are_never_zero():
    f = build_financials(COMPANY, payload(Revenues=[year(2025, 100)]))
    assert f.get("inventory", "FY2025") is None
    assert f.get("free_cash_flow", "FY2025") is None
    assert "Inventory" in f.missing


def test_no_growth_from_a_loss():
    f = build_financials(COMPANY, payload(
        Revenues=[year(2024, 10), year(2025, 10)], NetIncomeLoss=[year(2024, -5), year(2025, 5)]))
    assert f.get("net_income_growth", "FY2025") is None


def test_stock_split_drops_old_per_share_values():
    shares = [year(2022, 100), year(2023, 100),
              year(2023, 1000, filed="2025-02-15", accn="0000-2024", fy=2024),
              year(2024, 1000)]
    f = build_financials(COMPANY, payload(
        Revenues=[year(2022, 1), year(2023, 1), year(2024, 1)],
        WeightedAverageNumberOfDilutedSharesOutstanding=shares,
        EarningsPerShareDiluted=[year(2022, 10.0), year(2023, 12.0),
                                 year(2023, 1.2, filed="2025-02-15", accn="0000-2024", fy=2024),
                                 year(2024, 2.0)]))
    assert f.get("eps_diluted", "FY2022") is None
    assert f.get("eps_diluted", "FY2023").value == 1.2
    assert any("split" in w for w in f.warnings)


def test_total_debt_includes_short_term_borrowings_once():
    base = dict(Revenues=[year(2025, 100)], LongTermDebtNoncurrent=[instant(2025, 50)],
                ShortTermBorrowings=[instant(2025, 10)])
    separate = build_financials(COMPANY, payload(**base, LongTermDebtCurrent=[instant(2025, 5)]))
    assert separate.get("total_debt", "FY2025").value == 65
    combined = build_financials(COMPANY, payload(**base, DebtCurrent=[instant(2025, 15)]))
    assert combined.get("total_debt", "FY2025").value == 65


def test_interim_quarter_is_compared_with_the_same_quarter_a_year_earlier():
    q = lambda y, v: row(f"{y}-01-01", f"{y}-03-31", v, f"{y}-05-01", f"q-{y}",  # noqa: E731
                         form="10-Q", fp="Q1")
    f = build_financials(COMPANY, payload(Revenues=[year(2025, 100), q(2025, 20), q(2026, 30)]))
    assert f.interim_period == "Q1 FY2026"
    assert f.get("revenue_growth", "Q1 FY2026").value == pytest.approx(50)


@pytest.mark.parametrize("sic,forms", [("6021", ["10-K"]), ("3674", ["20-F"])])
def test_unsupported_companies_are_refused(sic, forms):
    with pytest.raises(UnsupportedCompany):
        check_supported("X", 1, {"sic": sic, "filings": {"recent": {"form": forms}}})


def test_non_us_gaap_is_refused():
    with pytest.raises(UnsupportedCompany):
        build_financials(COMPANY, {"facts": {"ifrs-full": {}}})
