"""Zentrale Konfiguration für FirmenRadar (per Umgebungsvariablen überschreibbar)."""
from __future__ import annotations

import os
from pathlib import Path

VERSION = "2.0.0"

# Layout: .../backend/firmenradar/config.py -> APP_ROOT ist .../app (Repo) bzw. /opt/firmenradar (CT)
BASE_DIR = Path(__file__).resolve().parent
APP_ROOT = BASE_DIR.parent.parent

DATA_DIR = Path(os.environ.get("FR_DATA_DIR", "/var/lib/firmenradar"))
DB_PATH = Path(os.environ.get("FR_DB_PATH", str(DATA_DIR / "firmenradar.db")))
FRONTEND_DIST = Path(os.environ.get("FR_FRONTEND_DIST", str(APP_ROOT / "frontend" / "dist")))


def _int_env(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except ValueError:
        return default


# Bewusste Limits: Das Registerportal erlaubt max. 60 Abrufe/Stunde.
# Eine Live-Suche = 3 HTTP-Anfragen (Startseite, Navigation, Suche) -> Default 20 Suchen/h.
DEFAULT_QUOTA_PER_HOUR = max(1, min(60, _int_env("FR_QUOTA_PER_HOUR", 20)))
MAX_QUOTA_PER_HOUR = 60
DEFAULT_CACHE_TTL_HOURS = max(1, min(168, _int_env("FR_CACHE_TTL_HOURS", 24)))
DEFAULT_WATCH_INTERVAL_HOURS = max(1, min(168, _int_env("FR_WATCH_INTERVAL_HOURS", 24)))

PORTAL_BASE = os.environ.get("FR_PORTAL_BASE", "https://www.handelsregister.de")
PORTAL_TIMEOUT = float(os.environ.get("FR_PORTAL_TIMEOUT", "30"))
PORTAL_USER_AGENT = os.environ.get(
    "FR_PORTAL_USER_AGENT",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/15.5 Safari/605.1.15",
)

# Optionaler KI-Assistent (OpenAI-kompatibler Chat-Endpunkt, z. B. Ollama/OpenRouter/OpenAI)
LLM_BASE_URL = os.environ.get("FR_LLM_BASE_URL", "")
LLM_MODEL = os.environ.get("FR_LLM_MODEL", "")
LLM_API_KEY = os.environ.get("FR_LLM_API_KEY", "")
LLM_TIMEOUT = float(os.environ.get("FR_LLM_TIMEOUT", "45"))

SESSION_DAYS = 7
COOKIE_NAME = "fr_session"
COOKIE_SECURE = os.environ.get("FR_COOKIE_SECURE", "0") == "1"
