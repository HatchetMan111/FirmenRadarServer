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

        db.set_setting(conn, "demo_seeded", "1")
    return {"seeded": True, "companies": len(rows)}
