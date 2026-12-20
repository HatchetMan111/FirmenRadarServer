"""Regelbasierte Intelligenz: Änderungskategorien, natürliche Sprachsuche, Lookalikes, Deep Dive."""
from __future__ import annotations

import json
import re
from typing import Any

from . import portal
from .finance import FIELD_LABELS as FIN_FIELD_LABELS, MARGIN_THRESHOLD, EQUITY_THRESHOLD

CHANGE_CATEGORY_LABELS = {
    "status": "Statusänderung",
    "management": "Management / Personalie",
    "capital": "Kapitalmaßnahme",
    "structure": "Struktur / Stammdaten",
    "publication": "Publikation / Dokumente",
    "general": "Änderung",
}

CHANGE_CATEGORIES = [
    {"value": k, "label": v} for k, v in CHANGE_CATEGORY_LABELS.items()
]


def classify_change(field: str, change_type: str = "", old_value: Any = None, new_value: Any = None) -> dict[str, Any]:
    """Ordnet eine Änderung einer Kategorie und Schweregrad zu (ohne externe Daten)."""
    text = f"{field} {change_type} {old_value or ''} {new_value or ''}".lower()
    field_l = (field or "").lower()
    if any(k in text for k in ("insolvenz", "löschung", "gelöscht", "auflösung", "aufgehoben", "liquidat")):
        category, severity = "status", "critical"
    elif field_l in ("status",) or any(k in text for k in ("status", "registerstatus")):
        category, severity = "status", "warning"
    elif any(k in text for k in ("kapital", "erhöhung", "erhoehung", "einlage", "aktien", "gesellschafter")):
        category, severity = "capital", "warning"
    elif any(k in text for k in ("geschäftsführer", "geschaeftsfuehrer", "vorstand", "prokurist", "management", "person", "aufsichtsrat", "vertretung")):
        category, severity = "management", "warning"
    elif field_l in ("documents",) or any(k in text for k in ("dokument", "jahresabschluss", "bekanntmachung", "publikation", "unterlagen")):
        category, severity = "publication", "info"
    elif field_l in ("history", "name", "seat", "state", "court", "register_number", "register_type", "legal_form"):
        category, severity = "structure", "info"
    else:
        category, severity = "general", "info"
    return {
        "category": category,
        "category_label": CHANGE_CATEGORY_LABELS.get(category, "Änderung"),
        "severity": severity,
    }


# ── Natürliche Sprachsuche ──────────────────────────────────────────────────

_STATE_ALIASES: list[tuple[str, str]] = [
    ("baden-württemberg", "Baden-Württemberg"),
    ("baden württemberg", "Baden-Württemberg"),
    ("bw", "Baden-Württemberg"),
    ("bayern", "Bayern"),
    ("berlin", "Berlin"),
    ("brandenburg", "Brandenburg"),
    ("bremen", "Bremen"),
    ("hamburg", "Hamburg"),
    ("hessen", "Hessen"),
    ("mecklenburg-vorpommern", "Mecklenburg-Vorpommern"),
    ("mecklenburg vorpommern", "Mecklenburg-Vorpommern"),
    ("mv", "Mecklenburg-Vorpommern"),
    ("niedersachsen", "Niedersachsen"),
    ("nordrhein-westfalen", "Nordrhein-Westfalen"),
    ("nordrhein westfalen", "Nordrhein-Westfalen"),
    ("nrw", "Nordrhein-Westfalen"),
    ("rheinland-pfalz", "Rheinland-Pfalz"),
    ("rheinland pfalz", "Rheinland-Pfalz"),
    ("rlp", "Rheinland-Pfalz"),
    ("saarland", "Saarland"),
    ("sachsen-anhalt", "Sachsen-Anhalt"),
    ("sachsen anhalt", "Sachsen-Anhalt"),
    ("sachsen", "Sachsen"),
    ("schleswig-holstein", "Schleswig-Holstein"),
    ("schleswig holstein", "Schleswig-Holstein"),
    ("thüringen", "Thüringen"),
    ("thueringen", "Thüringen"),
]
_LEGAL_FORM_ALIASES: list[tuple[str, str, str]] = [
    ("gesellschaft mit beschränkter haftung", "8", "GmbH"),
    ("gmbh & co. kg", "", "GmbH & Co. KG"),
    ("gmbh & co.kg", "", "GmbH & Co. KG"),
    ("unternehmergesellschaft", "", "UG"),
    ("gmbh", "8", "GmbH"),
    ("aktien-gesellschaft", "1", "AG"),
    ("aktiengesellschaft", "1", "AG"),
    ("ag", "1", "AG"),
    ("offene handelsgesellschaft", "12", "OHG"),
    ("ohg", "12", "OHG"),
    ("kommanditgesellschaft", "10", "KG"),
    ("kg", "10", "KG"),
    ("eingetragene genossenschaft", "2", "eG"),
    ("genossenschaft", "2", "eG"),
    ("eg", "2", "eG"),
    ("eingetragener verein", "3", "e.V."),
    ("verein", "3", "e.V."),
    ("e.v.", "3", "e.V."),
    ("ev", "3", "e.V."),
    ("europäische aktiengesellschaft", "6", "SE"),
    ("se", "6", "SE"),
    ("partnerschaftsgesellschaft", "56", "PartG"),
    ("partg", "56", "PartG"),
    ("partnerschaft", "56", "PartG"),
]


