"""Optionale Demo-Daten (klar gekennzeichnet mit is_demo=1 / source='demo')."""
from __future__ import annotations

import json
from datetime import timedelta

from . import db
from .db import load_json, utcnow
from .legal import extract_legal_form

# (Name, Sitz, Bundesland, Gericht, Registernummer, Registerart, Status, Historie)
_DEMO_COMPANIES: list[tuple[str, str, str, str, str, str, str, list[tuple[str, str]]]] = [
    ("Nordlicht Logistik GmbH", "Hamburg", "Hamburg", "Amtsgericht Hamburg", "HRB 118402", "HRB", "aktuell", [("Nordlicht Spedition GmbH", "Hamburg")]),
    ("Elbtal Solar AG", "Hamburg", "Hamburg", "Amtsgericht Hamburg", "HRB 142551", "HRB", "aktuell", []),
    ("Hanseatische Immobilien KG", "Hamburg", "Hamburg", "Amtsgericht Hamburg", "HRA 98221", "HRA", "aktuell", []),
    ("Isarwerk Maschinenbau GmbH", "München", "Bayern", "Amtsgericht München", "HRB 245112", "HRB", "aktuell", []),
    ("Alpenblick Bio eG", "München", "Bayern", "Amtsgericht München", "GnR 1042", "GnR", "aktuell", []),
    ("Bavaria Care Holding GmbH & Co. KG", "Nürnberg", "Bayern", "Amtsgericht Nürnberg", "HRA 88120", "HRA", "aktuell", []),
    ("Franken Bau GmbH", "Nürnberg", "Bayern", "Amtsgericht Nürnberg", "HRB 32109", "HRB", "gelöscht", []),
    ("Spree Digital GmbH", "Berlin", "Berlin", "Amtsgericht Berlin (Charlottenburg)", "HRB 205441", "HRB", "aktuell", [("Spree Web Solutions GmbH", "Berlin")]),
    ("Berliner Kiezmarkt GmbH", "Berlin", "Berlin", "Amtsgericht Berlin (Charlottenburg)", "HRB 198427", "HRB", "aktuell", []),
    ("Campus Verein Berlin e.V.", "Berlin", "Berlin", "Amtsgericht Berlin (Charlottenburg)", "VR 24188", "VR", "aktuell", []),
    ("Rheinland Energie SE", "Düsseldorf", "Nordrhein-Westfalen", "Amtsgericht Düsseldorf", "HRB 77220", "HRB", "aktuell", []),
    ("Ruhr Werkstoff GmbH", "Essen", "Nordrhein-Westfalen", "Amtsgericht Essen", "HRB 189312", "HRB", "aktuell", [("Ruhr Stahlhandel GmbH", "Essen"), ("Ruhr Werkstoff GmbH", "Bochum")]),
    ("Kölner Dom Design OHG", "Köln", "Nordrhein-Westfalen", "Amtsgericht Köln", "HRA 44120", "HRA", "aktuell", []),
    ("Westfalen Handwerk PartG mbB", "Münster", "Nordrhein-Westfalen", "Amtsgericht Münster", "PR 4401", "PR", "aktuell", []),
    ("Main Finance GmbH", "Frankfurt am Main", "Hessen", "Amtsgericht Frankfurt am Main", "HRB 61322", "HRB", "aktuell", []),
    ("Taunus Pflege GmbH", "Wiesbaden", "Hessen", "Amtsgericht Wiesbaden", "HRB 29110", "HRB", "gelöscht", []),
    ("HessenForst Energie eG", "Kassel", "Hessen", "Amtsgericht Kassel", "GnR 772", "GnR", "aktuell", []),
    ("Neckar Technik Aktiengesellschaft", "Stuttgart", "Baden-Württemberg", "Amtsgericht Stuttgart", "HRB 740118", "HRB", "aktuell", []),
    ("Schwarzwald Manufaktur GmbH", "Freiburg", "Baden-Württemberg", "Amtsgericht Freiburg", "HRB 70221", "HRB", "aktuell", []),
    ("Donau Logistik KG", "Ulm", "Baden-Württemberg", "Amtsgericht Ulm", "HRA 55310", "HRA", "aktuell", []),
    ("Weser Werft GmbH", "Bremen", "Bremen", "Amtsgericht Bremen", "HRB 31881", "HRB", "aktuell", []),
    ("Leine Software GmbH", "Hannover", "Niedersachsen", "Amtsgericht Hannover", "HRB 210441", "HRB", "aktuell", []),
    ("Emsland Agrar eG", "Osnabrück", "Niedersachsen", "Amtsgericht Osnabrück", "GnR 2104", "GnR", "aktuell", []),
    ("Elbe Flugzeugservice GmbH", "Dresden", "Sachsen", "Amtsgericht Dresden", "HRB 33120", "HRB", "aktuell", []),
    ("Sachsen Solar GmbH", "Leipzig", "Sachsen", "Amtsgericht Leipzig", "HRB 28910", "HRB", "gelöscht", []),
    ("Saale Möbel OHG", "Halle", "Sachsen-Anhalt", "Amtsgericht Halle", "HRA 2210", "HRA", "aktuell", []),
    ("Oderland Bau GmbH", "Potsdam", "Brandenburg", "Amtsgericht Potsdam", "HRB 31220", "HRB", "aktuell", []),
    ("Rügen Touristik GmbH", "Stralsund", "Mecklenburg-Vorpommern", "Amtsgericht Stralsund", "HRB 11820", "HRB", "aktuell", []),
    ("Mosel Weinhandel GmbH", "Trier", "Rheinland-Pfalz", "Amtsgericht Trier", "HRB 44210", "HRB", "aktuell", []),
    ("Saar Metall GmbH", "Saarbrücken", "Saarland", "Amtsgericht Saarbrücken", "HRB 19221", "HRB", "aktuell", []),
    ("Kieler Meeresforschung e.V.", "Kiel", "Schleswig-Holstein", "Amtsgericht Kiel", "VR 8812", "VR", "aktuell", []),
    ("Thüringen Glas GmbH", "Erfurt", "Thüringen", "Amtsgericht Erfurt", "HRB 44112", "HRB", "aktuell", []),
    ("Musterbau GbR", "Augsburg", "Bayern", "Amtsgericht Augsburg", "GsR 1021", "GsR", "aktuell", []),
    ("Aurelia Beteiligungs GmbH", "Eschborn", "Hessen", "Amtsgericht Frankfurt am Main", "HRB 54087", "HRB", "aktuell", [("Aurelia Management GmbH", "Eschborn"), ("Aurelia Management GmbH", "Berlin")]),
    ("Bergischer Werkzeugbau e.K.", "Wuppertal", "Nordrhein-Westfalen", "Amtsgericht Wuppertal", "HRA 7712", "HRA", "aktuell", []),
    ("Ostsee Windpark GmbH & Co. KG", "Rostock", "Mecklenburg-Vorpommern", "Amtsgericht Rostock", "HRA 3102", "HRA", "aktuell", []),
]

