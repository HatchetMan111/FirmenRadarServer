from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from firmenradar import service
from firmenradar.main import app


@pytest.fixture()
def client(isolated_db):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def authed(client):
    r = client.post("/api/auth/setup", json={"password": "geheim123"})
    assert r.status_code == 200
    return client


@pytest.fixture()
def demo(authed):
    r = authed.post("/api/demo/seed")
    assert r.status_code == 200
    body = r.json()
    assert body["companies"] == 36
    assert body["financial_statements"] >= 20
    items = authed.get("/api/companies?limit=500").json()["items"]
    authed.ids_by_name = {c["name"]: c["id"] for c in items}
    authed.companies = items
    return authed


def _id(client, name):
    return client.ids_by_name[name]


def test_new_endpoints_require_auth(client):
    for path in ("/api/companies", "/api/financials", "/api/network", "/api/insights", "/api/companies/1/profile"):
        assert client.get(path).status_code == 401
    assert client.post("/api/search/interpret", json={"text": "x"}).status_code == 401


def test_meta_contains_extended_metadata(authed):
    meta = authed.get("/api/meta").json()
    assert meta["version"] == "2.0.0"
    assert len(meta["relation_types"]) >= 7
    assert any(c["value"] == "news" for c in meta["publication_categories"])
    assert any(c["value"] == "finance" for c in meta["insight_categories"])
    assert meta["settings"]["llm"]["configured"] is False
    assert meta["financial_thresholds"]["equity"] == 30.0


def test_demo_profile_and_extended_data(demo):
    nid = _id(demo, "Nordlicht Logistik GmbH")
    r = demo.get(f"/api/companies/{nid}/profile")
    assert r.status_code == 200
    prof = r.json()
    assert prof["profile_version"] == 2
    assert prof["company"]["name"] == "Nordlicht Logistik GmbH"
    assert prof["financials"]["latest"]["year"] == 2024
    assert prof["financials"]["quadrant"]["key"] == "favorites"
    assert prof["financials"]["risk"]["level"] == "low"
    assert len(prof["financials"]["statements"]) == 3
    assert prof["financials"]["latest"]["metrics"]["revenue_growth"] > 0
    assert prof["financials"]["employee_insight"]["latest"] == 78
    assert any(r["relation_label"] == "Beteiligung" for r in prof["network"]["relations"])
    assert any(p["name"] == "Dr. Julia Hartmann" for p in prof["network"]["people"])
    assert len(prof["publications"]) == 2
    assert prof["lookalikes"]["items"]
    assert prof["analysis"]["mode"] == "rules"
    assert prof["analysis"]["summary"]
    assert prof["timeline"]
    assert "insights" in prof

    # Risiko-Profil der Problemfirma
    fid = _id(demo, "Franken Bau GmbH")
    frank = demo.get(f"/api/companies/{fid}/financials").json()
    assert frank["quadrant"]["key"] == "critical"
    assert frank["risk"]["level"] == "high"
    assert any(f["code"] == "negative_equity" for f in frank["risk"]["flags"])

    # Portfolio-Übersicht
    overview = demo.get("/api/financials").json()
    assert overview["summary"]["companies_with_data"] == 12
    assert overview["summary"]["statements_total"] == 28
    assert overview["summary"]["quadrant_counts"]["favorites"] >= 1


