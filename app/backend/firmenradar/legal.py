"""Heuristische Rechtsform-Erkennung aus dem Firmennamen (nur für Charts/Tags)."""
from __future__ import annotations

import re

# Reihenfolge ist wichtig: spezifischere Muster zuerst.
_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("GmbH & Co. KGaA", re.compile(r"\bGmbH\s*&\s*Co\.?\s*KGaA\b", re.I)),
    ("GmbH & Co. KG", re.compile(r"\bGmbH\s*&\s*Co\.?\s*KG\b", re.I)),
    ("UG (haftungsbeschränkt)", re.compile(r"\bUG\s*\(?haftungsbeschränkt\)?|\bUnternehmergesellschaft\b", re.I)),
    ("UG", re.compile(r"\bUG\b")),
    ("KGaA", re.compile(r"\bKGaA\b")),
    ("GmbH", re.compile(r"\bGmbH\b|\bmbH\b|Gesellschaft mit beschränkter Haftung", re.I)),
    ("AG", re.compile(r"\bAktiengesellschaft\b|\bAG\b")),
    ("SE", re.compile(r"\bSE\b|Europäische Gesellschaft", re.I)),
    ("eG", re.compile(r"\beG\b|\beingetragene Genossenschaft\b", re.I)),
    ("OHG", re.compile(r"\bOHG\b|Offene Handelsgesellschaft", re.I)),
    ("KG", re.compile(r"\bKG\b|Kommanditgesellschaft", re.I)),
    ("GbR", re.compile(r"\bGbR\b|Gesellschaft bürgerlichen Rechts", re.I)),
    ("PartG", re.compile(r"\bPartG\b|\bPartnerschaft\b", re.I)),
    ("e.V.", re.compile(r"\be\.?\s?V\.?(?:\s|$)|\beingetragener Verein\b", re.I)),
    ("e.K.", re.compile(r"\be\.?\s?K\.?(?:fm\.?)?(?:\s|$)|\bEinzelkaufmann\b|\bEinzelkauffrau\b", re.I)),
    ("Stiftung", re.compile(r"\bStiftung\b", re.I)),
    ("Körperschaft", re.compile(r"\bKörperschaft\b|\bAnstalt\s+öffentlichen\s+Rechts\b", re.I)),
    ("Verein", re.compile(r"\bVerein\b", re.I)),
]


def extract_legal_form(name: str, register_type: str = "") -> str:
    """Liefert eine kompakte Rechtsform-Kategorie für Auswertungen."""
    clean = re.sub(r"\s+", " ", (name or "").strip())
    for label, pattern in _PATTERNS:
        if pattern.search(clean):
            return label
    fallback = {
        "VR": "e.V.",
        "GnR": "eG",
        "PR": "PartG",
        "HRA": "HRA sonstige",
        "HRB": "HRB sonstige",
        "GsR": "GbR",
    }
    return fallback.get((register_type or "").upper(), "Sonstige")