_DEMO_TERMS = [
    "Logistik", "Solar", "GmbH München", "Bäckerei", "Immobilien", "Startup Berlin",
    "Handwerk", "Pflege", "Energie", "Bau GmbH", "Software", "e.V. Hamburg",
]

_DEMO_CHANGES = [
    ("Franken Bau GmbH", "status", "aktuell", "gelöscht"),
    ("Rheinland Energie SE", "seat", "Düsseldorf", "Neuss"),
    ("Spree Digital GmbH", "history", "[]", '[{"name": "Spree Web Solutions GmbH", "seat": "Berlin"}, {"name": "Spree Digital GmbH", "seat": "Berlin"}]'),
    ("Ostsee Windpark GmbH & Co. KG", "documents", '["AD", "CD"]', '["AD", "CD", "HD"]'),
    ("Spree Digital GmbH", "person_added", "", "Markus Weber (Geschäftsführung)"),
    ("Elbtal Solar AG", "publication:kapital", "", "Kapitalerhöhung 2024: +2,0 Mio. EUR (Demo)"),
]

# Demo-Jahresabschlüsse (fiktiv, is_demo=1): (Jahr, Umsatz, EBIT, Jahresüberschuss, Eigenkapital,
# Bilanzsumme, Umlaufvermögen, kurzfristige Verbindlichkeiten, Kasse, Mitarbeiter)
_DEMO_FINANCIALS: dict[str, list[tuple]] = {
    "Nordlicht Logistik GmbH": [
        (2022, 18_500_000, 1_100_000, 750_000, 4_200_000, 11_000_000, 6_100_000, 4_100_000, 1_200_000, 64),
        (2023, 20_100_000, 1_300_000, 900_000, 4_900_000, 12_500_000, 6_800_000, 4_400_000, 1_400_000, 70),
        (2024, 22_400_000, 1_600_000, 1_100_000, 5_700_000, 13_800_000, 7_500_000, 4_700_000, 1_600_000, 78),
    ],
    "Elbtal Solar AG": [
        (2022, 31_000_000, 3_400_000, 2_100_000, 13_500_000, 29_000_000, 17_000_000, 9_500_000, 4_800_000, 112),
        (2023, 38_500_000, 4_600_000, 3_000_000, 16_200_000, 34_000_000, 20_500_000, 11_200_000, 6_100_000, 126),
        (2024, 46_200_000, 6_100_000, 4_000_000, 19_500_000, 39_800_000, 24_000_000, 12_800_000, 7_400_000, 148),
    ],
    "Isarwerk Maschinenbau GmbH": [
        (2023, 57_000_000, 1_900_000, 1_300_000, 31_000_000, 62_000_000, 24_000_000, 18_000_000, 5_200_000, 210),
        (2024, 55_800_000, 1_650_000, 1_050_000, 32_200_000, 61_500_000, 23_100_000, 17_400_000, 4_600_000, 204),
    ],
    "Spree Digital GmbH": [
        (2022, 4_800_000, 620_000, 430_000, 720_000, 4_100_000, 3_200_000, 2_600_000, 1_100_000, 32),
        (2023, 6_400_000, 980_000, 690_000, 1_100_000, 5_200_000, 4_100_000, 3_100_000, 1_700_000, 41),
        (2024, 8_900_000, 1_520_000, 1_050_000, 1_650_000, 6_400_000, 5_000_000, 3_700_000, 2_300_000, 55),
    ],
    "Franken Bau GmbH": [
        (2022, 14_200_000, -420_000, -610_000, -380_000, 9_800_000, 6_100_000, 7_900_000, 420_000, 58),
        (2023, 10_900_000, -1_250_000, -1_480_000, -1_860_000, 8_100_000, 4_400_000, 8_700_000, 180_000, 37),
        (2024, 6_300_000, -1_900_000, -2_100_000, -3_960_000, 5_200_000, 2_100_000, 8_200_000, 90_000, 12),
    ],
    "Rheinland Energie SE": [
        (2023, 128_000_000, 11_500_000, 7_400_000, 44_000_000, 118_000_000, 39_000_000, 31_000_000, 14_000_000, 310),
        (2024, 136_500_000, 13_200_000, 8_800_000, 50_500_000, 125_000_000, 43_000_000, 32_500_000, 16_500_000, 326),
    ],
    "Main Finance GmbH": [
        (2023, 7_400_000, 2_800_000, 2_100_000, 28_000_000, 39_000_000, 21_000_000, 6_500_000, 11_000_000, 14),
        (2024, 8_100_000, 3_100_000, 2_350_000, 29_700_000, 42_500_000, 23_500_000, 7_100_000, 12_600_000, 16),
    ],
    "Leine Software GmbH": [
        (2023, 3_900_000, 740_000, 510_000, 880_000, 2_900_000, 2_200_000, 1_700_000, 960_000, 24),
        (2024, 5_300_000, 1_050_000, 740_000, 1_260_000, 3_800_000, 3_000_000, 2_100_000, 1_400_000, 31),
    ],
    "Weser Werft GmbH": [
        (2023, 42_000_000, 890_000, -210_000, 6_100_000, 38_000_000, 19_000_000, 26_000_000, 1_800_000, 165),
        (2024, 37_500_000, -320_000, -1_100_000, 4_900_000, 35_000_000, 16_500_000, 25_500_000, 1_100_000, 149),
    ],
    "Ostsee Windpark GmbH & Co. KG": [
        (2023, 18_000_000, 2_100_000, 900_000, 2_100_000, 74_000_000, 8_200_000, 12_500_000, 2_400_000, 12),
        (2024, 19_400_000, 2_300_000, 1_050_000, 2_450_000, 76_500_000, 8_900_000, 13_200_000, 2_800_000, 13),
    ],
    "Hanseatische Immobilien KG": [
        (2023, 12_400_000, 2_600_000, 1_700_000, 22_000_000, 64_000_000, 9_000_000, 7_500_000, 2_100_000, 8),
        (2024, 13_100_000, 2_750_000, 1_850_000, 23_600_000, 66_800_000, 9_600_000, 7_800_000, 2_500_000, 9),
    ],
    "Kölner Dom Design OHG": [
        (2023, 2_400_000, 190_000, 120_000, 620_000, 1_900_000, 1_300_000, 1_050_000, 380_000, 14),
        (2024, 2_650_000, 240_000, 160_000, 760_000, 2_050_000, 1_450_000, 1_100_000, 450_000, 15),
    ],
}

