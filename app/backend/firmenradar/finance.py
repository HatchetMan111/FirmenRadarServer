"""Finanzkennzahlen, Bilanzimport (CSV/JSON), Quadranten-Matrix und Risiko-Flags.

Das Registerportal liefert keine Bilanzen. Finanzdaten werden daher lokal gepflegt
(manuell, CSV/JSON-Import oder Demo-Daten). Alle Kennzahlen werden ausschließlich
aus den erfassten Rohwerten berechnet – fehlende Werte führen zu None, nie zu
geschätzten Zahlen.
"""
from __future__ import annotations

import csv
import io
import json
import re
import unicodedata
from typing import Any

EQUITY_THRESHOLD = 30.0   # % Eigenkapitalquote
MARGIN_THRESHOLD = 5.0    # % EBIT-Marge (Fallback: Netto-Marge)

NUMERIC_FIELDS = (
    "revenue",
    "ebit",
    "ebitda",
    "net_income",
    "equity",
    "total_assets",
    "current_assets",
    "current_liabilities",
    "cash",
    "receivables",
    "inventory",
)
INTEGER_FIELDS = ("year", "employees")
TEXT_FIELDS = ("source", "source_url", "notes")

FIELD_LABELS = {
    "revenue": "Umsatzerlöse",
    "ebit": "EBIT",
    "ebitda": "EBITDA",
    "net_income": "Jahresüberschuss",
    "equity": "Eigenkapital",
    "total_assets": "Bilanzsumme",
    "current_assets": "Umlaufvermögen",
    "current_liabilities": "Kurzfristige Verbindlichkeiten",
    "cash": "Kasse/Bank",
    "receivables": "Forderungen",
    "inventory": "Vorräte",
    "employees": "Mitarbeiter",
}


class FinanceImportError(ValueError):
    pass


def _norm_key(value: str) -> str:
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    return re.sub(r"[^a-z0-9]+", "", text.lower())


_ALIAS_SOURCE: dict[str, list[str]] = {
    "year": ["jahr", "year", "geschaeftsjahr", "berichtsjahr", "gj"],
    "revenue": ["umsatz", "umsatzerloese", "umsatzerlöse", "revenue", "nettoerloese", "erlöse"],
    "ebit": ["ebit", "operativesergebnis", "operatingprofit", "operatingincome"],
    "ebitda": ["ebitda"],
    "net_income": ["jahresueberschuss", "jahresüberschuss", "jahresergebnis", "netincome", "gewinn", "jahresfehlbetrag"],
    "equity": ["eigenkapital", "equity"],
    "total_assets": ["bilanzsumme", "totalassets", "aktiva", "passiva"],
    "current_assets": ["umlaufvermoegen", "umlaufvermögen", "currentassets"],
    "current_liabilities": ["kurzfristigeverbindlichkeiten", "currentliabilities", "kurzfristigesfremdkapital"],
    "cash": ["kasse", "kassenbestand", "kassebank", "cash", "liqudemittel", "liquide mittel", "liquideittel"],
    "receivables": ["forderungen", "receivables", "forderungsluL"],
    "inventory": ["vorraete", "vorräte", "inventory"],
    "employees": ["mitarbeiter", "mitarbeiterinnen", "employees", "beschaeftigte", "beschäftigte", "headcount"],
    "source": ["quelle", "source", "datenquelle"],
    "source_url": ["quelleurl", "sourceurl", "url", "link"],
    "notes": ["notiz", "notes", "hinweis", "kommentar"],
}
_ALIASES: dict[str, str] = {}
for _target, _names in _ALIAS_SOURCE.items():
    for _name in _names:
        _ALIASES[_norm_key(_name)] = _target


def parse_number(value: Any) -> float | None:
    """Parst Zahlen aus JSON oder deutschem/englischem CSV ('1.234,56', '1,234.56', '12,5')."""
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return number if number == number else None  # NaN abfangen
    text = str(value).strip().replace("\u00a0", " ").replace("€", "").replace("%", "").replace("EUR", "").replace("eur", "")
    text = text.replace("'", "").replace(" ", "")
    if not text or text in ("-", "–", "—", "n/a", "N/A"):
        return None
    negative = text.startswith("(") and text.endswith(")")
    if negative:
        text = text[1:-1]
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        if text.count(",") == 1:
            text = text.replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "." in text:
        # deutsche Tausendertrennung ohne Dezimalteil, z. B. "2.500.000" oder "100.000"
        if text.count(".") > 1:
            text = text.replace(".", "")
        else:
            int_part, frac_part = text.split(".", 1)
            if len(frac_part) == 3 and 1 <= len(int_part) <= 3 and int_part.isdigit():
                text = int_part + frac_part
    try:
        number = float(text)
    except ValueError:
        return None
    if negative:
        number = -number
    return number if number == number else None


