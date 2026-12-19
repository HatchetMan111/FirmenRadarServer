from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from firmenradar import portal
from firmenradar.main import app


def make_result(**overrides):
    base = {
        "name": "Alpha Logistik GmbH",
        "seat": "München",
        "state": "Bayern",
        "court": "Amtsgericht München",
        "register_number": "HRB 100",
        "register_type": "HRB",
        "status": "aktuell",
        "documents": ["AD", "CD"],
        "history": [],
    }
    base.update(overrides)
    return base


class FakeClient:
    def __init__(self, results=None):
        self.results = results or [make_result()]
        self.calls = 0

    def search(self, params):
        self.calls += 1
        return {"results": self.results, "total_count": len(self.results), "total_is_exact": True}


@pytest.fixture()
def client(isolated_db, monkeypatch):
    fake = FakeClient()
    monkeypatch.setattr(portal, "PortalClient", lambda *a, **k: fake)
    with TestClient(app) as test_client:
        test_client.fake = fake
        yield test_client


def test_health_and_auth_flow(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    r = client.get("/api/auth/status")
    assert r.json() == {"setup_required": True, "authenticated": False}
    assert client.get("/api/meta").status_code == 401
    assert client.get("/api/stats/overview").status_code == 401

    r = client.post("/api/auth/setup", json={"password": "short"})
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "weak_password"

    r = client.post("/api/auth/setup", json={"password": "geheim123"})
    assert r.status_code == 200
    assert client.get("/api/auth/status").json() == {"setup_required": False, "authenticated": True}
    assert client.get("/api/meta").status_code == 200
    assert client.post("/api/auth/setup", json={"password": "geheim123"}).status_code == 400

    r = client.post("/api/auth/logout")
    assert r.status_code == 200
    assert client.get("/api/meta").status_code == 401
    assert client.post("/api/auth/login", json={"password": "falsch"}).status_code == 401
    r = client.post("/api/auth/login", json={"password": "geheim123"})
    assert r.status_code == 200
    assert client.get("/api/meta").status_code == 200

    r = client.post("/api/auth/password", json={"current_password": "falsch", "new_password": "neuespasswort"})
    assert r.status_code == 400
    r = client.post("/api/auth/password", json={"current_password": "geheim123", "new_password": "neuespasswort"})
    assert r.status_code == 200
    assert client.get("/api/meta").status_code == 200
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"password": "geheim123"}).status_code == 401
    assert client.post("/api/auth/login", json={"password": "neuespasswort"}).status_code == 200


def test_meta_and_search_watchlist_stats(client):
    client.post("/api/auth/setup", json={"password": "geheim123"})
    meta = client.get("/api/meta").json()
    assert len(meta["states"]) == 16
    assert len(meta["courts"]) >= 150
    assert meta["quota"]["remaining"] == 20

    r = client.post("/api/search", json={"q": ""})
    assert r.status_code == 400
    assert r.json()["detail"]["code"] == "validation"

    r = client.post("/api/search", json={"q": "Alpha"})
    assert r.status_code == 200
    body = r.json()
    assert body["cached"] is False
    assert body["total_count"] == 1
    assert len(body["results"]) == 1
    company = body["results"][0]
    assert company["name"] == "Alpha Logistik GmbH"
    assert company["watched"] is False
    company_id = company["id"]
    assert client.fake.calls == 1

    r = client.post("/api/search", json={"q": "Alpha"})
    assert r.json()["cached"] is True
    assert client.fake.calls == 1

    r = client.get(f"/api/companies/{company_id}")
    assert r.status_code == 200
    assert r.json()["note"] == ""

    r = client.patch(f"/api/companies/{company_id}/notes", json={"note": "Prüfen", "tags": ["kunde"]})
    assert r.status_code == 200
    assert r.json()["tags"] == ["kunde"]

    r = client.post("/api/watchlist", json={"company_id": company_id})
    assert r.status_code == 200
    r = client.post("/api/watchlist", json={"company_id": 99999})
    assert r.status_code == 404
    items = client.get("/api/watchlist").json()["items"]
    assert len(items) == 1
    assert items[0]["watched"] is True

    r = client.get("/api/changes")
    assert r.status_code == 200
    assert r.json()["items"] == []

    r = client.get("/api/stats/dashboard?days=30")
    assert r.status_code == 200
    dash = r.json()
    assert dash["overview"]["companies_total"] == 1
    assert dash["overview"]["searches_total"] == 2
    assert dash["overview"]["watchlist_total"] == 1
    assert set(dash["breakdowns"].keys()) == {"state", "court", "register_type", "status", "legal_form", "city"}
    assert len(dash["timeseries"]["series"]) == 30
    assert dash["breakdowns"]["state"][0] == {"label": "Bayern", "value": 1}

    r = client.get("/api/stats/breakdown?dimension=bogus")
    assert r.status_code == 400

    history = client.get("/api/history").json()["items"]
    assert len(history) == 2

    r = client.get("/api/export?kind=companies&fmt=csv")
    assert r.status_code == 200
    assert "Alpha Logistik GmbH" in r.text
    assert "text/csv" in r.headers["content-type"]
    r = client.get("/api/export?kind=watchlist&fmt=json")
    assert r.status_code == 200
    assert r.json()["count"] == 1

    r = client.delete(f"/api/watchlist/{company_id}")
    assert r.json()["removed"] is True
    assert client.get("/api/watchlist").json()["items"] == []