def parse_natural_query(text: str) -> dict[str, Any]:
    """Zerlegt eine deutsche Freitextsuche in Registerportal-Filter (deterministisch)."""
    original = re.sub(r"\s+", " ", (text or "").strip())
    if not original:
        return {"params": {"q": ""}, "explanation": [], "matched": {}}
    working = original
    lower = working.lower()
    matched: list[str] = []
    params: dict[str, Any] = {
        "q": "",
        "mode": "all",
        "similar": False,
        "include_deleted": False,
        "register_type": "",
        "state": "",
        "legal_form": "",
        "city": "",
    }

    if re.search(r"\b(exakt|genau|exakter\s+name|vollständiger\s+name|kompletter\s+name)\b", lower):
        params["mode"] = "exact"
        matched.append("Suchmodus: exakter Name")
    elif re.search(r"\b(mindestens\s+(ein|eins|einmal)|irgendein|oder\s+ähnlich|mindestens\s+ein\s+wort)\b", lower):
        params["mode"] = "min"
        matched.append("Suchmodus: mindestens ein Schlagwort")

    if re.search(r"\b(ähnlich|aehnlich|klingt\s+wie|phonetisch|klangähnlich)\b", lower):
        params["similar"] = True
        matched.append("Ähnlich lautende Schlagwörter")
        working = re.sub(r"\b(ähnlich|aehnlich|klingt\s+wie|phonetisch|klangähnlich)(\s+lautende\w*)?\b", " ", working, flags=re.I)

    if re.search(r"\b(auch\s+)?(gelöschte[nr]?|historisch\w*|ehemalig\w*)\b", lower):
        params["include_deleted"] = True
        matched.append("Auch gelöschte Unternehmen")
        working = re.sub(r"\b(auch\s+)?(gelöschte[nr]?|historisch\w*|ehemalig\w*)\b", " ", working, flags=re.I)
        working = re.sub(r"\b(unternehmen|firmen)\b", " ", working, flags=re.I)

    reg_match = re.search(r"\b(HRB|HRA|GnR|VR|PR|GsR)\b", original, flags=re.I)
    if reg_match:
        reg_type = {"hrb": "HRB", "hra": "HRA", "gnr": "GnR", "vr": "VR", "pr": "PR", "gsr": "GsR"}[reg_match.group(1).lower()]
        params["register_type"] = reg_type
        matched.append(f"Registerart: {reg_type}")
        working = re.sub(rf"\b{re.escape(reg_match.group(1))}\b", " ", working, flags=re.I)

    # Bundesland zuerst (längere Aliase zuerst), damit "Sachsen" nicht "Sachsen-Anhalt" frisst.
    for alias, state in sorted(_STATE_ALIASES, key=lambda x: -len(x[0])):
        pattern = r"(?<!\w)" + re.escape(alias) + r"(?!\w)"
        if re.search(pattern, working, flags=re.I):
            params["state"] = state
            matched.append(f"Bundesland: {state}")
            working = re.sub(pattern, " ", working, flags=re.I)
            break

    # Rechtsform nur bei explizitem Kontext oder gängigen Kürzeln (GmbH, AG, KG, e.V., eG, SE, OHG, PartG).
    for alias, code, label in sorted(_LEGAL_FORM_ALIASES, key=lambda x: -len(x[0])):
        pattern = r"(?<!\w)" + re.escape(alias) + r"(?!\w)"
        if re.search(pattern, working, flags=re.I):
            if code:
                params["legal_form"] = code
            matched.append(f"Rechtsform: {label}")
            working = re.sub(pattern, " ", working, flags=re.I)
            break

    # Ort: "in München", "aus Köln", "rund um Hamburg"
    city_match = re.search(r"\b(?:in|aus|rund\s+um)\s+([A-ZÄÖÜ][A-Za-zÄÖÜäöüß.-]+(?:\s+[A-ZÄÖÜ][A-Za-zÄÖÜäöüß.-]+)?)\b", working)
    if city_match:
        candidate = city_match.group(1).strip()
        if candidate.lower() not in {a for a, _ in _STATE_ALIASES} and candidate.lower() not in {
            "der", "dem", "den", "die", "das", "deutschland", "ganz", "allen", "bereich", "der", "logistik", "energie"
        }:
            params["city"] = candidate
            matched.append(f"Ort: {candidate}")
            working = working[: city_match.start()] + " " + working[city_match.end():]

    # Füllwörter und Suchabsicht entfernen
    clean = working
    clean = re.sub(
        r"\b(bitte|suche|finde|zeige|mir|alle|unternehmen|firmen|betriebe|firma|mit|ohne|und|oder|im|in|am|an|der|die|das|den|dem|des|von|vom|für|fuer|nach|zum|zur|bereich|branche|sowie|sowie|die\s+in)\b",
        " ",
        clean,
        flags=re.I,
    )
    clean = re.sub(r"\s+", " ", clean).strip(" ,.;:-")
    clean = re.sub(r"(firmen|unternehmen|betriebe|konzerne)$", "", clean, flags=re.I).strip(" ,.;:-")
    if not clean:
        clean = original
    params["q"] = clean[:200]
    if params["q"]:
        matched.append(f"Suchbegriff: {params['q']}")
    return {"params": params, "explanation": matched, "original": original}