def parse_int(value: Any) -> int | None:
    number = parse_number(value)
    if number is None:
        return None
    return int(round(number))


def normalize_statement(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise FinanceImportError("Jahresabschluss muss ein Objekt sein.")
    year = parse_int(payload.get("year"))
    if year is None or not 1800 <= year <= 2200:
        raise FinanceImportError(f"Ungültiges Geschäftsjahr: {payload.get('year')!r}")
    item: dict[str, Any] = {"year": year}
    for field in NUMERIC_FIELDS:
        item[field] = parse_number(payload.get(field))
    item["employees"] = parse_int(payload.get("employees"))
    if item["employees"] is not None and item["employees"] < 0:
        raise FinanceImportError("Mitarbeiterzahl darf nicht negativ sein.")
    for field in TEXT_FIELDS:
        raw = payload.get(field)
        item[field] = (str(raw).strip()[:500] if raw is not None else "")
    return item


def parse_csv(text: str) -> list[dict[str, Any]]:
    if not text or not text.strip():
        raise FinanceImportError("CSV ist leer.")
    text = text.replace("\ufeff", "").strip()
    lines = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]
    if len(lines) < 2:
        raise FinanceImportError("CSV benötigt eine Kopfzeile und mindestens eine Datenzeile.")
    header_line = lines[0]
    counts = {delim: header_line.count(delim) for delim in (";", "\t", ",")}
    delimiter = max(counts, key=counts.get) if max(counts.values()) > 0 else ";"
    reader = csv.DictReader(io.StringIO("\n".join(lines)), delimiter=delimiter)
    if not reader.fieldnames:
        raise FinanceImportError("CSV-Kopfzeile nicht erkannt.")
    mapping: dict[str, str] = {}
    for raw_name in reader.fieldnames:
        key = _ALIASES.get(_norm_key(raw_name or ""))
        if key and key not in mapping:
            mapping[raw_name] = key
    if "year" not in mapping.values():
        raise FinanceImportError("CSV-Kopfzeile braucht eine Spalte 'jahr' bzw. 'year'.")
    items: list[dict[str, Any]] = []
    for idx, row in enumerate(reader, start=2):
        if not any((v or "").strip() for v in row.values()):
            continue
        payload: dict[str, Any] = {}
        for raw_name, value in row.items():
            target = mapping.get(raw_name)
            if target:
                payload[target] = value
        if not (payload.get("year") or "").strip():
            continue
        try:
            items.append(normalize_statement(payload))
        except FinanceImportError as exc:
            raise FinanceImportError(f"Zeile {idx}: {exc}") from exc
    if not items:
        raise FinanceImportError("Keine gültigen Jahresabschlüsse in der CSV gefunden.")
    return items


def parse_json(text_or_obj: Any) -> list[dict[str, Any]]:
    data = text_or_obj
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError as exc:
            raise FinanceImportError("Ungültiges JSON.") from exc
    if isinstance(data, dict) and "items" in data:
        data = data["items"]
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        raise FinanceImportError("JSON muss eine Liste von Jahresabschlüssen sein.")
    items = []
    for idx, payload in enumerate(data, start=1):
        try:
            items.append(normalize_statement(payload))
        except FinanceImportError as exc:
            raise FinanceImportError(f"Eintrag {idx}: {exc}") from exc
    if not items:
        raise FinanceImportError("Keine gültigen Jahresabschlüsse im JSON gefunden.")
    return items