# Demo-Netzwerk: (Quellfirma, Zielfirma oder None, externer Name, Typ, Anteil, seit, Notiz)
_DEMO_RELATIONS: list[tuple] = [
    ("Aurelia Beteiligungs GmbH", "Nordlicht Logistik GmbH", "", "subsidiary", 100.0, "2019", "Vollbeteiligung (Demo)"),
    ("Aurelia Beteiligungs GmbH", "Spree Digital GmbH", "", "subsidiary", 75.0, "2021", "Mehrheitsbeteiligung (Demo)"),
    ("Aurelia Beteiligungs GmbH", "Elbtal Solar AG", "", "subsidiary", 51.0, "2020", "Mehrheitsbeteiligung (Demo)"),
    ("Aurelia Beteiligungs GmbH", "Rheinland Energie SE", "", "subsidiary", 30.0, "2018", "Sperrminorität (Demo)"),
    ("Rheinland Energie SE", "Ostsee Windpark GmbH & Co. KG", "", "subsidiary", 60.0, "2022", "Projektgesellschaft (Demo)"),
    ("Isarwerk Maschinenbau GmbH", "", "Süddeutsche Stahlwerke GmbH", "supplier", None, "2017", "Stahlzulieferer (Demo)"),
    ("Isarwerk Maschinenbau GmbH", "Hanseatische Immobilien KG", "", "customer", None, "2020", "Werksimmobilie (Demo)"),
    ("Weser Werft GmbH", "Isarwerk Maschinenbau GmbH", "", "supplier", None, "2019", "Komponenten (Demo)"),
    ("Spree Digital GmbH", "Leine Software GmbH", "", "partner", None, "2023", "Entwicklungspartnerschaft (Demo)"),
    ("Nordlicht Logistik GmbH", "Hanseatische Immobilien KG", "", "customer", None, "2021", "Lagerflächen (Demo)"),
    ("Main Finance GmbH", "", "Hanseatische Factoring AG", "partner", None, "2022", "Finanzierungspartner (Demo)"),
]