# ── Lookalike-Suche ─────────────────────────────────────────────────────────

_GENERIC_TOKENS = {
    "gmbh", "mbh", "ag", "kg", "ohg", "eg", "ev", "se", "ug", "gbr", "ek", "partg", "co",
    "und", "the", "der", "die", "das", "deutsche", "deutscher", "deutschland", "holding",
    "beteiligungs", "beteiligung", "verwaltungs", "verwaltung", "unternehmens", "gruppe",
    "international", "global", "service", "services", "systeme", "system", "technik", "technologie",
    "solutions", "consulting", "management", "handels", "handel",
}


def name_tokens(name: str) -> list[str]:
    words = re.findall(r"[A-Za-zÄÖÜäöüß0-9]+", (name or "").lower())
    out: list[str] = []
    for word in words:
        w = word.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
        if len(w) < 2 or w in _GENERIC_TOKENS:
            continue
        if w not in out:
            out.append(w)
    return out


def lookalike_score(base: dict[str, Any], candidate: dict[str, Any]) -> tuple[float, list[str]]:
    reasons: list[str] = []
    score = 0.0
    base_tokens = set(name_tokens(base.get("name", "")))
    cand_tokens = set(name_tokens(candidate.get("name", "")))
    shared = sorted(base_tokens & cand_tokens)
    if shared:
        score += 4.0 * len(shared)
        reasons.append("ähnliche Namensbestandteile: " + ", ".join(shared))
    if base.get("legal_form") and base.get("legal_form") == candidate.get("legal_form"):
        score += 2.0
        reasons.append(f"gleiche Rechtsform: {base['legal_form']}")
    if base.get("register_type") and base.get("register_type") == candidate.get("register_type"):
        score += 1.5
        reasons.append(f"gleiche Registerart: {base['register_type']}")
    if base.get("state") and base.get("state") == candidate.get("state"):
        score += 1.5
        reasons.append(f"gleiches Bundesland: {base['state']}")
    if base.get("seat") and base.get("seat") == candidate.get("seat"):
        score += 3.0
        reasons.append(f"gleicher Sitz: {candidate['seat']}")
    elif base.get("court") and base.get("court") == candidate.get("court"):
        score += 1.0
        reasons.append(f"gleiches Registergericht: {candidate['court']}")
    if base.get("legal_form") and base.get("legal_form") != candidate.get("legal_form"):
        score -= 0.5
    if base.get("status") and candidate.get("status") and base["status"] != candidate["status"]:
        score -= 0.5
    return round(score, 2), reasons