def _pct(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return round(numerator / denominator * 100.0, 2)


def _ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return round(numerator / denominator, 2)


def _growth(current: float | None, previous: float | None) -> float | None:
    if current is None or previous is None or previous == 0:
        return None
    return round((current - previous) / abs(previous) * 100.0, 2)


def statement_metrics(stmt: dict[str, Any], previous: dict[str, Any] | None = None) -> dict[str, Any]:
    revenue = stmt.get("revenue")
    ebit = stmt.get("ebit")
    net_income = stmt.get("net_income")
    equity = stmt.get("equity")
    total_assets = stmt.get("total_assets")
    profit = ebit if ebit is not None else net_income
    margin_basis = "EBIT" if ebit is not None else ("Jahresüberschuss" if net_income is not None else None)
    metrics: dict[str, Any] = {
        "equity_ratio": _pct(equity, total_assets),
        "debt_ratio": None,
        "ebit_margin": _pct(ebit, revenue),
        "net_margin": _pct(net_income, revenue),
        "margin": _pct(profit, revenue),
        "margin_basis": margin_basis,
        "current_ratio": _ratio(stmt.get("current_assets"), stmt.get("current_liabilities")),
        "cash_ratio": _ratio(stmt.get("cash"), stmt.get("current_liabilities")),
        "roe": _pct(net_income, equity) if (equity is not None and equity > 0) else None,
        "revenue_per_employee": round(revenue / stmt["employees"], 2) if (revenue is not None and stmt.get("employees")) else None,
        "revenue_growth": None,
        "net_income_growth": None,
        "employee_growth": None,
    }
    if equity is not None and total_assets is not None:
        metrics["debt_ratio"] = round((total_assets - equity) / total_assets * 100.0, 2) if total_assets != 0 else None
    if previous:
        metrics["revenue_growth"] = _growth(revenue, previous.get("revenue"))
        metrics["net_income_growth"] = _growth(net_income, previous.get("net_income"))
        metrics["employee_growth"] = _growth(
            float(stmt["employees"]) if stmt.get("employees") is not None else None,
            float(previous["employees"]) if previous.get("employees") is not None else None,
        )
    return metrics


def classify_quadrant(equity_ratio: float | None, margin: float | None) -> dict[str, Any] | None:
    if equity_ratio is None or margin is None:
        return None
    strong_equity = equity_ratio >= EQUITY_THRESHOLD
    strong_margin = margin >= MARGIN_THRESHOLD
    if strong_equity and strong_margin:
        key, label, tone, desc = (
            "favorites",
            "Solide Favoriten",
            "green",
            "Hohe Eigenkapitalquote und überdurchschnittliche Marge – finanzielle Stabilität und Ertragskraft im Einklang.",
        )
    elif not strong_equity and strong_margin:
        key, label, tone, desc = (
            "profit_pearls",
            "Ertragsperlen",
            "blue",
            "Gute Marge, aber dünne Eigenkapitaldecke – Wachstum ist stärker auf externe Finanzierung angewiesen.",
        )
    elif strong_equity and not strong_margin:
        key, label, tone, desc = (
            "substance",
            "Substanzstark",
            "violet",
            "Solide Kapitalausstattung, aber schwache Marge – Ertragskraft prüfen (Kosten, Auslastung, Sondereffekte).",
        )
    else:
        key, label, tone, desc = (
            "critical",
            "Kritisch prüfen",
            "red",
            "Niedrige Eigenkapitalquote und schwache Marge – erhöhtes Risiko, Ursachen und Sanierungsfähigkeit beleuchten.",
        )
    return {
        "key": key,
        "label": label,
        "tone": tone,
        "description": desc,
        "equity_ratio": equity_ratio,
        "margin": margin,
        "equity_threshold": EQUITY_THRESHOLD,
        "margin_threshold": MARGIN_THRESHOLD,
    }


def risk_flags(stmt: dict[str, Any], metrics: dict[str, Any], previous: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    flags: list[dict[str, Any]] = []

    def add(code: str, severity: str, label: str, detail: str) -> None:
        flags.append({"code": code, "severity": severity, "label": label, "detail": detail})

    equity = stmt.get("equity")
    net_income = stmt.get("net_income")
    equity_ratio = metrics.get("equity_ratio")
    margin = metrics.get("margin")
    current_ratio = metrics.get("current_ratio")
    revenue_growth = metrics.get("revenue_growth")

    if equity is not None and equity < 0:
        add("negative_equity", "critical", "Negative Eigenkapital", "Die bilanzielle Überschuldung ist erreicht (Eigenkapital < 0).")
    elif equity_ratio is not None:
        if equity_ratio < 15:
            add("low_equity", "warning", "Sehr dünne Eigenkapitalquote", f"Eigenkapitalquote nur {equity_ratio:.1f} % (Richtwert ≥ {EQUITY_THRESHOLD:.0f} %).")
        elif equity_ratio < EQUITY_THRESHOLD:
            add("moderate_equity", "info", "Eigenkapital unter Richtwert", f"Eigenkapitalquote {equity_ratio:.1f} % (Richtwert ≥ {EQUITY_THRESHOLD:.0f} %).")

    if net_income is not None and net_income < 0:
        if previous and previous.get("net_income") is not None and previous["net_income"] < 0:
            add("losses_repeated", "critical", "Verluste in Folgejahren", "Jahresüberschuss ist im aktuellen und im Vorjahr negativ.")
        else:
            add("loss", "warning", "Jahresfehlbetrag", "Das Unternehmen weist im aktuellen Geschäftsjahr einen Verlust aus.")
    if margin is not None:
        if margin < -10:
            add("deep_negative_margin", "critical", "Deutlich negative Marge", f"{metrics.get('margin_basis') or 'Marge'} {margin:.1f} %.")
        elif margin < 0:
            add("negative_margin", "warning", "Negative Marge", f"{metrics.get('margin_basis') or 'Marge'} {margin:.1f} %.")
        elif margin < MARGIN_THRESHOLD:
            add("thin_margin", "info", "Knappe Marge", f"{metrics.get('margin_basis') or 'Marge'} {margin:.1f} % (Richtwert ≥ {MARGIN_THRESHOLD:.0f} %).")

    if current_ratio is not None:
        if current_ratio < 0.8:
            add("low_liquidity", "critical", "Angespannte Liquidität", f"Current Ratio {current_ratio:.2f} (< 0,8).")
        elif current_ratio < 1.0:
            add("tight_liquidity", "warning", "Geringe Liquiditätsdeckung", f"Current Ratio {current_ratio:.2f} (< 1,0).")
        elif current_ratio < 1.2:
            add("moderate_liquidity", "info", "Knappe Liquiditätsdeckung", f"Current Ratio {current_ratio:.2f} (Richtwert ≥ 1,2).")

    if revenue_growth is not None:
        if revenue_growth < -15:
            add("sharp_revenue_decline", "warning", "Deutlicher Umsatzrückgang", f"Umsatz {revenue_growth:.1f} % gegenüber Vorjahr.")
        elif revenue_growth < -5:
            add("revenue_decline", "info", "Umsatzrückgang", f"Umsatz {revenue_growth:.1f} % gegenüber Vorjahr.")
    if not flags:
        add("no_flags", "positive", "Keine rechnerischen Warnsignale", "Alle aus den vorhandenen Daten Ableitbaren Kennzahlen liegen im unauffälligen Bereich.")
    return flags


_RISK_WEIGHTS = {
    "negative_equity": 40,
    "low_equity": 20,
    "moderate_equity": 8,
    "losses_repeated": 35,
    "loss": 15,
    "deep_negative_margin": 25,
    "negative_margin": 15,
    "thin_margin": 5,
    "low_liquidity": 20,
    "tight_liquidity": 12,
    "moderate_liquidity": 5,
    "sharp_revenue_decline": 15,
    "revenue_decline": 6,
    "no_flags": 0,
}


def risk_score(flags: list[dict[str, Any]]) -> tuple[int, str]:
    score = min(100, sum(_RISK_WEIGHTS.get(f["code"], 0) for f in flags))
    if score >= 50:
        level = "high"
    elif score >= 20:
        level = "medium"
    else:
        level = "low"
    return score, level


def build_financials(statements: list[dict[str, Any]]) -> dict[str, Any]:
    """Reichert Jahresabschlüsse um Kennzahlen an und berechnet Quadrant + Risiko."""
    ordered = sorted(statements, key=lambda s: int(s.get("year") or 0))
    enriched: list[dict[str, Any]] = []
    previous: dict[str, Any] | None = None
    for stmt in ordered:
        metrics = statement_metrics(stmt, previous)
        item = dict(stmt)
        item["metrics"] = metrics
        enriched.append(item)
        previous = stmt
    latest = enriched[-1] if enriched else None
    quadrant = None
    flags: list[dict[str, Any]] = []
    score = 0
    level = "unknown"
    if latest:
        quadrant = classify_quadrant(latest["metrics"].get("equity_ratio"), latest["metrics"].get("margin"))
        prev_stmt = enriched[-2] if len(enriched) >= 2 else None
        flags = risk_flags(latest, latest["metrics"], prev_stmt)
        score, level = risk_score(flags)
    employee_insight = None
    if latest and latest.get("employees") is not None:
        employee_insight = {
            "latest": latest["employees"],
            "year": latest["year"],
            "growth": latest["metrics"].get("employee_growth"),
            "revenue_per_employee": latest["metrics"].get("revenue_per_employee"),
        }
    return {
        "statements": enriched,
        "latest": latest,
        "quadrant": quadrant,
        "risk": {"score": score, "level": level, "flags": flags},
        "employee_insight": employee_insight,
        "available_years": [s["year"] for s in enriched],
    }


def csv_template() -> str:
    return (
        "jahr;umsatz;ebit;jahresueberschuss;eigenkapital;bilanzsumme;umlaufvermoegen;"
        "kurzfristige_verbindlichkeiten;kasse;mitarbeiter;quelle;quelle_url;notiz\n"
        "2024;12500000;950000;610000;4200000;9800000;5600000;3100000;1400000;84;"
        "Jahresabschluss 2024;https://www.bundesanzeiger.de/;Beispielzeile\n"
    )