# Demo-Schlüsselpersonen: (Firma, Name, Rolle, seit, bis, Notiz)
_DEMO_PEOPLE: list[tuple] = [
    ("Nordlicht Logistik GmbH", "Dr. Julia Hartmann", "Geschäftsführung", "2018", "", "Demo-Person"),
    ("Rheinland Energie SE", "Dr. Julia Hartmann", "Aufsichtsrat", "2021", "", "Demo-Person"),
    ("Spree Digital GmbH", "Markus Weber", "Geschäftsführung", "2021", "", "Demo-Person"),
    ("Leine Software GmbH", "Markus Weber", "Gesellschafter", "2023", "", "Demo-Person"),
    ("Isarwerk Maschinenbau GmbH", "Sabine Krüger", "Geschäftsführung", "2016", "", "Demo-Person"),
    ("Elbtal Solar AG", "Sabine Krüger", "Aufsichtsrat", "2022", "", "Demo-Person"),
    ("Elbtal Solar AG", "Anna Lindner", "Geschäftsführung", "2019", "", "Demo-Person"),
    ("Hanseatische Immobilien KG", "Anna Lindner", "Prokuristin", "2023", "", "Demo-Person"),
    ("Aurelia Beteiligungs GmbH", "Thomas Becker", "Gesellschafter", "2015", "", "Demo-Person"),
    ("Main Finance GmbH", "Thomas Becker", "Geschäftsführung", "2015", "", "Demo-Person"),
    ("Franken Bau GmbH", "Frank Schulz", "Geschäftsführung", "2014", "2024", "Demo-Person"),
    ("Weser Werft GmbH", "Frank Schulz", "Aufsichtsrat", "2020", "", "Demo-Person"),
]