def build_lookalike_search_params(base: dict[str, Any]) -> dict[str, Any]:
    tokens = name_tokens(base.get("name", ""))
    keyword = " ".join(tokens[:2]) if tokens else (base.get("name") or "").split(" ")[0]
    return {
        "q": keyword,
        "mode": "min" if len(tokens) > 1 else "all",
        "similar": False,
        "include_deleted": False,
        "register_type": base.get("register_type", ""),
        "state": base.get("state", ""),
        "court": "",
        "register_number": "",
        "legal_form": "",
        "plz": "",
        "city": "",
        "street": "",
        "page_size": 100,
    }


# ── Regelbasierter Deep Dive ────────────────────────────────────────────────

_SECTOR_KEYWORDS: list[tuple[str, str]] = [
    ("logistik", "Logistik & Transport"),
    ("spedition", "Logistik & Transport"),
    ("transport", "Logistik & Transport"),
    ("solar", "Energie & Erneuerbare"),
    ("energie", "Energie & Erneuerbare"),
    ("windpark", "Energie & Erneuerbare"),
    ("wind", "Energie & Erneuerbare"),
    ("immobilien", "Immobilien"),
    ("maschinenbau", "Maschinen- & Anlagenbau"),
    ("werkstoff", "Industrie & Werkstoffe"),
    ("werkzeug", "Industrie & Werkstoffe"),
    ("stahl", "Industrie & Werkstoffe"),
    ("metall", "Industrie & Werkstoffe"),
    ("software", "Software & IT"),
    ("digital", "Software & IT"),
    ("it", "Software & IT"),
    ("web", "Software & IT"),
    ("pflege", "Gesundheit & Pflege"),
    ("care", "Gesundheit & Pflege"),
    ("medizin", "Gesundheit & Pflege"),
    ("bau", "Bau & Handwerk"),
    ("handwerk", "Bau & Handwerk"),
    ("manufaktur", "Produktion & Manufaktur"),
    ("werk", "Produktion & Industrie"),
    ("werft", "Maritim & Produktion"),
    ("flugzeug", "Luftfahrt & Technik"),
    ("handwerk", "Handwerk"),
    ("wein", "Agrar & Lebensmittel"),
    ("agrar", "Agrar & Lebensmittel"),
    ("forst", "Agrar & Lebensmittel"),
    ("bio", "Agrar & Lebensmittel"),
    ("möbel", "Handel & Möbel"),
    ("handel", "Handel"),
    ("design", "Design & Kreativwirtschaft"),
    ("touristik", "Tourismus"),
    ("meeresforschung", "Forschung & Wissenschaft"),
    ("forschung", "Forschung & Wissenschaft"),
    ("verein", "Verein / Non-Profit"),
    ("stiftung", "Stiftung / Non-Profit"),
    ("holding", "Beteiligungen & Holding"),
    ("beteiligungs", "Beteiligungen & Holding"),
    ("finanz", "Finanzen & Beteiligungen"),
    ("bau", "Bau"),
    ("glas", "Produktion & Industrie"),
    ("park", "Energie & Erneuerbare"),
]

