from __future__ import annotations

import pytest

from firmenradar import portal
from firmenradar.legal import extract_legal_form


@pytest.mark.parametrize(
    ("name", "register_type", "expected"),
    [
        ("Nordlicht Logistik GmbH", "HRB", "GmbH"),
        ("Bavaria Care Holding GmbH & Co. KG", "HRA", "GmbH & Co. KG"),
        ("Ostsee Windpark GmbH & Co. KGaA", "HRB", "GmbH & Co. KGaA"),
        ("Startup UG (haftungsbeschränkt)", "HRB", "UG (haftungsbeschränkt)"),
        ("Elbtal Solar AG", "HRB", "AG"),
        ("Neckar Technik Aktiengesellschaft", "HRB", "AG"),
        ("Alpenblick Bio eG", "GnR", "eG"),
        ("Donau Logistik KG", "HRA", "KG"),
        ("Kölner Dom Design OHG", "HRA", "OHG"),
        ("Campus Verein Berlin e.V.", "VR", "e.V."),
        ("Musterbau GbR", "GsR", "GbR"),
        ("Westfalen Handwerk PartG mbB", "PR", "PartG"),
        ("Bergischer Werkzeugbau e.K.", "HRA", "e.K."),
        ("Rheinland Energie SE", "HRB", "SE"),
        ("Ohne Rechtsform", "", "Sonstige"),
        ("Ohne Rechtsform", "HRB", "HRB sonstige"),
        ("Irgendwas Verein", "VR", "Verein"),
    ],
)
def test_extract_legal_form(name, register_type, expected):
    assert extract_legal_form(name, register_type) == expected


def test_meta_lists_loaded():
    assert len(portal.STATES) == 16
    assert "Bayern" in portal.STATES
    assert "HRA" in portal.REGISTER_TYPES
    assert len(portal.COURTS) >= 150
    assert len(portal.LEGAL_FORMS) >= 25
    assert "D3101" in portal.COURT_CODES