# Demo-Publikationen: (Firma, Datum, Kategorie, Titel, Quelle, URL, Zusammenfassung)
_DEMO_PUBLICATIONS: list[tuple] = [
    ("Nordlicht Logistik GmbH", "2025-04-15", "jahresabschluss", "Jahresabschluss 2024 (Demo)", "Bundesanzeiger (Demo)", "", "Umsatz +11 %, Marge 7,1 %."),
    ("Nordlicht Logistik GmbH", "2025-06-02", "news", "Nordlicht Logistik erweitert Flotte (Demo)", "Demo-News", "", "Fiktive Meldung für Demo-Zwecke."),
    ("Elbtal Solar AG", "2025-05-20", "kapital", "Kapitalerhöhung 2024: +2,0 Mio. EUR (Demo)", "Handelsregister (Demo)", "", "Fiktive Kapitalmaßnahme für Demo-Zwecke."),
    ("Elbtal Solar AG", "2025-03-10", "jahresabschluss", "Jahresabschluss 2024 (Demo)", "Bundesanzeiger (Demo)", "", "Umsatz +20 %, EBIT-Marge 13,2 %."),
    ("Spree Digital GmbH", "2025-02-18", "management", "Markus Weber wird Geschäftsführer (Demo)", "Handelsregister (Demo)", "", "Fiktive Personalie für Demo-Zwecke."),
    ("Franken Bau GmbH", "2024-11-05", "bekanntmachung", "Löschung wegen Vermögenslosigkeit (Demo)", "Handelsregister (Demo)", "", "Fiktive Bekanntmachung für Demo-Zwecke."),
    ("Rheinland Energie SE", "2025-05-30", "jahresabschluss", "Jahresabschluss 2024 (Demo)", "Bundesanzeiger (Demo)", "", "Umsatz 136,5 Mio. EUR, EK-Quote 40,4 %."),
    ("Weser Werft GmbH", "2025-04-28", "bekanntmachung", "Jahresabschluss 2024 mit Verlust (Demo)", "Bundesanzeiger (Demo)", "", "Fiktiver Abschluss für Demo-Zwecke."),
    ("Main Finance GmbH", "2025-05-12", "jahresabschluss", "Jahresabschluss 2024 (Demo)", "Bundesanzeiger (Demo)", "", "Beteiligungserträge stabil."),
]


def _demo_rows() -> list[dict]:
    rows = []
    for idx, (name, seat, state, court, reg_no, reg_type, status, history) in enumerate(_DEMO_COMPANIES):
        rows.append(
            {
                "identity_key": f"demo|{idx}",
                "name": name,
                "seat": seat,
                "state": state,
                "court": court,
                "register_number": reg_no,
                "register_type": reg_type,
                "status": status,
                "legal_form": extract_legal_form(name, reg_type),
                "documents": ["AD", "CD", "HD"] if idx % 3 else ["AD", "CD"],
                "history": [{"name": n, "seat": s} for n, s in history],
            }
        )
    return rows