_LEGAL_FORM_FACTS: dict[str, str] = {
    "GmbH": "Kapitalgesellschaft mit beschränkter Haftung; Gesellschafter haften grundsätzlich nur mit ihrer Einlage, Mindestkapital und Publizitätspflichten sind typisch.",
    "AG": "Aktiengesellschaft mit Grundkapital und Organstruktur (Vorstand/Aufsichtsrat/Hauptversammlung); stärker auf Kapitalmarkt und Publizität ausgerichtet.",
    "UG": "Unternehmergesellschaft (haftungsbeschränkt): haftungsbeschränkte Kapitalgesellschaft mit niedrigem Stammkapital und Rücklagenpflicht.",
    "KG": "Personengesellschaft mit mindestens einem persönlich haftenden Gesellschafter und Kommanditisten; oft familiengeführt oder als Beteiligungsvehikel genutzt.",
    "GmbH & Co. KG": "Mischform aus Kapitalgesellschaft und Personengesellschaft; Haftungsbeschränkung über die Komplementär-GmbH, verbreitet bei mittelständischen Unternehmen und Holdings.",
    "OHG": "Offene Handelsgesellschaft; alle Gesellschafter haften persönlich und solidarisch.",
    "eG": "Eingetragene Genossenschaft mit Mitgliederförderung statt reiner Gewinnmaximierung; typische Governance über Vorstand und Aufsichtsrat.",
    "e.V.": "Eingetragener Verein; nicht auf wirtschaftlichen Geschäftsbetrieb ausgerichtet, ideelle Zwecke und Ehrenamt prägen die Struktur.",
    "SE": "Europäische Aktiengesellschaft; grenzüberschreitend einsetzbare Kapitalgesellschaft mit flexibler Governance.",
    "PartG": "Partnerschaftsgesellschaft; typisch für freie Berufe, persönliche Haftung der Partner mit Einschränkungen möglich.",
    "GbR": "Gesellschaft bürgerlichen Rechts; einfache Personengesellschaft, häufig bei kleinen Projekt- oder Arbeitsgemeinschaften.",
    "e.K.": "Eingetragener Kaufmann; Einzelunternehmen mit persönlicher Haftung des Inhabers.",
}


def _sector_hints(company: dict[str, Any]) -> list[str]:
    text = f"{company.get('name', '')} {company.get('history', [])}".lower()
    found: list[str] = []
    for keyword, sector in _SECTOR_KEYWORDS:
        if keyword in text and sector not in found:
            found.append(sector)
    return found[:3]


def _legal_form_fact(legal_form: str) -> str:
    if legal_form in _LEGAL_FORM_FACTS:
        return _LEGAL_FORM_FACTS[legal_form]
    lf = (legal_form or "").lower()
    if "gmbh" in lf and "co" in lf and "kg" in lf:
        return _LEGAL_FORM_FACTS["GmbH & Co. KG"]
    if "gmbh" in lf:
        return _LEGAL_FORM_FACTS["GmbH"]
    if lf.startswith("ag") or "aktiengesellschaft" in lf:
        return _LEGAL_FORM_FACTS["AG"]
    if "genossenschaft" in lf or lf == "eg":
        return _LEGAL_FORM_FACTS["eG"]
    if "verein" in lf or "ev" in lf:
        return _LEGAL_FORM_FACTS["e.V."]
    return "Rechtsform aus dem Registereintrag; Details zu Haftung und Organen ergeben sich aus Registerauszug und Satzung."