def test_financials_crud_and_import(demo):
    cid = _id(demo, "Musterbau GbR")
    # Einzelerfassung
    r = demo.post(
        f"/api/companies/{cid}/financials",
        json={"year": 2024, "revenue": "2.500.000", "ebit": 200000, "net_income": 150000,
              "equity": 900000, "total_assets": 1_800_000, "employees": 18, "source": "Test"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["latest"]["year"] == 2024
    assert body["latest"]["metrics"]["equity_ratio"] == 50.0
    assert body["quadrant"]["key"] == "favorites"
    assert body["risk"]["level"] == "low"

    # Import CSV mit zwei Jahren (überschreibt 2024)
    csv_text = (
        "jahr;umsatz;ebit;jahresueberschuss;eigenkapital;bilanzsumme;umlaufvermoegen;"
        "kurzfristige_verbindlichkeiten;mitarbeiter\n"
        "2023;2.000.000;120.000;90.000;800.000;1.600.000;900.000;700.000;15\n"
        "2024;2.600.000;100.000;70.000;850.000;1.900.000;1.000.000;850.000;20\n"
    )
    r = demo.post(f"/api/companies/{cid}/financials/import", json={"format": "csv", "data": csv_text})
    assert r.status_code == 200
    imported = r.json()
    assert imported["imported"] == 2
    assert imported["years"] == [2023, 2024]
    assert len(imported["financials"]["statements"]) == 2
    assert imported["financials"]["latest"]["metrics"]["revenue_growth"] == 30.0
    # 2024: EK-Quote 44.7 % (stark), Marge 3.85 % (schwach) -> Substanz
    assert imported["financials"]["quadrant"]["key"] == "substance"

    # JSON-Import
    r = demo.post(
        f"/api/companies/{cid}/financials/import",
        json={"format": "json", "data": [{"year": 2022, "revenue": 1_800_000, "ebit": 150_000, "net_income": 100_000, "equity": 700_000, "total_assets": 1_500_000}]},
    )
    assert r.status_code == 200 and r.json()["imported"] == 1
    assert demo.get(f"/api/companies/{cid}/financials").json()["available_years"] == [2022, 2023, 2024]

    # Validierungsfehler
    assert demo.post(f"/api/companies/{cid}/financials", json={"year": "abc"}).status_code == 400
    assert demo.post(f"/api/companies/{cid}/financials/import", json={"format": "xml", "data": "x"}).status_code == 400
    assert demo.post(f"/api/companies/{cid}/financials/import", json={"format": "csv", "data": "foo;bar\n1;2\n"}).status_code == 400
    assert demo.post("/api/companies/99999/financials", json={"year": 2024}).status_code == 404

    # Löschen
    r = demo.delete(f"/api/companies/{cid}/financials/2024")
    assert r.status_code == 200 and r.json()["removed"] is True
    assert demo.get(f"/api/companies/{cid}/financials").json()["latest"]["year"] == 2023
    assert demo.delete(f"/api/companies/{cid}/financials/1999").json()["removed"] is False


def test_network_crud_and_path(demo):
    nid = _id(demo, "Nordlicht Logistik GmbH")
    eid = _id(demo, "Elbtal Solar AG")
    # Demo-Pfad existiert (Nordlicht -> Aurelia -> Elbtal)
    r = demo.get("/api/network/path", params={"from_id": nid, "to_id": eid})
    assert r.status_code == 200
    path = r.json()
    assert path["connected"] is True
    assert path["hops"] == 2

    # Person-Pfad mit Warm-Intro: Isarwerk -> Elbtal über Sabine Krüger
    iid = _id(demo, "Isarwerk Maschinenbau GmbH")
    path2 = demo.get("/api/network/path", params={"from_id": iid, "to_id": eid}).json()
    assert path2["connected"] is True
    assert path2["warm_intro"] == "Sabine Krüger"

    # Add relation (Name wird automatisch auf bestehende Firma aufgelöst)
    r = demo.post(
        f"/api/companies/{nid}/relations",
        json={"related_name": "Donau Logistik KG", "relation_type": "customer", "since": "2024", "notes": "Test"},
    )
    assert r.status_code == 200
    rel = r.json()
    assert rel["related_company_id"] == _id(demo, "Donau Logistik KG")
    assert rel["related_name"] == "Donau Logistik KG"
    assert rel["relation_label"] == "Kunde"

    # Add relation to external name
    r = demo.post(
        f"/api/companies/{nid}/relations",
        json={"related_name": "Neue externe GmbH", "relation_type": "partner", "share_percent": 25},
    )
    assert r.status_code == 200
    rel_ext = r.json()
    assert rel_ext["related_company_id"] is None
    assert rel_ext["related_name"] == "Neue externe GmbH"

    # Validierungen
    assert demo.post(f"/api/companies/{nid}/relations", json={"related_name": "X", "relation_type": "invalid"}).status_code == 400
    assert demo.post(f"/api/companies/{nid}/relations", json={"related_company_id": nid, "relation_type": "partner"}).status_code == 400
    assert demo.post(f"/api/companies/{nid}/relations", json={"related_name": "X", "relation_type": "partner", "share_percent": 150}).status_code == 400
    assert demo.post(f"/api/companies/{nid}/relations", json={"relation_type": "partner"}).status_code == 400

    # Graph enthält neue Relation
    net = demo.get("/api/network", params={"company_id": nid}).json()
    assert any(r["other_name"] == "Neue externe GmbH" for r in net["relations"])

    # Person hinzufügen erzeugt Management-Änderung und Pfad
    r = demo.post(
        f"/api/companies/{nid}/people",
        json={"name": "Test Person", "role": "Prokurist", "since": "2025"},
    )
    assert r.status_code == 200
    person = r.json()
    assert person["name"] == "Test Person"
    assert person["role"] == "Prokurist"

    # Doppelte Person wird abgelehnt
    assert demo.post(f"/api/companies/{nid}/people", json={"name": "Test Person", "role": "Prokurist"}).status_code == 400
    assert demo.post(f"/api/companies/{nid}/people", json={"name": "", "role": "Prokurist"}).status_code == 400

    changes = demo.get("/api/changes?open_only=true").json()["items"]
    assert any(c["field"] == "person_added" and "Test Person" in (c["new_value"] or "") for c in changes)

    # Person löschen erzeugt Änderung
    r = demo.delete(f"/api/people/{person['id']}")
    assert r.status_code == 200 and r.json()["removed"] is True
    changes = demo.get("/api/changes?open_only=true").json()["items"]
    assert any(c["field"] == "person_removed" for c in changes)

    # Relation löschen
    assert demo.delete(f"/api/relations/{rel_ext['id']}").json()["removed"] is True
    assert demo.delete(f"/api/relations/{rel_ext['id']}").json()["removed"] is False

    # Unbekannte Firmen
    assert demo.get("/api/network/path", params={"from_id": 99999, "to_id": nid}).status_code == 404


def test_publications_and_news_refresh(demo, monkeypatch):
    nid = _id(demo, "Nordlicht Logistik GmbH")
    pubs = demo.get(f"/api/companies/{nid}/publications").json()["items"]
    assert len(pubs) == 2

    r = demo.post(
        f"/api/companies/{nid}/publications",
        json={"pub_date": "2025-07-01", "category": "kapital", "title": "Kapitalerhöhung Test",
              "source": "Test", "url": "https://example.com", "summary": "Summary"},
    )
    assert r.status_code == 200
    pub = r.json()
    assert pub["category"] == "kapital"
    # Kapitalmaßnahme landet im Änderungsprotokoll
    changes = demo.get("/api/changes?open_only=true").json()["items"]
    assert any(c["field"] == "publication:kapital" and "Kapitalerhöhung Test" in (c["new_value"] or "") for c in changes)

    assert demo.post(f"/api/companies/{nid}/publications", json={"category": "kapital", "title": ""}).status_code == 400
    assert demo.post(f"/api/companies/{nid}/publications", json={"category": "quatsch", "title": "x"}).status_code == 400

    # News-Refresh mit injiziertem Fetcher (kein Netz)
    fetched = [
        {"title": "Meldung A", "url": "https://example.com/a", "source": "Quelle A", "pub_date": "2025-07-02", "summary": "S"},
        {"title": "Meldung B", "url": "https://example.com/b", "source": "Quelle B", "pub_date": "2025-07-03", "summary": "S"},
        {"title": "Meldung A", "url": "https://example.com/a2", "source": "Quelle A", "pub_date": "2025-07-02", "summary": "S"},
    ]
    monkeypatch.setattr(service.news, "fetch_news", lambda name: fetched)
    r = demo.post(f"/api/companies/{nid}/news/refresh")
    assert r.status_code == 200
    res = r.json()
    assert res["error"] is None
    assert res["fetched"] == 3
    assert res["added"] == 2
    # zweiter Lauf fügt nichts hinzu
    r2 = demo.post(f"/api/companies/{nid}/news/refresh")
    assert r2.json()["added"] == 0
    pubs = demo.get(f"/api/companies/{nid}/publications").json()["items"]
    assert any(p["title"] == "Meldung A" and p["category"] == "news" for p in pubs)

    # Fehler im Fetcher bricht nicht ab
    monkeypatch.setattr(service.news, "fetch_news", lambda name: (_ for _ in ()).throw(RuntimeError("offline")))
    r3 = demo.post(f"/api/companies/{nid}/news/refresh")
    assert r3.status_code == 200
    assert "offline" in r3.json()["error"]

    # Löschen
    assert demo.delete(f"/api/publications/{pub['id']}").json()["removed"] is True


def test_lookalike_and_smart_search(demo):
    nid = _id(demo, "Nordlicht Logistik GmbH")
    r = demo.get(f"/api/companies/{nid}/lookalike")
    assert r.status_code == 200
    body = r.json()
    assert body["company_id"] == nid
    assert all(item["id"] != nid for item in body["items"])
    assert any("Hamburg" in reason for item in body["items"] for reason in item["reasons"])
    assert body["search_params"]["q"]

    r = demo.post("/api/search/interpret", json={"text": "GmbH exakt in München auch gelöschte"})
    assert r.status_code == 200
    p = r.json()["params"]
    assert p["mode"] == "exact"
    assert p["legal_form"] == "8"
    assert p["city"] == "München"
    assert p["include_deleted"] is True
    assert p["q"]
    assert demo.post("/api/search/interpret", json={"text": "  "}).status_code == 400
    assert demo.get("/api/companies/99999/lookalike").status_code == 404


def test_analysis_rules_llm_and_fallback(demo, monkeypatch):
    nid = _id(demo, "Nordlicht Logistik GmbH")
    r = demo.get(f"/api/companies/{nid}/analysis")
    assert r.status_code == 200
    a = r.json()
    assert a["provider"] == "rules"
    assert a["mode"] == "rules"
    assert a["cached"] is False
    # zweiter Aufruf mit identischem Input-Hash liefert Cache
    r2 = demo.get(f"/api/companies/{nid}/analysis")
    assert r2.json()["cached"] is True

    # LLM konfigurieren (Key wird maskiert, nicht im Klartext zurückgegeben)
    r = demo.patch(
        "/api/settings",
        json={"llm_base_url": "http://127.0.0.1:11434/v1", "llm_model": "qwen-test", "llm_api_key": "supersecret"},
    )
    assert r.status_code == 200
    llm = r.json()["llm"]
    assert llm["configured"] is True
    assert llm["has_api_key"] is True
    assert "supersecret" not in str(r.json())

    # Ungültige URL
    assert demo.patch("/api/settings", json={"llm_base_url": "ftp://x"}).status_code == 400

    # LLM-Antwort simulieren
    class FakeResp:
        status_code = 200
        text = ""

        def json(self):
            content = {
                "summary": "LLM-Zusammenfassung",
                "business_model": "LLM-Geschäftsmodell",
                "market": "LLM-Markt",
                "positioning": "LLM-Positionierung",
                "customers": "LLM-Kunden",
                "strengths": ["Stärke LLM"],
                "risks": ["Risiko LLM"],
                "opportunities": ["Chance LLM"],
                "questions": ["Frage LLM"],
            }
            return {"choices": [{"message": {"content": __import__("json").dumps(content)}}]}

    called = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        called["url"] = url
        called["headers"] = headers
        called["payload"] = json
        return FakeResp()

    monkeypatch.setattr(service.requests, "post", fake_post)
    r = demo.post(f"/api/companies/{nid}/analysis", json={"refresh": True})
    assert r.status_code == 200
    result = r.json()
    assert result["provider"] == "llm"
    assert result["mode"] == "llm"
    assert result["model"] == "qwen-test"
    assert result["summary"] == "LLM-Zusammenfassung"
    assert result["strengths"] == ["Stärke LLM"]
    assert result["business_model"]["summary"] == "LLM-Geschäftsmodell"
    assert result["facts_used"]["financial_years"] == [2022, 2023, 2024]
    assert called["url"] == "http://127.0.0.1:11434/v1/chat/completions"
    assert called["headers"]["Authorization"] == "Bearer supersecret"
    assert called["payload"]["model"] == "qwen-test"

    # LLM-Fehler -> Fallback auf Regeln, kein 500
    monkeypatch.setattr(service.requests, "post", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("kaputt")))
    r = demo.post(f"/api/companies/{nid}/analysis", json={"refresh": True})
    assert r.status_code == 200
    fallback = r.json()
    assert fallback["provider"] == "rules"
    assert fallback["mode"] == "rules"
    assert "llm_fallback" in fallback

    # Key löschen
    r = demo.patch("/api/settings", json={"clear_llm_api_key": True})
    assert r.json()["llm"]["has_api_key"] is False
    # Modell + URL entfernen
    r = demo.patch("/api/settings", json={"llm_base_url": "", "llm_model": ""})
    assert r.json()["llm"]["configured"] is False


def test_insights_feed_read_and_run(demo):
    r = demo.get("/api/insights")
    assert r.status_code == 200
    feed = r.json()
    assert feed["summary"]["total"] > 5
    assert feed["summary"]["critical"] >= 1
    cats = {i["category"] for i in feed["items"]}
    assert "finance" in cats
    # Änderungen mit Kategorien (Kapital/Management/Status) sind enthalten
    assert any(i["category"] == "management" for i in feed["items"])
    assert any(i["category"] == "capital" for i in feed["items"])
    assert any(i["category"] == "status" for i in feed["items"])

    # Nach Kategorie filtern
    r = demo.get("/api/insights", params={"category": "finance"})
    assert all(i["category"] == "finance" for i in r.json()["items"])

    # Einzelnen Hinweis als gelesen markieren
    first = feed["items"][0]
    r = demo.post(f"/api/insights/{first['id']}/read")
    assert r.status_code == 200
    feed2 = demo.get("/api/insights").json()
    assert feed2["summary"]["unread"] == feed["summary"]["unread"] - 1
    assert demo.post("/api/insights/doesnotexist/read").status_code == 404

    # Agent-Lauf + alles gelesen
    r = demo.post("/api/insights/run")
    assert r.status_code == 200
    assert r.json()["companies"] == 36
    r = demo.post("/api/insights/read-all")
    assert r.status_code == 200
    assert r.json()["insights"] >= 1
    assert demo.get("/api/insights").json()["summary"]["unread"] == 0


def test_demo_clear_removes_extended_data(demo):
    nid = _id(demo, "Nordlicht Logistik GmbH")
    assert demo.get(f"/api/companies/{nid}/profile").status_code == 200
    r = demo.post("/api/demo/clear")
    assert r.status_code == 200
    assert demo.get("/api/companies").json()["items"] == []
    assert demo.get("/api/financials").json()["items"] == []
    assert demo.get("/api/insights").json()["items"] == []
    status = demo.get("/api/system/status").json()
    assert status["counts"]["companies"] == 0
    assert status["counts"]["financial_statements"] == 0
    assert status["counts"]["relations"] == 0
    assert status["counts"]["people"] == 0
    assert status["counts"]["publications"] == 0