def clear_demo() -> None:
    with db.db() as conn:
        demo_ids = "SELECT id FROM companies WHERE is_demo = 1"
        conn.execute(f"DELETE FROM insights WHERE company_id IN ({demo_ids})")
        conn.execute(f"DELETE FROM company_analyses WHERE company_id IN ({demo_ids})")
        conn.execute(f"DELETE FROM publications WHERE company_id IN ({demo_ids})")
        conn.execute(f"DELETE FROM financial_statements WHERE company_id IN ({demo_ids})")
        conn.execute(f"DELETE FROM company_relations WHERE company_id IN ({demo_ids}) OR related_company_id IN ({demo_ids})")
        conn.execute(f"DELETE FROM company_people WHERE company_id IN ({demo_ids})")
        conn.execute(f"DELETE FROM changes WHERE company_id IN ({demo_ids})")
        conn.execute(f"DELETE FROM notes WHERE company_id IN ({demo_ids})")
        conn.execute(f"DELETE FROM watchlist WHERE company_id IN ({demo_ids})")
        conn.execute(f"DELETE FROM company_snapshots WHERE company_id IN ({demo_ids})")
        conn.execute(
            f"DELETE FROM search_results WHERE company_id IN ({demo_ids}) OR query_id IN (SELECT id FROM search_queries WHERE source = 'demo')"
        )
        conn.execute("DELETE FROM search_queries WHERE source = 'demo'")
        conn.execute("DELETE FROM search_events WHERE source = 'demo'")
        conn.execute("DELETE FROM companies WHERE is_demo = 1")
        db.set_setting(conn, "demo_seeded", "0")