def build_deep_dive(
    company: dict[str, Any],
    financials: dict[str, Any] | None = None,
    network: dict[str, Any] | None = None,
    publications: list[dict[str, Any]] | None = None,
    changes: list[dict[str, Any]] | None = None,
    lookalikes: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Erzeugt eine transparente, regelbasierte Unternehmensanalyse ohne Halluzinationen."""
    name = company.get("name", "")
    legal_form = company.get("legal_form", "")
    seat = company.get("seat", "")
    state = company.get("state", "")
    status = company.get("status", "")
    history = company.get("history") or []
    documents = company.get("documents") or []
    sectors = _sector_hints(company)
    risk = (financials or {}).get("risk") or {}
    flags = risk.get("flags") or []
    quadrant = (financials or {}).get("quadrant")
    latest = (financials or {}).get("latest")
    publications = publications or []
    changes = changes or []
    lookalikes = lookalikes or []
    network = network or {}
    network_nodes = network.get("nodes") or []
    network_edges = network.get("edges") or []
    people_n = sum(1 for n in network_nodes if n.get("kind") == "person")
    rel_n = sum(1 for e in network_edges if e.get("kind") == "relation")

    summary_parts = [
        f"{name} ist im Handelsregister am Standort {seat or 'unbekannt'} ({state or 'Bundesland unbekannt'}) "
        f"mit der Registerart {company.get('register_type') or '–'} unter {company.get('register_number') or '–'} "
        f"beim {company.get('court') or 'Registergericht'} eingetragen.",
    ]
    if status:
        summary_parts.append(f"Der angezeigte Registerstatus lautet „{status}“.")
    if history:
        summary_parts.append(
            f"Die Registerhistorie umfasst {len(history)} frühere Eintragsstation(en) "
            f"(z. B. {history[0].get('name', '')}{' / ' + history[0].get('seat', '') if history[0].get('seat') else ''})."
        )
    if latest:
        risk_level = {"low": "gering", "medium": "mittel", "high": "erhöht", "unknown": "nicht bewertbar"}.get(
            risk.get("level"), "nicht bewertbar"
        )
        summary_parts.append(
            f"Finanzkennzahlen liegen für {len((financials or {}).get('available_years') or [])} Geschäftsjahr(e) vor; "
            f"das rechnerische Risikoprofil ist {risk_level} (Score {risk.get('score', 0)}/100)."
        )
    else:
        summary_parts.append("Finanzkennzahlen sind noch nicht erfasst – die Finanzbewertung bleibt daher offen.")

    sector_text = (
        "Aus dem Firmennamen und der Historie ergeben sich Hinweise auf folgende Branchen: " + ", ".join(sectors) + "."
        if sectors
        else "Aus dem Firmennamen lässt sich keine Branche sicher ableiten; eine Einordnung sollte über Website, Publikationen oder Gespräch erfolgen."
    )
    business_model = {
        "summary": sector_text,
        "legal_form": _legal_form_fact(legal_form),
        "sectors": sectors,
        "register_activity": (
            f"Status „{status}“, {len(documents)} Dokumentart(en) im Registerportal sichtbar"
            if documents
            else f"Status „{status or 'unbekannt'}“, keine Dokumentarten im Ergebnis hinterlegt"
        ),
    }

    market = {
        "home_market": f"{seat or 'Sitz unbekannt'}{', ' + state if state else ''}",
        "assessment": (
            "Regionale Verankerung am Registergericht " + (company.get("court") or "–") + ". "
            "Eine belastbare Marktgrößen- oder Wettbewerbsanalyse benötigt zusätzliche Marktdaten (z. B. Bundesanzeiger, "
            "Verbandsstatistiken, Web-Recherche) – diese sind in der Registerabfrage nicht enthalten."
        ),
        "location_hint": "Großstadt-/Ballungsraum-Standort" if seat in (
            "Berlin", "Hamburg", "München", "Köln", "Frankfurt am Main", "Stuttgart", "Düsseldorf", "Leipzig", "Dresden", "Hannover", "Nürnberg", "Essen", "Bremen"
        ) else ("Flächen-/Mittelzentrums-Standort" if seat else "nicht bestimmbar"),
    }

    positioning = {
        "legal_form_positioning": _legal_form_fact(legal_form),
        "status_signal": (
            "Aktiver Registereintrag – laufender Geschäftsbetrieb naheliegend."
            if "aktuell" in (status or "").lower()
            else ("Gelöschter oder inaktiver Eintrag – Unternehmen besteht in dieser Form nicht mehr aktiv." if status else "Status nicht angegeben.")
        ),
        "transparency": (
            f"{len(documents)} Dokumentarten und {len(history)} Historieneinträge öffentlich sichtbar."
            if documents or history
            else "Öffentliche Registerdaten sind schlank; Transparenz hängt von weiteren Quellen ab."
        ),
    }

    if sectors:
        customer_hint = (
            "B2B-Umfeld wahrscheinlich (branchenabhängig): " + ", ".join(sectors) +
            ". Konkrete Kundenstruktur nur über Website, Referenzen oder direkte Ansprache validierbar."
        )
        if any(s in ("Verein / Non-Profit", "Stiftung / Non-Profit", "Forschung & Wissenschaft") for s in sectors):
            customer_hint = "Mitglieder-, Förderer- oder öffentliche Zielgruppen wahrscheinlich; konkrete Anspruchsgruppen aus Satzung/Website prüfen."
    else:
        customer_hint = "Kundenstruktur nicht aus Registerdaten ableitbar – im Deep Dive als offene Frage markiert."
    customers = {"hypothesis": customer_hint, "segments": sectors[:2]}

    strengths: list[str] = []
    risks: list[str] = []
    opportunities: list[str] = []
    questions: list[str] = []

    if "aktuell" in (status or "").lower():
        strengths.append("Aktiver Registerstatus – kein Löschungs- oder Insolvenzhinweis im Suchtreffer.")
    if history:
        strengths.append(f"Nachvollziehbare Unternehmenshistorie ({len(history)} Stationen) – Umbenennungen/Sitzwechsel lassen sich einordnen.")
    if documents:
        strengths.append(f"Dokumente im Registerportal verfügbar ({', '.join(documents[:5])}) – Einsicht in aktuelle Unterlagen möglich.")
    if network and (rel_n or people_n):
        strengths.append(f"Gepflegtes Netzwerk: {rel_n} Beziehung(en) und {people_n} Schlüsselperson(en) hinterlegt.")
    if latest and risk.get("level") == "low":
        strengths.append(f"Solide Kennzahlenlage: Quadrant „{quadrant['label']}“." if quadrant else "Keine rechnerischen Warnsignale in den erfassten Finanzdaten.")
    if publications:
        strengths.append(f"{len(publications)} Publikation(en)/News hinterlegt – Kommunikations- und Berichtsbild verfügbar.")

    for flag in flags:
        if flag["severity"] in ("critical", "warning"):
            risks.append(f"{flag['label']}: {flag['detail']}")
    if not latest:
        risks.append("Keine Finanzdaten erfasst – Bilanzrisiken, Margen und Liquidität sind nicht bewertbar.")
    if "gelöscht" in (status or "").lower() or "insolvenz" in (status or "").lower():
        risks.append(f"Registerstatus „{status}“ – Geschäftstätigkeit und Forderungen besonders prüfen.")
    if not people_n:
        risks.append("Keine Schlüsselpersonen im Netzwerk gepflegt – Managementkontinuität nicht abbildbar.")
    open_changes = [c for c in changes if not c.get("acknowledged")]
    if open_changes:
        risks.append(f"{len(open_changes)} unbestätigte Änderung(en) im Änderungsprotokoll – auf Relevanz prüfen.")
    if not sectors:
        risks.append("Geschäftsmodell aus Registerdaten nicht eindeutig ableitbar – Klärungsbedarf.")

    if latest and latest["metrics"].get("revenue_growth") is not None and latest["metrics"]["revenue_growth"] > 5:
        opportunities.append(f"Umsatzwachstum von {latest['metrics']['revenue_growth']:.1f} % gegenüber Vorjahr – Wachstumskapazität prüfen.")
    if latest and latest["metrics"].get("equity_ratio") is not None and latest["metrics"]["equity_ratio"] >= EQUITY_THRESHOLD:
        opportunities.append("Eigenkapitalbasis erlaubt potenziell Investitionen oder Akquisitionen ohne sofortige Überfinanzierung.")
    if historical_gaps := (latest and len((financials or {}).get("available_years") or []) < 2):
        opportunities.append("Mehrjährige Finanzhistorie ergänzen, um Trends belastbar zu bewerten.")
    if network and (rel_n or people_n):
        opportunities.append("Netzwerk für Warm-Intros, Referenzen und gemeinsame Projekte nutzen.")
    if lookalikes:
        opportunities.append(f"{len(lookalikes)} ähnliche Unternehmen im Bestand – Benchmark und Cross-Selling-Ideen ableiten.")

    if not latest:
        questions.append("Liegen aktuelle Umsatzerlöse, Eigenkapital und Bilanzsumme vor (Bundesanzeiger/Unterlagen)?")
    if not sectors:
        questions.append("Was genau verkauft das Unternehmen – Produkte, Dienstleistungen, Zielkunden?")
    questions.append("Wer sind die wichtigsten Kunden und Lieferanten, und wie konzentriert ist das Geschäft?")
    if not people_n:
        questions.append("Wer sind Geschäftsführung, Gesellschafter und Aufsichtsorgane – und gab es Wechsel?")
    if history:
        questions.append("Was waren die Gründe für frühere Namens-/Sitzänderungen in der Historie?")
    if open_changes:
        questions.append("Welche der offenen Registeränderungen sind wirtschaftlich relevant?")
    if not publications:
        questions.append("Finden sich aktuelle News, Jahresabschlüsse oder Bekanntmachungen bei Bundesanzeiger/Unternehmen?")

    # Datenqualität als transparente Vollständigkeitsmetrik (kein Bonitätsurteil)
    data_quality = 25
    if history:
        data_quality += 10
    if documents:
        data_quality += 10
    if latest:
        data_quality += 20
    if len((financials or {}).get("available_years") or []) >= 2:
        data_quality += 5
    if rel_n:
        data_quality += 10
    if people_n:
        data_quality += 5
    if publications:
        data_quality += 8
    if company.get("notes") or company.get("note"):
        data_quality += 4
    data_quality = min(100, data_quality)

    return {
        "mode": "rules",
        "summary": " ".join(summary_parts),
        "business_model": business_model,
        "market": market,
        "positioning": positioning,
        "customers": customers,
        "strengths": strengths[:6],
        "risks": risks[:6],
        "opportunities": opportunities[:5],
        "questions": questions[:6],
        "data_quality": data_quality,
        "sector_hints": sectors,
        "facts_used": {
            "financial_years": (financials or {}).get("available_years") or [],
            "network_relations": rel_n,
            "key_people": people_n,
            "publications": len(publications),
            "history_entries": len(history),
            "documents": documents,
        },
        "disclaimer": "Regelbasierte Auswertung ausschließlich aus den lokal gespeicherten Register-, Finanz- und Netzwerkdaten. Keine Anlage-, Rechts- oder Bonitätsberatung; externe Markt- und Kundeninformationen sind nicht enthalten.",
    }


def build_llm_messages(company: dict[str, Any], context: dict[str, Any]) -> list[dict[str, str]]:
    """Erzeugt den Prompt für einen OpenAI-kompatiblen Chat-Endpunkt (optional)."""
    facts = {
        "company": {
            "name": company.get("name"),
            "seat": company.get("seat"),
            "state": company.get("state"),
            "court": company.get("court"),
            "register_number": company.get("register_number"),
            "register_type": company.get("register_type"),
            "status": company.get("status"),
            "legal_form": company.get("legal_form"),
            "documents": company.get("documents"),
            "history": company.get("history"),
            "note": company.get("note", ""),
            "tags": company.get("tags", []),
        },
        "financials": context.get("financials"),
        "network": context.get("network"),
        "publications": context.get("publications"),
        "changes": context.get("changes"),
        "lookalikes": context.get("lookalikes"),
    }
    system = (
        "Du bist ein nüchterner Unternehmensanalyst für ein deutsches Handelsregister-Cockpit. "
        "Nutze ausschließlich die übergebenen Fakten. Erfinde keine Umsätze, Kunden, Personen oder Ereignisse. "
        "Wenn eine Information fehlt, schreibe das ausdrücklich als offene Frage bzw. Datenlücke. "
        "Antworte in deutscher Sprache und ausschließlich mit gültigem JSON mit genau diesen Schlüsseln: "
        "summary (String), business_model (String), market (String), positioning (String), customers (String), "
        "strengths (Array von Strings), risks (Array von Strings), opportunities (Array von Strings), questions (Array von Strings). "
        "Keine rechtliche, steuerliche oder Anlageberatung."
    )
    user = (
        "Erstelle einen Deep-Dive für das folgende Unternehmen. Fakten (JSON):\n"
        + json.dumps(facts, ensure_ascii=False, indent=2)
        + "\nHinweis: Die Finanzkennzahlen sind aus lokal erfassten Jahresabschlüssen berechnet; "
        "die Liste 'flags' enthält Risikosignale. Markt- und Kundenaussagen nur als begründete Einordnung "
        "auf Basis der Fakten, nicht als erfundene Behauptung."
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def extract_json_object(text: str) -> dict[str, Any] | None:
    """Extrahiert ein JSON-Objekt auch aus ```json ... ```-Antworten."""
    if not text:
        return None
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            return data
    except ValueError:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        try:
            data = json.loads(cleaned[start : end + 1])
            if isinstance(data, dict):
                return data
        except ValueError:
            return None
    return None
