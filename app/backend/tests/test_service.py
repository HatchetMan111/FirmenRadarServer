from __future__ import annotations

import json

import pytest

from firmenradar import db, portal, service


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
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls: list[dict] = []

    def search(self, params):
        self.calls.append(dict(params))
        if not self.responses:
            raise AssertionError("FakeClient: keine Antwort mehr")
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def response(results, total=None):
    return {"results": results, "total_count": total if total is not None else len(results), "total_is_exact": True}


def payload(q="Alpha", **kw):
    base = {"q": q, "mode": "all", "page_size": 100}
    base.update(kw)
    return base


def test_normalize_params_validation():
    p = service.normalize_params({"q": "  Alpha   GmbH  "})
    assert p["q"] == "Alpha GmbH"
    assert p["mode"] == "all"
    assert p["page_size"] == 100
    with pytest.raises(service.SearchValidationError):
        service.normalize_params({"q": "   "})
    with pytest.raises(service.SearchValidationError):
        service.normalize_params({"q": "x", "mode": "bogus"})
    with pytest.raises(service.SearchValidationError):
        service.normalize_params({"q": "x", "state": "Atlantis"})
    with pytest.raises(service.SearchValidationError):
        service.normalize_params({"q": "x", "court": "NOPE"})
    with pytest.raises(service.SearchValidationError):
        service.normalize_params({"q": "x", "legal_form": "999"})
    assert service.normalize_params({"q": "x", "page_size": 33})["page_size"] == 100
    assert service.normalize_params({"q": "x", "register_type": "hrb"})["register_type"] == "HRB"


def test_search_cache_and_refresh(isolated_db):
    client = FakeClient(
        response([make_result(), make_result(name="Beta GmbH", register_number="HRB 200")]),
        response([make_result(status="gelöscht")]),
    )
    first = service.perform_search(payload(), client=client)
    assert first["cached"] is False
    assert len(first["results"]) == 2
    assert client.calls[0]["q"] == "Alpha"
    assert first["results"][0]["legal_form"] == "GmbH"

    second = service.perform_search(payload(), client=client)
    assert second["cached"] is True
    assert len(second["results"]) == 2
    assert len(client.calls) == 1

    refreshed = service.perform_search(payload(refresh=True), client=client)
    assert refreshed["cached"] is False
    assert len(client.calls) == 2
    assert refreshed["results"][0]["status"] == "gelöscht"

    history = service.search_history()
    assert len(history) == 3
    assert [h["cached"] for h in history] == [False, True, False]


def test_quota_enforced_but_cache_still_works(isolated_db):
    service.update_settings({"quota_per_hour": 1})
    client = FakeClient(response([make_result()]), response([make_result()]))
    first = service.perform_search(payload(), client=client)
    assert first["cached"] is False
    assert first["quota"]["used"] == 1
    assert first["quota"]["remaining"] == 0

    with pytest.raises(service.QuotaExceeded) as excinfo:
        service.perform_search(payload(q="Andere"), client=client)
    assert excinfo.value.quota["remaining"] == 0
    assert len(client.calls) == 1

    cached = service.perform_search(payload(), client=client)
    assert cached["cached"] is True
    assert len(client.calls) == 1


def test_portal_error_is_logged_and_raised(isolated_db):
    client = FakeClient(portal.PortalUnavailableError("Portal down"))
    with pytest.raises(portal.PortalUnavailableError):
        service.perform_search(payload(), client=client)
    status = service.system_status()
    assert status["last_portal_request"]["status"] == 0
    assert "Portal down" in status["last_portal_request"]["detail"]
    assert service.quota_status()["used"] == 1


def test_watchlist_change_detection_and_ack(isolated_db):
    first_client = FakeClient(
        response(
            [
                make_result(
                    history=[{"name": "Alpha Logistik GmbH", "seat": "München"}],
                )
            ]
        )
    )
    result = service.perform_search(payload(), client=first_client)
    company_id = result["results"][0]["id"]
    service.add_watchlist(company_id)
    assert service.list_watchlist()[0]["id"] == company_id

    second_client = FakeClient(
        response(
            [
                make_result(
                    status="gelöscht",
                    seat="Nürnberg",
                    history=[{"name": "Alpha Logistik GmbH", "seat": "Nürnberg"}],
                )
            ]
        )
    )
    check = service.check_watchlist_company(company_id, client=second_client)
    assert check["found"] is True
    fields = {c["field"] for c in check["changes"]}
    assert fields == {"status", "seat", "history"}

    detail = service.get_company(company_id)
    assert detail["status"] == "gelöscht"
    assert detail["seat"] == "Nürnberg"
    assert detail["snapshots"] == 2
    assert len(detail["changes"]) == 3
    assert detail["watched"] is True

    changes = service.list_changes(unacknowledged_only=True)
    assert len(changes) == 3
    assert service.acknowledge_change(changes[0]["id"]) is True
    assert len(service.list_changes(unacknowledged_only=True)) == 2
    assert service.acknowledge_all_changes() == 2
    assert service.list_changes(unacknowledged_only=True) == []
    assert service.remove_watchlist(company_id) is True
    assert service.list_watchlist() == []


