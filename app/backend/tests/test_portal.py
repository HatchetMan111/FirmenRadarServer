from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from firmenradar import portal

FIXTURES = Path(__file__).parent / "fixtures"


def _results_html() -> str:
    return (FIXTURES / "search_results.html").read_text(encoding="utf-8")


def _form_html() -> str:
    return (FIXTURES / "search_form.html").read_text(encoding="utf-8")


def test_parse_results_from_real_fixture():
    data = portal.parse_results(_results_html())
    assert data["total_count"] == 14
    assert data["total_is_exact"] is True
    assert len(data["results"]) == 10

    first = data["results"][0]
    assert first["name"] == '"Die Bärchen" unabhängige Eltern-Kind-Initiative e.V.'
    assert first["court"] == "Amtsgericht München"
    assert first["register_number"] == "VR 15251"
    assert first["register_type"] == "VR"
    assert first["state"] == "Bayern"
    assert first["seat"] == "München"
    assert first["status"] == "aktuell"
    assert first["documents"][:3] == ["AD", "CD", "HD"]
    assert len(first["history"]) == 2
    assert first["history"][0]["seat"] == "München"

    aurelis = next(r for r in data["results"] if r["name"] == "Aurelis Beteiligungs-GmbH")
    assert aurelis["court"] == "Amtsgericht Frankfurt am Main"
    assert aurelis["register_number"] == "HRB 54087"
    assert aurelis["state"] == "Hessen"
    assert aurelis["seat"] == "Eschborn"
    assert aurelis["history"] == [
        {"name": "Aurelis Management GmbH", "seat": "Eschborn"},
        {"name": "Aurelis Management GmbH", "seat": "Berlin"},
    ]

    berlin = next(r for r in data["results"] if r["name"] == "Deutsche Bahn Aktiengesellschaft")
    assert berlin["court"] == "Amtsgericht Berlin (Charlottenburg)"
    assert berlin["register_number"] == "HRB 50000"
    assert berlin["state"] == "Berlin"
    assert berlin["history"] == []


def test_build_search_form_data_maps_all_filters():
    params = {
        "q": "Deutsche Bahn",
        "mode": "exact",
        "similar": True,
        "include_deleted": True,
        "register_type": "HRB",
        "state": "Bayern",
        "court": "D3101",
        "register_number": "12345",
        "legal_form": "8",
        "plz": "80331",
        "city": "München",
        "street": "Bahnhofstraße 1",
        "page_size": 100,
    }
    data = portal.build_search_form_data(_form_html(), params)
    assert data["form:schlagwoerter"] == "Deutsche Bahn"
    assert data["form:schlagwortOptionen"] == "3"
    assert data["form:aenlichLautendeSchlagwoerterBoolChkbox_input"] == "on"
    assert data["form:auchGeloeschte_input"] == "on"
    assert data["form:registerArt_input"] == "HRB"
    assert data["form:registergericht_input"] == "D3101"
    assert data["form:registerNummer"] == "12345"
    assert data["form:rechtsform_input"] == "8"
    assert data["form:postleitzahl"] == "80331"
    assert data["form:ort"] == "München"
    assert data["form:strasse"] == "Bahnhofstraße 1"
    assert data["form:ergebnisseProSeite_input"] == "100"
    assert data["form:Bayern_input"] == "on"
    assert "form:Berlin_input" not in data
    assert data["form:btnSuche"] == ""
    assert data["javax.faces.ViewState"]
    assert data["form:schlagwortOptionen"] == "3"


def test_build_search_form_data_without_optional_flags():
    data = portal.build_search_form_data(
        _form_html(),
        {"q": "Test", "mode": "all", "similar": False, "include_deleted": False, "page_size": 10},
    )
    assert data["form:schlagwortOptionen"] == "1"
    assert "form:aenlichLautendeSchlagwoerterBoolChkbox_input" not in data
    assert "form:auchGeloeschte_input" not in data
    assert data["form:ergebnisseProSeite_input"] == "10"
    assert data["form:registerArt_input"] == ""
    for state in portal.STATES:
        assert portal.STATE_FIELD[state] not in data


def test_split_register_text_variants():
    assert portal.split_register_text("Amtsgericht München VR 15251") == (
        "Amtsgericht München",
        "VR 15251",
        "VR",
    )
    assert portal.split_register_text("Amtsgericht Berlin (Charlottenburg) HRB 12345 B") == (
        "Amtsgericht Berlin (Charlottenburg)",
        "HRB 12345 B",
        "HRB",
    )
    with pytest.raises(portal.PortalFormatError):
        portal.split_register_text("Irgendwas ohne Nummer")


def test_parse_results_session_expired_raises():
    with pytest.raises(portal.PortalUnavailableError):
        portal.parse_results(
            "<html><head><title>Registerportal | Sitzungshinweis</title></head>"
            "<body>Ihre Session ist abgelaufen.</body></html>"
        )


def test_parse_results_empty_page():
    html = (
        "<html><head><title>Registerportal | Suchergebnis</title></head>"
        "<body><p>Es wurden keine Treffer gefunden.</p></body></html>"
    )
    data = portal.parse_results(html)
    assert data["results"] == []
    assert data["total_count"] == 0


def test_parse_search_form_requires_form():
    with pytest.raises(portal.PortalFormatError):
        portal.parse_search_form("<html><body>kein Formular</body></html>")


class _FakeSession:
    def __init__(self):
        self.headers = {}
        self.calls = []
        self.post_count = 0

    def request(self, method, url, data=None, **kwargs):
        self.calls.append((method, url, data if method == "POST" else None))
        if method == "GET":
            html = (
                '<form name="naviForm" method="post" action="/rp_web/welcome.xhtml">'
                '<input type="hidden" name="naviForm" value="naviForm" />'
                '<input type="hidden" name="javax.faces.ViewState" value="vs1" />'
                "</form>"
            )
            return SimpleNamespace(status_code=200, text=html, url="https://www.handelsregister.de/rp_web/welcome.xhtml")
        self.post_count += 1
        if self.post_count == 1:
            return SimpleNamespace(
                status_code=200,
                text=_form_html(),
                url="https://www.handelsregister.de/rp_web/erweitertesuche/welcome.xhtml",
            )
        return SimpleNamespace(
            status_code=200,
            text=_results_html(),
            url="https://www.handelsregister.de/rp_web/sucheErgebnisse/welcome.xhtml?cid=1",
        )

    def close(self):
        pass


def test_portal_client_search_offline(monkeypatch):
    fake = _FakeSession()
    monkeypatch.setattr(portal.PortalClient, "_new_session", lambda self: fake)
    client = portal.PortalClient()
    result = client.search(
        {
            "q": "Deutsche Bahn",
            "mode": "all",
            "similar": False,
            "include_deleted": False,
            "register_type": "",
            "state": "",
            "court": "",
            "register_number": "",
            "legal_form": "",
            "plz": "",
            "city": "",
            "street": "",
            "page_size": 10,
        }
    )
    assert result["total_count"] == 14
    assert len(result["results"]) == 10
    assert [c[0] for c in fake.calls] == ["GET", "POST", "POST"]
    nav_data = fake.calls[1][2]
    assert nav_data["naviForm:erweiterteSucheLink"] == "naviForm:erweiterteSucheLink"
    assert nav_data["target"] == "erweiterteSucheLink"
    search_data = fake.calls[2][2]
    assert search_data["form:schlagwoerter"] == "Deutsche Bahn"
    assert search_data["form:ergebnisseProSeite_input"] == "10"