def test_demo_settings_system_and_quota(client):
    client.post("/api/auth/setup", json={"password": "geheim123"})
    r = client.post("/api/demo/seed")
    assert r.status_code == 200
    assert r.json()["seeded"] is True
    r = client.get("/api/stats/overview?days=30")
    assert r.json()["companies_total"] >= 30
    r = client.post("/api/demo/clear")
    assert r.status_code == 200
    assert client.get("/api/stats/overview?days=30").json()["companies_total"] == 0

    r = client.patch("/api/settings", json={"quota_per_hour": 60})
    assert r.status_code == 200
    assert r.json()["quota_per_hour"] == 60
    r = client.patch("/api/settings", json={"quota_per_hour": 61})
    assert r.status_code == 400

    status = client.get("/api/system/status").json()
    assert status["version"]
    assert "quota" in status
    assert "counts" in status

    # Quota auf 1 setzen, dann zweite Live-Suche -> 429
    client.patch("/api/settings", json={"quota_per_hour": 1})
    assert client.post("/api/search", json={"q": "Alpha"}).status_code == 200
    r = client.post("/api/search", json={"q": "Beta"})
    assert r.status_code == 429
    assert r.json()["detail"]["code"] == "quota_exceeded"
    assert r.json()["detail"]["quota"]["remaining"] == 0


def test_watchlist_check_endpoint_uses_live_search(client):
    client.post("/api/auth/setup", json={"password": "geheim123"})
    r = client.post("/api/search", json={"q": "Alpha"})
    company_id = r.json()["results"][0]["id"]
    client.post("/api/watchlist", json={"company_id": company_id})

    client.fake.results = [make_result(status="gelöscht")]
    r = client.post(f"/api/watchlist/{company_id}/check")
    assert r.status_code == 200
    body = r.json()
    assert body["found"] is True
    assert len(body["changes"]) == 1
    assert body["changes"][0]["field"] == "status"
    assert body["changes"][0]["new_value"] == "gelöscht"

    changes = client.get("/api/changes?open_only=true").json()["items"]
    assert len(changes) == 1
    r = client.post(f"/api/changes/{changes[0]['id']}/ack")
    assert r.status_code == 200
    assert client.get("/api/changes?open_only=true").json()["items"] == []
    assert client.post("/api/changes/99999/ack").status_code == 404


def test_spa_fallback_without_frontend(client):
    client.post("/api/auth/setup", json={"password": "geheim123"})
    r = client.get("/some/route")
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "frontend_missing"
    r = client.get("/api/does-not-exist")
    assert r.status_code == 404
