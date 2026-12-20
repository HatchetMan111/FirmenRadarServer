from __future__ import annotations

import pytest

from firmenradar import finance


def test_parse_number_variants():
    assert finance.parse_number("1.234,56") == 1234.56
    assert finance.parse_number("1,234.56") == 1234.56
    assert finance.parse_number("12,5") == 12.5
    assert finance.parse_number("12,5 %") == 12.5
    assert finance.parse_number(" 1 234 567 ") == 1234567.0
    assert finance.parse_number("(500)") == -500.0
    assert finance.parse_number("") is None
    assert finance.parse_number("-") is None
    assert finance.parse_number(None) is None
    assert finance.parse_number("abc") is None
    assert finance.parse_number(42) == 42.0
    assert finance.parse_number(float("nan")) is None


def test_normalize_statement_validates_year_and_fields():
    item = finance.normalize_statement(
        {
            "year": "2024",
            "revenue": "12.500.000,50",
            "net_income": "610000",
            "equity": 4_200_000,
            "total_assets": 9_800_000,
            "employees": "84",
            "notes": "  Test  ",
        }
    )
    assert item["year"] == 2024
    assert item["revenue"] == 12500000.5
    assert item["employees"] == 84
    assert item["notes"] == "Test"
    assert item["ebit"] is None

    with pytest.raises(finance.FinanceImportError):
        finance.normalize_statement({"year": "abc"})
    with pytest.raises(finance.FinanceImportError):
        finance.normalize_statement({"year": 2024, "employees": -3})


def test_parse_csv_german_headers_and_semicolon():
    csv_text = (
        "jahr;umsatz;ebit;jahresüberschuss;eigenkapital;bilanzsumme;umlaufvermögen;"
        "kurzfristige verbindlichkeiten;kasse;mitarbeiter;quelle;notiz\n"
        "2023;10.000.000,00;500.000,00;300.000,00;2.000.000,00;8.000.000,00;4.000.000,00;3.000.000,00;800.000,00;40;JA 2023;ok\n"
        "\n"
        "2024;11.500.000;800.000;500.000;2.400.000;8.800.000;4.600.000;3.300.000;1.100.000;45;JA 2024;\n"
    )
    items = finance.parse_csv(csv_text)
    assert [i["year"] for i in items] == [2023, 2024]
    assert items[0]["revenue"] == 10_000_000.0
    assert items[0]["current_liabilities"] == 3_000_000.0
    assert items[1]["employees"] == 45
    assert items[1]["source"] == "JA 2024"


def test_parse_csv_english_headers_and_comma():
    csv_text = (
        "year,revenue,ebit,net_income,equity,total_assets,current_assets,current_liabilities,cash,employees,source\n"
        "2024,5000000,750000,500000,1500000,4000000,2500000,1800000,700000,30,Test\n"
    )
    items = finance.parse_csv(csv_text)
    assert len(items) == 1
    assert items[0]["year"] == 2024
    assert items[0]["revenue"] == 5_000_000.0
    assert items[0]["employees"] == 30


def test_parse_csv_errors():
    with pytest.raises(finance.FinanceImportError):
        finance.parse_csv("")
    with pytest.raises(finance.FinanceImportError):
        finance.parse_csv("umsatz;gewinn\n100;10\n")
    with pytest.raises(finance.FinanceImportError):
        finance.parse_csv("jahr;umsatz\nabc;100\n")


def test_parse_json_variants():
    items = finance.parse_json({"items": [{"year": 2024, "revenue": 1000, "net_income": 100}]})
    assert items[0]["year"] == 2024
    assert items[0]["revenue"] == 1000.0
    single = finance.parse_json('{"year": 2023, "revenue": "2.000,00"}')
    assert single[0]["revenue"] == 2000.0
    with pytest.raises(finance.FinanceImportError):
        finance.parse_json("kein json")
    with pytest.raises(finance.FinanceImportError):
        finance.parse_json("[]")


