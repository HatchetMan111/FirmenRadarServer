from __future__ import annotations

import json

from firmenradar import intelligence


def test_classify_change_categories():
    assert intelligence.classify_change("status", "status", "aktuell", "gelöscht")["category"] == "status"
    assert intelligence.classify_change("status", "status", "aktuell", "gelöscht")["severity"] == "critical"
    assert intelligence.classify_change("person_added", "management", "", "Max Mustermann (GF)")["category"] == "management"
    assert intelligence.classify_change("publication:capital", "capital", "", "Kapitalerhöhung")["category"] == "capital"
    assert intelligence.classify_change("documents", "documents", '["AD"]', '["AD", "CD"]')["category"] == "publication"
    assert intelligence.classify_change("seat", "seat", "Hamburg", "Berlin")["category"] == "structure"
    assert intelligence.classify_change("foo", "foo", "a", "b")["category"] == "general"


def test_parse_natural_query_filters():
    result = intelligence.parse_natural_query("Logistikfirmen in Bayern mit HRB")
    params = result["params"]
    assert params["state"] == "Bayern"
    assert params["register_type"] == "HRB"
    assert params["q"] == "Logistik"
    assert any("Bundesland" in e for e in result["explanation"])
    assert any("Registerart" in e for e in result["explanation"])


def test_parse_natural_query_legal_form_city_mode_similar_deleted():
    r = intelligence.parse_natural_query("GmbH exakt in München ähnlich auch gelöschte")
    p = r["params"]
    assert p["legal_form"] == "8"
    assert p["mode"] == "exact"
    assert p["similar"] is True
    assert p["include_deleted"] is True
    assert p["city"] == "München"

    r2 = intelligence.parse_natural_query("Solarfirmen mindestens ein Wort in NRW")
    assert r2["params"]["state"] == "Nordrhein-Westfalen"
    assert r2["params"]["mode"] == "min"


def test_parse_natural_query_empty_and_fallback():
    assert intelligence.parse_natural_query("")["params"]["q"] == ""
    r = intelligence.parse_natural_query("Bäckereien in Hamburg")
    assert r["params"]["state"] == "Hamburg"
    assert r["params"]["q"] == "Bäckereien"
    r2 = intelligence.parse_natural_query("mit HRB in Bayern")
    assert r2["params"]["q"]  # Fallback auf Originaltext, nie leer


def test_name_tokens_and_lookalike_score():
    tokens = intelligence.name_tokens("Nordlicht Logistik GmbH")
    assert "nordlicht" in tokens and "logistik" in tokens
    assert "gmbh" not in tokens

    base = {"name": "Nordlicht Logistik GmbH", "legal_form": "GmbH", "register_type": "HRB",
            "state": "Hamburg", "seat": "Hamburg", "court": "Amtsgericht Hamburg", "status": "aktuell"}
    similar = {"name": "Nordlicht Spedition GmbH", "legal_form": "GmbH", "register_type": "HRB",
               "state": "Hamburg", "seat": "Hamburg", "court": "Amtsgericht Hamburg", "status": "aktuell"}
    unrelated = {"name": "Südstern Solar AG", "legal_form": "AG", "register_type": "HRB",
                 "state": "Bayern", "seat": "München", "court": "Amtsgericht München", "status": "aktuell"}
    score_similar, reasons = intelligence.lookalike_score(base, similar)
    score_unrelated, _ = intelligence.lookalike_score(base, unrelated)
    assert score_similar > score_unrelated
    assert any("nordlicht" in r for r in reasons)
    params = intelligence.build_lookalike_search_params(base)
    assert params["q"] == "nordlicht logistik"
    assert params["state"] == "Hamburg"


def test_build_deep_dive_structure_and_honesty():
    company = {
        "name": "Nordlicht Logistik GmbH", "seat": "Hamburg", "state": "Hamburg",
        "court": "Amtsgericht Hamburg", "register_number": "HRB 1", "register_type": "HRB",
        "status": "aktuell", "legal_form": "GmbH", "documents": ["AD", "CD"],
        "history": [{"name": "Nordlicht Spedition GmbH", "seat": "Hamburg"}],
        "note": "Kunde", "tags": ["kunde"],
    }
    financials = {
        "available_years": [2023, 2024],
        "latest": {"year": 2024, "metrics": {"margin": 8.0, "equity_ratio": 40.0, "revenue_growth": 12.0}},
        "quadrant": {"key": "favorites", "label": "Solide Favoriten"},
        "risk": {"level": "low", "score": 0, "flags": []},
    }
    network = {"nodes": [{"id": "c:1", "kind": "company"}, {"id": "p:x", "kind": "person"}],
               "edges": [{"source": "c:1", "target": "p:x", "kind": "person", "label": "GF"}]}
    pubs = [{"title": "JA 2024", "category": "jahresabschluss"}]
    changes = [{"field": "seat", "change_type": "seat", "old_value": "A", "new_value": "B", "acknowledged": False}]
    lookalikes = [{"id": 2, "name": "Nordlicht Spedition GmbH"}]
    det = intelligence.build_deep_dive(company, financials, network, pubs, changes, lookalikes)
    assert det["mode"] == "rules"
    assert "Nordlicht Logistik GmbH" in det["summary"]
    assert "Logistik" in " ".join(det["sector_hints"])
    assert det["data_quality"] >= 70
    assert det["facts_used"]["financial_years"] == [2023, 2024]
    assert det["facts_used"]["key_people"] == 1
    assert det["strengths"]
    assert det["questions"]
    assert "Keine Anlage-, Rechts- oder Bonitätsberatung" in det["disclaimer"]
    # Ohne Finanzdaten wird ehrlich auf die Lücke hingewiesen
    det2 = intelligence.build_deep_dive(company, None, {}, [], [], [])
    assert any("Keine Finanzdaten" in r for r in det2["risks"])
    assert any("Umsatz" in q for q in det2["questions"])


def test_llm_messages_and_extract_json():
    messages = intelligence.build_llm_messages(
        {"name": "Alpha GmbH"}, {"financials": None, "network": {}, "publications": [], "changes": [], "lookalikes": []}
    )
    assert messages[0]["role"] == "system"
    assert "ausschließlich" in messages[0]["content"]
    assert "Alpha GmbH" in messages[1]["content"]
    assert intelligence.extract_json_object('```json\n{"summary": "ok"}\n```') == {"summary": "ok"}
    assert intelligence.extract_json_object('Text davor {"a": 1} Text danach') == {"a": 1}
    assert intelligence.extract_json_object("kein json") is None
    assert intelligence.extract_json_object("") is None