def test_watchlist_check_not_found_and_worker(isolated_db):
    service.perform_search(payload(), client=FakeClient(response([make_result()])))
    with db.db() as conn:
        company_id = conn.execute("SELECT id FROM companies").fetchone()["id"]
    service.add_watchlist(company_id)

    # Noch nicht fällig -> Worker tut nichts
    assert service.process_watchlist_due(client=FakeClient()) == []

    with db.db() as conn:
        conn.execute("UPDATE watchlist SET next_check_at = '2000-01-01T00:00:00Z' WHERE company_id = ?", (company_id,))
    other = make_result(name="Andere Firma GmbH", court="Amtsgericht Köln", register_number="HRB 999")
    worker_client = FakeClient(response([other]))
    processed = service.process_watchlist_due(client=worker_client)
    assert len(processed) == 1
    assert processed[0]["ok"] is True
    assert processed[0]["found"] is False
    assert processed[0]["changes"] == 0
    assert worker_client.calls[0]["q"] == "Alpha Logistik GmbH"
    with db.db() as conn:
        row = conn.execute("SELECT last_checked_at, next_check_at FROM watchlist WHERE company_id = ?", (company_id,)).fetchone()
    assert row["last_checked_at"] is not None
    assert row["next_check_at"] > db.utcnow()


def test_notes_tags_and_detail(isolated_db):
    res = service.perform_search(payload(), client=FakeClient(response([make_result()])))
    company_id = res["results"][0]["id"]
    updated = service.update_notes(company_id, "  Wichtiger Kunde  ", ["kunde", "kunde", "  bau  ", ""])
    assert updated["note"] == "Wichtiger Kunde"
    assert updated["tags"] == ["kunde", "bau"]
    assert service.get_company(999999) is None
    assert service.update_notes(999999, "x", []) is None


def test_stats_and_demo_data(isolated_db):
    seeded = service.seed_demo()
    assert seeded["seeded"] is True
    assert seeded["companies"] >= 30

    overview = service.stats_overview(30)
    assert overview["companies_total"] == seeded["companies"]
    assert overview["searches_total"] > 0
    assert overview["watchlist_total"] == 3
    assert overview["changes_total"] >= 4
    assert overview["changes_open"] >= 1
    assert overview["demo_seeded"] is True
    assert len(overview["top_terms"]) > 0
    assert len(overview["recent_changes"]) >= 4

    breakdown = service.stats_breakdown("state")
    assert breakdown["title"] == "Bundesland"
    total = sum(item["value"] for item in breakdown["items"])
    assert total <= seeded["companies"]
    assert breakdown["items"][0]["value"] >= 1

    for dim in ("court", "register_type", "status", "legal_form", "city"):
        data = service.stats_breakdown(dim)
        assert len(data["items"]) >= 1
    with pytest.raises(service.SearchValidationError):
        service.stats_breakdown("bogus")

    ts = service.stats_timeseries(30)
    assert len(ts["series"]) == 30
    assert sum(day["searches"] for day in ts["series"]) >= 30
    assert sum(day["companies_new"] for day in ts["series"]) == seeded["companies"]
    assert sum(day["changes"] for day in ts["series"]) >= 4

    cleared = service.clear_demo()
    assert cleared["cleared"] is True
    assert service.stats_overview(30)["companies_total"] == 0
    assert service.stats_overview(30)["demo_seeded"] is False


def test_export_csv_and_json(isolated_db):
    service.seed_demo()
    filename, mimetype, items = service.export_data("companies", "csv")
    assert filename == "firmenradar-companies.csv"
    assert "text/csv" in mimetype
    csv_text = service.items_to_csv(items)
    assert "name,seat,state" in csv_text.splitlines()[0]
    assert "Nordlicht Logistik GmbH" in csv_text

    filename, mimetype, items = service.export_data("watchlist", "json")
    assert filename == "firmenradar-watchlist.json"
    assert len(items) == 3

    filename, _, items = service.export_data("changes", "csv")
    assert len(items) >= 4
    assert service.items_to_csv([]) == ""
    with pytest.raises(service.SearchValidationError):
        service.export_data("bogus", "csv")


def test_settings_validation(isolated_db):
    s = service.get_settings()
    assert s["quota_per_hour"] == 20
    assert s["max_quota_per_hour"] == 60
    updated = service.update_settings({"quota_per_hour": 30, "cache_ttl_hours": 12, "watch_interval_hours": 6})
    assert updated["quota_per_hour"] == 30
    assert updated["cache_ttl_hours"] == 12
    assert updated["watch_interval_hours"] == 6
    with pytest.raises(service.SearchValidationError):
        service.update_settings({"quota_per_hour": 61})
    with pytest.raises(service.SearchValidationError):
        service.update_settings({"quota_per_hour": 0})
    with pytest.raises(service.SearchValidationError):
        service.update_settings({"cache_ttl_hours": 999})
    with pytest.raises(service.SearchValidationError):
        service.update_settings({"watch_interval_hours": 0})


def test_identity_key_normalization():
    assert service.identity_key(" Amtsgericht  München ", "HRB 100") == "amtsgericht  münchen|hrb 100"
    a = service._fields_from_result(make_result())
    b = service._fields_from_result(make_result(name="Alpha Logistik GmbH"))
    assert a == b
    assert a["legal_form"] == "GmbH"