def test_statement_metrics_and_growth():
    prev = finance.normalize_statement(
        {"year": 2023, "revenue": 1000, "ebit": 100, "net_income": 70, "equity": 300, "total_assets": 1000,
         "current_assets": 400, "current_liabilities": 300, "cash": 100, "employees": 10}
    )
    cur = finance.normalize_statement(
        {"year": 2024, "revenue": 1200, "ebit": 150, "net_income": 100, "equity": 380, "total_assets": 1100,
         "current_assets": 500, "current_liabilities": 320, "cash": 130, "employees": 12}
    )
    metrics = finance.statement_metrics(cur, prev)
    assert metrics["equity_ratio"] == pytest.approx(34.55, abs=0.01)
    assert metrics["debt_ratio"] == pytest.approx(65.45, abs=0.01)
    assert metrics["ebit_margin"] == pytest.approx(12.5)
    assert metrics["net_margin"] == pytest.approx(8.33, abs=0.01)
    assert metrics["margin"] == pytest.approx(12.5)
    assert metrics["margin_basis"] == "EBIT"
    assert metrics["current_ratio"] == pytest.approx(1.56, abs=0.01)
    assert metrics["cash_ratio"] == pytest.approx(0.41, abs=0.01)
    assert metrics["roe"] == pytest.approx(26.32, abs=0.01)
    assert metrics["revenue_growth"] == pytest.approx(20.0)
    assert metrics["net_income_growth"] == pytest.approx(42.86, abs=0.01)
    assert metrics["employee_growth"] == pytest.approx(20.0)
    assert metrics["revenue_per_employee"] == pytest.approx(100.0)


def test_statement_metrics_fallback_net_margin_and_missing():
    stmt = finance.normalize_statement({"year": 2024, "revenue": 1000, "net_income": 50})
    metrics = finance.statement_metrics(stmt)
    assert metrics["margin"] == 5.0
    assert metrics["margin_basis"] == "Jahresüberschuss"
    assert metrics["equity_ratio"] is None
    assert metrics["ebit_margin"] is None
    assert metrics["current_ratio"] is None


def test_quadrant_classification_all_four():
    assert finance.classify_quadrant(40, 10)["key"] == "favorites"
    assert finance.classify_quadrant(10, 10)["key"] == "profit_pearls"
    assert finance.classify_quadrant(40, 1)["key"] == "substance"
    assert finance.classify_quadrant(10, 1)["key"] == "critical"
    assert finance.classify_quadrant(None, 10) is None
    assert finance.classify_quadrant(30, 5)["key"] == "favorites"


def test_risk_flags_and_score():
    stmt = finance.normalize_statement(
        {"year": 2024, "revenue": 1000, "ebit": -200, "net_income": -250, "equity": -100,
         "total_assets": 800, "current_assets": 200, "current_liabilities": 300}
    )
    prev = finance.normalize_statement({"year": 2023, "net_income": -50, "revenue": 1200})
    metrics = finance.statement_metrics(stmt, prev)
    flags = finance.risk_flags(stmt, metrics, prev)
    codes = {f["code"] for f in flags}
    assert {"negative_equity", "losses_repeated", "deep_negative_margin", "low_liquidity", "sharp_revenue_decline"} <= codes
    score, level = finance.risk_score(flags)
    assert score == 100
    assert level == "high"

    clean = finance.normalize_statement(
        {"year": 2024, "revenue": 1000, "ebit": 120, "net_income": 80, "equity": 500, "total_assets": 1000,
         "current_assets": 500, "current_liabilities": 300}
    )
    clean_metrics = finance.statement_metrics(clean)
    clean_flags = finance.risk_flags(clean, clean_metrics)
    assert clean_flags[0]["code"] == "no_flags"
    score, level = finance.risk_score(clean_flags)
    assert level == "low" and score == 0


def test_build_financials_series():
    stmts = [
        finance.normalize_statement({"year": 2024, "revenue": 1100, "ebit": 110, "net_income": 80, "equity": 400, "total_assets": 1000}),
        finance.normalize_statement({"year": 2023, "revenue": 1000, "ebit": 90, "net_income": 60, "equity": 350, "total_assets": 950, "employees": 10}),
    ]
    result = finance.build_financials(stmts)
    assert result["available_years"] == [2023, 2024]
    assert result["latest"]["year"] == 2024
    assert result["latest"]["metrics"]["revenue_growth"] == pytest.approx(10.0)
    assert result["quadrant"]["key"] in ("favorites", "profit_pearls", "substance", "critical")
    assert result["risk"]["level"] in ("low", "medium", "high")
    assert result["employee_insight"] is None  # 2024 hat keine Mitarbeiterzahl


def test_build_financials_empty():
    result = finance.build_financials([])
    assert result["latest"] is None
    assert result["quadrant"] is None
    assert result["risk"]["level"] == "unknown"
    assert result["risk"]["score"] == 0


def test_csv_template_parses():
    items = finance.parse_csv(finance.csv_template())
    assert len(items) == 1
    assert items[0]["year"] == 2024