def seed_demo() -> dict:
    clear_demo()
    now = utcnow()
    base = db.parse_iso(now)
    rows = _demo_rows()
    with db.db() as conn:
        ids: dict[str, int] = {}
        for idx, r in enumerate(rows):
            first_seen = (base - timedelta(days=(idx * 7) % 29)).strftime("%Y-%m-%dT%H:%M:%SZ")
            last_seen = (base - timedelta(days=idx % 5)).strftime("%Y-%m-%dT%H:%M:%SZ")
            cur = conn.execute(
                """INSERT INTO companies(identity_key, name, seat, state, court, register_number, register_type,
                   status, legal_form, documents_json, history_json, source_url, is_demo, first_seen, last_seen, last_changed)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, '', 1, ?, ?, NULL)""",
                (
                    r["identity_key"], r["name"], r["seat"], r["state"], r["court"], r["register_number"],
                    r["register_type"], r["status"], r["legal_form"], json.dumps(r["documents"], ensure_ascii=False),
                    json.dumps(r["history"], ensure_ascii=False), first_seen, last_seen,
                ),
            )
            cid = cur.lastrowid
            ids[r["name"]] = cid
            fields = {k: r[k] for k in ("name", "seat", "state", "court", "register_number", "register_type", "status", "legal_form", "documents", "history")}
            conn.execute(
                "INSERT INTO company_snapshots(company_id, fetched_at, fields_hash, fields_json) VALUES (?, ?, ?, ?)",
                (cid, first_seen, f"demo-{idx}", json.dumps(fields, ensure_ascii=False, sort_keys=True)),
            )

        for i in range(42):
            day = base - timedelta(days=i % 30, hours=(i * 5) % 24)
            term = _DEMO_TERMS[i % len(_DEMO_TERMS)]
            cached = 1 if i % 5 in (1, 3) else 0
            conn.execute(
                "INSERT INTO search_events(ts, q, params_json, cached, result_count, source) VALUES (?, ?, ?, ?, ?, 'demo')",
                (
                    day.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    term,
                    json.dumps({"q": term, "mode": "all"}),
                    cached,
                    (i * 7) % 13 + 1,
                ),
            )

        for name in ("Rheinland Energie SE", "Spree Digital GmbH", "Franken Bau GmbH"):
            cid = ids.get(name)
            if not cid:
                continue
            conn.execute(
                "INSERT INTO watchlist(company_id, created_at, last_checked_at, next_check_at, active) VALUES (?, ?, ?, ?, 1)",
                (
                    cid,
                    (base - timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    (base - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    (base + timedelta(hours=22)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                ),
            )

        for i, (name, field, old, new) in enumerate(_DEMO_CHANGES):
            cid = ids.get(name)
            if not cid:
                continue
            detected = (base - timedelta(days=i * 3 + 1)).strftime("%Y-%m-%dT%H:%M:%SZ")
            conn.execute(
                "INSERT INTO changes(company_id, detected_at, change_type, field, old_value, new_value, acknowledged) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (cid, detected, field, field, old, new, 1 if i == 2 else 0),
            )
            if field == "seat" and name == "Rheinland Energie SE":
                conn.execute("UPDATE companies SET seat = ? WHERE id = ?", (new, cid))
            if field == "status" and name == "Franken Bau GmbH":
                conn.execute("UPDATE companies SET status = ? WHERE id = ?", (new, cid))

        # Demo-Finanzdaten (is_demo=1)
        fin_cols = (
            "company_id", "year", "revenue", "ebit", "net_income", "equity", "total_assets",
            "current_assets", "current_liabilities", "cash", "employees", "source", "source_url",
            "notes", "is_demo", "created_at", "updated_at",
        )
        for name, statements in _DEMO_FINANCIALS.items():
            cid = ids.get(name)
            if not cid:
                continue
            for (year, revenue, ebit, net_income, equity, total_assets, current_assets,
                 current_liabilities, cash, employees) in statements:
                conn.execute(
                    f"INSERT INTO financial_statements({', '.join(fin_cols)}) VALUES ({', '.join('?' for _ in fin_cols)})",
                    (
                        cid, year, revenue, ebit, net_income, equity, total_assets, current_assets,
                        current_liabilities, cash, employees, "Demo-Jahresabschluss (fiktiv)", "",
                        "Demo-Daten – keine echten Bilanzzahlen", 1, now, now,
                    ),
                )

        # Demo-Netzwerk
        for src, target, ext_name, rel_type, share, since, notes in _DEMO_RELATIONS:
            cid = ids.get(src)
            if not cid:
                continue
            target_id = ids.get(target) if target else None
            related_name = target if target_id else ext_name
            conn.execute(
                """INSERT INTO company_relations(company_id, related_company_id, related_name, relation_type,
                   share_percent, since, notes, is_demo, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)""",
                (cid, target_id, related_name, rel_type, share, since, notes, now),
            )
        for company_name, person_name, role, since, until, notes in _DEMO_PEOPLE:
            cid = ids.get(company_name)
            if not cid:
                continue
            conn.execute(
                """INSERT INTO company_people(company_id, name, role, since, until, notes, is_demo, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, 1, ?)""",
                (cid, person_name, role, since, until, notes, now),
            )
        for company_name, pub_date, category, title, source, url, summary in _DEMO_PUBLICATIONS:
            cid = ids.get(company_name)
            if not cid:
                continue
            conn.execute(
                """INSERT INTO publications(company_id, pub_date, category, title, source, url, summary, is_demo, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)""",
                (cid, pub_date, category, title, source, url, summary, now),
            )

        db.set_setting(conn, "demo_seeded", "1")
    # Insights aus den Demo-Daten erzeugen (u. a. Finanz-Risikosignale)
    try:
        from . import service
        service.generate_all_insights()
    except Exception:
        pass
    return {
        "seeded": True,
        "companies": len(rows),
        "financial_statements": sum(len(v) for v in _DEMO_FINANCIALS.values()),
        "relations": len(_DEMO_RELATIONS),
        "people": len(_DEMO_PEOPLE),
        "publications": len(_DEMO_PUBLICATIONS),
    }
