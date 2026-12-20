"""Fachlogik: Suche, Cache, Quota, Änderungserkennung, Watchlist, Statistiken, Export."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

from . import config, db, demo, finance, intelligence, network, news, portal
from .db import get_int_setting, get_setting, load_json, parse_iso, set_setting, utcnow
from .legal import extract_legal_form

PORTAL_SEARCH_URL = config.PORTAL_BASE + "/rp_web/erweitertesuche/welcome.xhtml"
COMPANY_FIELDS = (
    "name",
    "seat",
    "state",
    "court",
    "register_number",
    "register_type",
    "status",
    "legal_form",
    "documents",
    "history",
)
CHANGE_FIELD_LABELS = {
    "name": "Firmenname",
    "seat": "Sitz",
    "state": "Bundesland",
    "court": "Registergericht",
    "register_number": "Registernummer",
    "register_type": "Registerart",
    "status": "Status",
    "legal_form": "Rechtsform",
    "documents": "Dokumente",
    "history": "Historie",
    "person_added": "Person hinzugefügt",
    "person_removed": "Person entfernt",
    "publication:capital": "Kapitalmaßnahme",
    "publication:kapital": "Kapitalmaßnahme",
    "publication:management": "Management",
    "publication:bekanntmachung": "Bekanntmachung",
    "publication:jahresabschluss": "Jahresabschluss",
    "publication:news": "News",
} 


class QuotaExceeded(Exception):
    def __init__(self, quota: dict[str, Any]):
        self.quota = quota
        super().__init__("Stunden-Quota für Portal-Abrufe ausgeschöpft.")


class SearchValidationError(ValueError):
    pass


# ── Quota ───────────────────────────────────────────────────────────────────

def _quota_status(conn: Any, now: datetime | None = None) -> dict[str, Any]:
    limit = max(1, min(config.MAX_QUOTA_PER_HOUR, get_int_setting(conn, "quota_per_hour", config.DEFAULT_QUOTA_PER_HOUR)))
    now = now or datetime.now(timezone.utc)
    cutoff = (now - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = conn.execute(
        "SELECT ts FROM api_requests WHERE kind = 'portal_search' AND ts >= ? ORDER BY ts ASC", (cutoff,)
    ).fetchall()
    used = len(rows)
    reset_at = None
    if rows:
        reset_at = (parse_iso(rows[0]["ts"]) + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "limit": limit,
        "used": used,
        "remaining": max(0, limit - used),
        "reset_at": reset_at,
        "window_minutes": 60,
    }


def quota_status() -> dict[str, Any]:
    with db.db() as conn:
        return _quota_status(conn)


# ── Parameter ───────────────────────────────────────────────────────────────

def normalize_params(payload: dict[str, Any]) -> dict[str, Any]:
    q = re.sub(r"\s+", " ", (payload.get("q") or "").strip())
    if not q:
        raise SearchValidationError("Bitte einen Suchbegriff (Firmenname oder Schlagwort) angeben.")
    if len(q) > 200:
        raise SearchValidationError("Der Suchbegriff darf höchstens 200 Zeichen lang sein.")

    mode = (payload.get("mode") or "all").strip().lower()
    if mode not in portal.MODES:
        raise SearchValidationError("Ungültiger Suchmodus (erlaubt: all, min, exact).")

    register_type = (payload.get("register_type") or "").strip().upper()
    if register_type and register_type not in portal.REGISTER_TYPES:
        raise SearchValidationError("Ungültige Registerart.")

    state = (payload.get("state") or "").strip()
    if state and state not in portal.STATES:
        raise SearchValidationError("Ungültiges Bundesland.")

    court = (payload.get("court") or "").strip()
    if court and court not in portal.COURT_CODES:
        raise SearchValidationError("Ungültiges Registergericht.")

    legal_form = (payload.get("legal_form") or "").strip()
    if legal_form and legal_form not in portal.LEGAL_FORM_CODES:
        raise SearchValidationError("Ungültige Rechtsform.")

    try:
        page_size = int(payload.get("page_size") or 100)
    except (TypeError, ValueError):
        page_size = 100
    if page_size not in portal.PAGE_SIZES:
        page_size = 100

    def text(key: str, max_len: int = 100) -> str:
        return (payload.get(key) or "").strip()[:max_len]

    return {
        "q": q,
        "mode": mode,
        "similar": bool(payload.get("similar")),
        "include_deleted": bool(payload.get("include_deleted")),
        "register_type": register_type,
        "state": state,
        "court": court,
        "register_number": text("register_number", 40),
        "legal_form": legal_form,
        "plz": text("plz", 20),
        "city": text("city"),
        "street": text("street", 150),
        "page_size": page_size,
    }


def cache_key(params: dict[str, Any]) -> str:
    canonical = json.dumps(params, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# ── Firmen-Helfer ───────────────────────────────────────────────────────────

def identity_key(court: str, register_number: str) -> str:
    return f"{(court or '').strip().casefold()}|{(register_number or '').strip().casefold()}"


def _fields_from_result(result: dict[str, Any]) -> dict[str, Any]:
    name = (result.get("name") or "").strip()
    register_type = (result.get("register_type") or "").strip().upper()
    return {
        "name": name,
        "seat": (result.get("seat") or "").strip(),
        "state": (result.get("state") or "").strip(),
        "court": (result.get("court") or "").strip(),
        "register_number": (result.get("register_number") or "").strip(),
        "register_type": register_type,
        "status": (result.get("status") or "").strip(),
        "legal_form": (result.get("legal_form") or extract_legal_form(name, register_type)).strip(),
        "documents": list(result.get("documents") or []),
        "history": list(result.get("history") or []),
    }


def _fields_of_row(row: Any) -> dict[str, Any]:
    return {
        "name": row["name"],
        "seat": row["seat"],
        "state": row["state"],
        "court": row["court"],
        "register_number": row["register_number"],
        "register_type": row["register_type"],
        "status": row["status"],
        "legal_form": row["legal_form"],
        "documents": load_json(row["documents_json"], []),
        "history": load_json(row["history_json"], []),
    }


def _fields_hash(fields: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(fields, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _value_to_text(value: Any) -> str:
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    return "" if value is None else str(value)


def _diff_fields(old: dict[str, Any], new: dict[str, Any]) -> list[tuple[str, str, str]]:
    changed: list[tuple[str, str, str]] = []
    for field in COMPANY_FIELDS:
        if old.get(field) != new.get(field):
            changed.append((field, _value_to_text(old.get(field)), _value_to_text(new.get(field))))
    return changed


def _company_to_dict(row: Any, watched: bool | None = None) -> dict[str, Any]:
    data = {
        "id": row["id"],
        "identity_key": row["identity_key"],
        "name": row["name"],
        "seat": row["seat"],
        "state": row["state"],
        "court": row["court"],
        "register_number": row["register_number"],
        "register_type": row["register_type"],
        "status": row["status"],
        "legal_form": row["legal_form"],
        "documents": load_json(row["documents_json"], []),
        "history": load_json(row["history_json"], []),
        "source_url": row["source_url"],
        "is_demo": bool(row["is_demo"]),
        "first_seen": row["first_seen"],
        "last_seen": row["last_seen"],
        "last_changed": row["last_changed"],
    }
    if watched is not None:
        data["watched"] = watched
    return data


def _watch_ids(conn: Any) -> set[int]:
    return {row["company_id"] for row in conn.execute("SELECT company_id FROM watchlist").fetchall()}


def _upsert_company(
    conn: Any, result: dict[str, Any], ts: str, *, is_demo: bool = False, source_url: str = PORTAL_SEARCH_URL
) -> tuple[int, bool, list[dict[str, Any]]]:
    fields = _fields_from_result(result)
    if not fields["name"] or not fields["court"] or not fields["register_number"]:
        raise portal.PortalFormatError("Treffer ohne Name/Gericht/Registernummer kann nicht gespeichert werden.")
    key = identity_key(fields["court"], fields["register_number"])
    existing = conn.execute("SELECT * FROM companies WHERE identity_key = ?", (key,)).fetchone()
    fields_json = json.dumps(fields, ensure_ascii=False, sort_keys=True)
    digest = _fields_hash(fields)

    if existing is None:
        cur = conn.execute(
            """INSERT INTO companies(identity_key, name, seat, state, court, register_number, register_type,
               status, legal_form, documents_json, history_json, source_url, is_demo, first_seen, last_seen, last_changed)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)""",
            (
                key,
                fields["name"],
                fields["seat"],
                fields["state"],
                fields["court"],
                fields["register_number"],
                fields["register_type"],
                fields["status"],
                fields["legal_form"],
                json.dumps(fields["documents"], ensure_ascii=False),
                json.dumps(fields["history"], ensure_ascii=False),
                source_url,
                1 if is_demo else 0,
                ts,
                ts,
            ),
        )
        company_id = cur.lastrowid
        conn.execute(
            "INSERT INTO company_snapshots(company_id, fetched_at, fields_hash, fields_json) VALUES (?, ?, ?, ?)",
            (company_id, ts, digest, fields_json),
        )
        return company_id, True, []

    old_fields = _fields_of_row(existing)
    changed = _fields_hash(old_fields) != digest
    new_is_demo = 1 if (existing["is_demo"] and is_demo) else 0
    conn.execute(
        """UPDATE companies SET name = ?, seat = ?, state = ?, court = ?, register_number = ?, register_type = ?,
           status = ?, legal_form = ?, documents_json = ?, history_json = ?, source_url = ?, is_demo = ?,
           last_seen = ?, last_changed = CASE WHEN ? = 1 THEN ? ELSE last_changed END
           WHERE id = ?""",
        (
            fields["name"],
            fields["seat"],
            fields["state"],
            fields["court"],
            fields["register_number"],
            fields["register_type"],
            fields["status"],
            fields["legal_form"],
            json.dumps(fields["documents"], ensure_ascii=False),
            json.dumps(fields["history"], ensure_ascii=False),
            source_url or existing["source_url"],
            new_is_demo,
            ts,
            1 if changed else 0,
            ts,
            existing["id"],
        ),
    )
    changes: list[dict[str, Any]] = []
    if changed:
        conn.execute(
            "INSERT INTO company_snapshots(company_id, fetched_at, fields_hash, fields_json) VALUES (?, ?, ?, ?)",
            (existing["id"], ts, digest, fields_json),
        )
        in_watch = conn.execute(
            "SELECT 1 FROM watchlist WHERE company_id = ? AND active = 1", (existing["id"],)
        ).fetchone()
        if in_watch:
            for field, old_value, new_value in _diff_fields(old_fields, fields):
                cur = conn.execute(
                    """INSERT INTO changes(company_id, detected_at, change_type, field, old_value, new_value, acknowledged)
                       VALUES (?, ?, ?, ?, ?, ?, 0)""",
                    (existing["id"], ts, field, field, old_value, new_value),
                )
                changes.append(
                    {
                        "id": cur.lastrowid,
                        "company_id": existing["id"],
                        "detected_at": ts,
                        "change_type": field,
                        "field": field,
                        "old_value": old_value,
                        "new_value": new_value,
                        "acknowledged": 0,
                    }
                )
    return existing["id"], False, changes


def _load_query_results(conn: Any, query_id: int) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT c.*, sr.rank AS result_rank FROM search_results sr
           JOIN companies c ON c.id = sr.company_id WHERE sr.query_id = ? ORDER BY sr.rank ASC""",
        (query_id,),
    ).fetchall()
    watched = _watch_ids(conn)
    out = []
    for row in rows:
        item = _company_to_dict(row, watched=row["id"] in watched)
        item["rank"] = row["result_rank"]
        out.append(item)
    return out


# ── Suche ───────────────────────────────────────────────────────────────────

def perform_search(
    payload: dict[str, Any],
    *,
    refresh: bool = False,
    source: str = "user",
    client: portal.PortalClient | None = None,
) -> dict[str, Any]:
    params = normalize_params(payload)
    refresh = bool(refresh or payload.get("refresh"))
    key = cache_key(params)
    params_json = json.dumps(params, ensure_ascii=False)
    now = datetime.now(timezone.utc)
    ts = now.strftime("%Y-%m-%dT%H:%M:%SZ")

    with db.db() as conn:
        ttl_hours = get_int_setting(conn, "cache_ttl_hours", config.DEFAULT_CACHE_TTL_HOURS)
        if not refresh:
            cached = conn.execute(
                "SELECT * FROM search_queries WHERE cache_key = ? AND source != 'demo' ORDER BY fetched_at DESC, id DESC LIMIT 1",
                (key,),
            ).fetchone()
            if cached is not None:
                try:
                    age = now - parse_iso(cached["fetched_at"])
                except ValueError:
                    age = timedelta(days=999)
                if age <= timedelta(hours=ttl_hours):
                    results = _load_query_results(conn, cached["id"])
                    conn.execute(
                        "INSERT INTO search_events(ts, q, params_json, cached, result_count, source) VALUES (?, ?, ?, 1, ?, ?)",
                        (ts, params["q"], params_json, cached["total_count"], source),
                    )
                    return {
                        "params": params,
                        "results": results,
                        "total_count": cached["total_count"],
                        "total_is_exact": True,
                        "cached": True,
                        "fetched_at": cached["fetched_at"],
                        "query_id": cached["id"],
                        "quota": _quota_status(conn, now),
                    }

        quota = _quota_status(conn, now)
        if quota["remaining"] <= 0:
            raise QuotaExceeded(quota)

    live_client = client or portal.PortalClient()
    started = time.monotonic()
    parsed: dict[str, Any] | None = None
    error: Exception | None = None
    try:
        parsed = live_client.search(params)
    except Exception as exc:  # PortalError oder unerwarteter Fehler
        error = exc
    duration_ms = int((time.monotonic() - started) * 1000)
    log_status = 200 if error is None else 0
    log_detail = (
        f"results={len(parsed.get('results', []))} total={parsed.get('total_count', 0)}" if error is None else str(error)[:300]
    )

    with db.db() as conn:
        conn.execute(
            "INSERT INTO api_requests(ts, kind, status, duration_ms, detail) VALUES (?, 'portal_search', ?, ?, ?)",
            (ts, log_status, duration_ms, log_detail),
        )
    if error is not None:
        if isinstance(error, portal.PortalError):
            raise error
        raise portal.PortalUnavailableError(f"Unerwarteter Fehler bei der Portalabfrage: {error}") from error

    assert parsed is not None
    results_raw = parsed.get("results", [])
    total_count = int(parsed.get("total_count", len(results_raw)))
    with db.db() as conn:
        cur = conn.execute(
            "INSERT INTO search_queries(cache_key, params_json, total_count, fetched_at, source) VALUES (?, ?, ?, ?, 'portal')",
            (key, params_json, total_count, ts),
        )
        query_id = cur.lastrowid
        for rank, raw in enumerate(results_raw):
            company_id, _, _ = _upsert_company(conn, raw, ts)
            conn.execute(
                "INSERT OR IGNORE INTO search_results(query_id, company_id, rank) VALUES (?, ?, ?)",
                (query_id, company_id, rank),
            )
        conn.execute(
            "INSERT INTO search_events(ts, q, params_json, cached, result_count, source) VALUES (?, ?, ?, 0, ?, ?)",
            (ts, params["q"], params_json, total_count, source),
        )
        results = _load_query_results(conn, query_id)
        return {
            "params": params,
            "results": results,
            "total_count": total_count,
            "total_is_exact": bool(parsed.get("total_is_exact", True)),
            "cached": False,
            "fetched_at": ts,
            "query_id": query_id,
            "quota": _quota_status(conn, now),
        }


# ── Firmenprofil & Notizen ──────────────────────────────────────────────────

def get_company(company_id: int) -> dict[str, Any] | None:
    with db.db() as conn:
        row = conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone()
        if row is None:
            return None
        watched = conn.execute("SELECT 1 FROM watchlist WHERE company_id = ?", (company_id,)).fetchone() is not None
        note_row = conn.execute("SELECT * FROM notes WHERE company_id = ?", (company_id,)).fetchone()
        watch = conn.execute("SELECT * FROM watchlist WHERE company_id = ?", (company_id,)).fetchone()
        changes = conn.execute(
            "SELECT * FROM changes WHERE company_id = ? ORDER BY detected_at DESC, id DESC LIMIT 100", (company_id,)
        ).fetchall()
        snapshots = conn.execute(
            "SELECT COUNT(*) AS c FROM company_snapshots WHERE company_id = ?", (company_id,)
        ).fetchone()["c"]
        data = _company_to_dict(row, watched=watched)
        data["note"] = note_row["note"] if note_row else ""
        data["tags"] = load_json(note_row["tags_json"], []) if note_row else []
        data["watch"] = dict(watch) if watch else None
        data["changes"] = [dict(c) for c in changes]
        data["snapshots"] = snapshots
        return data


def update_notes(company_id: int, note: str, tags: list[str] | None) -> dict[str, Any] | None:
    clean_tags: list[str] = []
    for tag in tags or []:
        t = re.sub(r"\s+", " ", str(tag)).strip()[:30]
        if t and t not in clean_tags:
            clean_tags.append(t)
        if len(clean_tags) >= 20:
            break
    note_clean = (note or "").strip()[:5000]
    with db.db() as conn:
        exists = conn.execute("SELECT 1 FROM companies WHERE id = ?", (company_id,)).fetchone()
        if not exists:
            return None
        conn.execute(
            """INSERT INTO notes(company_id, note, tags_json, updated_at) VALUES (?, ?, ?, ?)
               ON CONFLICT(company_id) DO UPDATE SET note = excluded.note, tags_json = excluded.tags_json, updated_at = excluded.updated_at""",
            (company_id, note_clean, json.dumps(clean_tags, ensure_ascii=False), utcnow()),
        )
    return get_company(company_id)


# ── Watchlist & Änderungen ──────────────────────────────────────────────────

def add_watchlist(company_id: int) -> dict[str, Any]:
    with db.db() as conn:
        row = conn.execute("SELECT id FROM companies WHERE id = ?", (company_id,)).fetchone()
        if row is None:
            raise LookupError("Unternehmen nicht gefunden.")
        interval_h = get_int_setting(conn, "watch_interval_hours", config.DEFAULT_WATCH_INTERVAL_HOURS)
        now = datetime.now(timezone.utc)
        next_check = (now + timedelta(hours=interval_h)).strftime("%Y-%m-%dT%H:%M:%SZ")
        conn.execute(
            "INSERT OR IGNORE INTO watchlist(company_id, created_at, last_checked_at, next_check_at, active) VALUES (?, ?, NULL, ?, 1)",
            (company_id, now.strftime("%Y-%m-%dT%H:%M:%SZ"), next_check),
        )
        watch = conn.execute("SELECT * FROM watchlist WHERE company_id = ?", (company_id,)).fetchone()
        return dict(watch)


def remove_watchlist(company_id: int) -> bool:
    with db.db() as conn:
        cur = conn.execute("DELETE FROM watchlist WHERE company_id = ?", (company_id,))
        return cur.rowcount > 0


def list_watchlist() -> list[dict[str, Any]]:
    with db.db() as conn:
        rows = conn.execute(
            """SELECT c.*, w.created_at AS w_created_at, w.last_checked_at AS w_last_checked_at,
                      w.next_check_at AS w_next_check_at, w.active AS w_active,
                      (SELECT COUNT(*) FROM changes ch WHERE ch.company_id = c.id AND ch.acknowledged = 0) AS changes_open,
                      (SELECT MAX(detected_at) FROM changes ch WHERE ch.company_id = c.id) AS last_change_at
               FROM watchlist w JOIN companies c ON c.id = w.company_id
               ORDER BY w.created_at DESC"""
        ).fetchall()
        out = []
        for row in rows:
            item = _company_to_dict(row, watched=True)
            item["watch"] = {
                "created_at": row["w_created_at"],
                "last_checked_at": row["w_last_checked_at"],
                "next_check_at": row["w_next_check_at"],
                "active": bool(row["w_active"]),
            }
            item["changes_open"] = row["changes_open"]
            item["last_change_at"] = row["last_change_at"]
            out.append(item)
        return out


def _record_watch_check(conn: Any, company_id: int, ok: bool = True) -> None:
    interval_h = get_int_setting(conn, "watch_interval_hours", config.DEFAULT_WATCH_INTERVAL_HOURS)
    now = datetime.now(timezone.utc)
    delay = timedelta(hours=interval_h if ok else 1)
    conn.execute(
        "UPDATE watchlist SET last_checked_at = ?, next_check_at = ? WHERE company_id = ?",
        (now.strftime("%Y-%m-%dT%H:%M:%SZ"), (now + delay).strftime("%Y-%m-%dT%H:%M:%SZ"), company_id),
    )


def check_watchlist_company(company_id: int, client: portal.PortalClient | None = None) -> dict[str, Any]:
    with db.db() as conn:
        row = conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone()
    if row is None:
        raise LookupError("Unternehmen nicht gefunden.")
    params = normalize_params(
        {
            "q": row["name"],
            "mode": "all",
            "include_deleted": True,
            "page_size": 100,
        }
    )
    started = utcnow()
    try:
        result = perform_search(params, refresh=True, source="watchlist", client=client)
    except QuotaExceeded:
        raise
    except Exception:
        with db.db() as conn:
            _record_watch_check(conn, company_id, ok=False)
        raise

    with db.db() as conn:
        key = identity_key(row["court"], row["register_number"])
        found = any(r.get("identity_key") == key for r in result["results"])
        changes = conn.execute(
            "SELECT * FROM changes WHERE company_id = ? AND detected_at >= ? ORDER BY id ASC",
            (company_id, started),
        ).fetchall()
        _record_watch_check(conn, company_id, ok=True)
        return {
            "company_id": company_id,
            "found": found,
            "changes": [dict(c) for c in changes],
            "checked_at": started,
            "quota": result["quota"],
        }


def process_watchlist_due(
    client: portal.PortalClient | None = None, max_items: int = 2
) -> list[dict[str, Any]]:
    now = utcnow()
    with db.db() as conn:
        due = conn.execute(
            """SELECT company_id FROM watchlist WHERE active = 1
               AND (next_check_at IS NULL OR next_check_at <= ?)
               ORDER BY next_check_at IS NOT NULL, next_check_at ASC LIMIT ?""",
            (now, max_items),
        ).fetchall()
    processed: list[dict[str, Any]] = []
    for row in due:
        company_id = row["company_id"]
        try:
            res = check_watchlist_company(company_id, client=client)
            processed.append({"company_id": company_id, "ok": True, "changes": len(res["changes"]), "found": res["found"]})
        except QuotaExceeded:
            processed.append({"company_id": company_id, "ok": False, "error": "quota"})
            break
        except Exception as exc:
            processed.append({"company_id": company_id, "ok": False, "error": str(exc)})
            with db.db() as conn:
                _record_watch_check(conn, company_id, ok=False)
    return processed


def _change_to_dict(row: Any) -> dict[str, Any]:
    d = {
        "id": row["id"],
        "company_id": row["company_id"],
        "detected_at": row["detected_at"],
        "change_type": row["change_type"],
        "field": row["field"],
        "old_value": row["old_value"],
        "new_value": row["new_value"],
        "acknowledged": bool(row["acknowledged"]),
    }
    if "company_name" in row.keys():
        d["company_name"] = row["company_name"]
    return d


def list_changes(limit: int = 100, unacknowledged_only: bool = False) -> list[dict[str, Any]]:
    limit = max(1, min(500, int(limit)))
    where = "WHERE ch.acknowledged = 0" if unacknowledged_only else ""
    with db.db() as conn:
        rows = conn.execute(
            f"""SELECT ch.*, c.name AS company_name FROM changes ch
                JOIN companies c ON c.id = ch.company_id {where}
                ORDER BY ch.detected_at DESC, ch.id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    return [_change_to_dict(r) for r in rows]


def acknowledge_change(change_id: int) -> bool:
    with db.db() as conn:
        cur = conn.execute("UPDATE changes SET acknowledged = 1 WHERE id = ?", (change_id,))
        return cur.rowcount > 0


def acknowledge_all_changes() -> int:
    with db.db() as conn:
        cur = conn.execute("UPDATE changes SET acknowledged = 1 WHERE acknowledged = 0")
        return cur.rowcount


# ── Statistiken ─────────────────────────────────────────────────────────────

def _cutoff(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")


def stats_overview(days: int = 30) -> dict[str, Any]:
    days = max(1, min(3650, int(days)))
    cutoff = _cutoff(days)
    with db.db() as conn:
        s = conn.execute(
            """SELECT COUNT(*) AS total, COALESCE(SUM(cached), 0) AS cached,
                      COALESCE(SUM(CASE WHEN cached = 0 THEN 1 ELSE 0 END), 0) AS live,
                      COALESCE(SUM(result_count), 0) AS summed_results
               FROM search_events WHERE ts >= ?""",
            (cutoff,),
        ).fetchone()
        companies_total = conn.execute("SELECT COUNT(*) AS c FROM companies").fetchone()["c"]
        companies_new = conn.execute("SELECT COUNT(*) AS c FROM companies WHERE first_seen >= ?", (cutoff,)).fetchone()["c"]
        watchlist_total = conn.execute("SELECT COUNT(*) AS c FROM watchlist").fetchone()["c"]
        changes_total = conn.execute("SELECT COUNT(*) AS c FROM changes").fetchone()["c"]
        changes_open = conn.execute("SELECT COUNT(*) AS c FROM changes WHERE acknowledged = 0").fetchone()["c"]
        requests_24h = conn.execute(
            "SELECT COUNT(*) AS total, COALESCE(SUM(CASE WHEN status = 200 THEN 1 ELSE 0 END), 0) AS ok FROM api_requests WHERE ts >= ?",
            (_cutoff(1),),
        ).fetchone()
        recent_changes = conn.execute(
            """SELECT ch.*, c.name AS company_name FROM changes ch JOIN companies c ON c.id = ch.company_id
               ORDER BY ch.detected_at DESC, ch.id DESC LIMIT 8"""
        ).fetchall()
        recent_searches = conn.execute(
            "SELECT * FROM search_events ORDER BY id DESC LIMIT 8"
        ).fetchall()
        top_terms = conn.execute(
            """SELECT q AS term, COUNT(*) AS count FROM search_events
               WHERE ts >= ? AND source != 'watchlist' AND q != ''
               GROUP BY lower(q) ORDER BY count DESC, term ASC LIMIT 8""",
            (cutoff,),
        ).fetchall()
        demo_seeded = get_setting(conn, "demo_seeded", "0") == "1"
        quota = _quota_status(conn)
    searches_total = int(s["total"])
    return {
        "range_days": days,
        "searches_total": searches_total,
        "searches_cached": int(s["cached"]),
        "searches_live": int(s["live"]),
        "cache_hit_rate": round((int(s["cached"]) / searches_total * 100), 1) if searches_total else 0.0,
        "summed_results": int(s["summed_results"]),
        "companies_total": companies_total,
        "companies_new": companies_new,
        "watchlist_total": watchlist_total,
        "changes_total": changes_total,
        "changes_open": changes_open,
        "quota": quota,
        "portal_requests_24h": int(requests_24h["total"]),
        "portal_errors_24h": int(requests_24h["total"]) - int(requests_24h["ok"]),
        "top_terms": [{"term": r["term"], "count": r["count"]} for r in top_terms],
        "recent_changes": [_change_to_dict(r) for r in recent_changes],
        "recent_searches": [
            {
                "id": r["id"], "ts": r["ts"], "q": r["q"], "cached": bool(r["cached"]),
                "result_count": r["result_count"], "source": r["source"],
            }
            for r in recent_searches
        ],
        "demo_seeded": demo_seeded,
    }


_BREAKDOWN_COLUMNS = {
    "state": ("state", 16, "Bundesland"),
    "court": ("court", 12, "Registergericht"),
    "register_type": ("register_type", 8, "Registerart"),
    "status": ("status", 10, "Status"),
    "legal_form": ("legal_form", 14, "Rechtsform"),
    "city": ("seat", 12, "Sitz"),
}


def stats_breakdown(dimension: str) -> dict[str, Any]:
    if dimension not in _BREAKDOWN_COLUMNS:
        raise SearchValidationError("Unbekannte Auswertungsdimension.")
    column, limit, label = _BREAKDOWN_COLUMNS[dimension]
    with db.db() as conn:
        rows = conn.execute(
            f"""SELECT COALESCE(NULLIF(TRIM({column}), ''), 'Unbekannt') AS label, COUNT(*) AS value
                FROM companies GROUP BY label ORDER BY value DESC, label ASC LIMIT ?""",
            (limit,),
        ).fetchall()
    return {
        "dimension": dimension,
        "title": label,
        "items": [{"label": r["label"], "value": r["value"]} for r in rows],
    }


def stats_timeseries(days: int = 30) -> dict[str, Any]:
    days = max(1, min(365, int(days)))
    today = datetime.now(timezone.utc).date()
    start_day = today - timedelta(days=days - 1)
    cutoff = start_day.strftime("%Y-%m-%dT00:00:00Z")
    dates = [(start_day + timedelta(days=i)).isoformat() for i in range(days)]
    with db.db() as conn:
        searches = {
            r["d"]: r for r in conn.execute(
                """SELECT substr(ts, 1, 10) AS d, COUNT(*) AS total,
                          SUM(CASE WHEN cached = 0 THEN 1 ELSE 0 END) AS live
                   FROM search_events WHERE ts >= ? GROUP BY d""",
                (cutoff,),
            ).fetchall()
        }
        new_companies = {
            r["d"]: r["c"]
            for r in conn.execute(
                "SELECT substr(first_seen, 1, 10) AS d, COUNT(*) AS c FROM companies WHERE first_seen >= ? GROUP BY d",
                (cutoff,),
            ).fetchall()
        }
        changes = {
            r["d"]: r["c"]
            for r in conn.execute(
                "SELECT substr(detected_at, 1, 10) AS d, COUNT(*) AS c FROM changes WHERE detected_at >= ? GROUP BY d",
                (cutoff,),
            ).fetchall()
        }
    series = []
    for d in dates:
        s = searches.get(d)
        series.append(
            {
                "date": d,
                "searches": int(s["total"]) if s else 0,
                "live_searches": int(s["live"] or 0) if s else 0,
                "companies_new": int(new_companies.get(d, 0)),
                "changes": int(changes.get(d, 0)),
            }
        )
    return {"range_days": days, "series": series}


def search_history(limit: int = 50) -> list[dict[str, Any]]:
    limit = max(1, min(500, int(limit)))
    with db.db() as conn:
        rows = conn.execute("SELECT * FROM search_events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [
        {
            "id": r["id"],
            "ts": r["ts"],
            "q": r["q"],
            "params": load_json(r["params_json"], {}),
            "cached": bool(r["cached"]),
            "result_count": r["result_count"],
            "source": r["source"],
        }
        for r in rows
    ]


# ── Einstellungen ───────────────────────────────────────────────────────────

def _llm_settings(conn: Any) -> dict[str, Any]:
    base_url = (get_setting(conn, "llm_base_url", "") or config.LLM_BASE_URL or "").strip().rstrip("/")
    model = (get_setting(conn, "llm_model", "") or config.LLM_MODEL or "").strip()
    api_key = (get_setting(conn, "llm_api_key", "") or config.LLM_API_KEY or "").strip()
    return {"base_url": base_url, "model": model, "api_key": api_key}


def _llm_public(conn: Any) -> dict[str, Any]:
    s = _llm_settings(conn)
    return {
        "base_url": s["base_url"],
        "model": s["model"],
        "configured": bool(s["base_url"] and s["model"]),
        "has_api_key": bool(s["api_key"]),
        "api_key_masked": "••••••••" if s["api_key"] else "",
    }


def get_settings() -> dict[str, Any]:
    with db.db() as conn:
        return {
            "quota_per_hour": get_int_setting(conn, "quota_per_hour", config.DEFAULT_QUOTA_PER_HOUR),
            "cache_ttl_hours": get_int_setting(conn, "cache_ttl_hours", config.DEFAULT_CACHE_TTL_HOURS),
            "watch_interval_hours": get_int_setting(conn, "watch_interval_hours", config.DEFAULT_WATCH_INTERVAL_HOURS),
            "demo_seeded": get_setting(conn, "demo_seeded", "0") == "1",
            "max_quota_per_hour": config.MAX_QUOTA_PER_HOUR,
            "llm": _llm_public(conn),
            "financial_field_labels": finance.FIELD_LABELS,
            "version": config.VERSION,
        }


def update_settings(payload: dict[str, Any]) -> dict[str, Any]:
    with db.db() as conn:
        if payload.get("quota_per_hour") is not None:
            try:
                value = int(payload["quota_per_hour"])
            except (TypeError, ValueError):
                raise SearchValidationError("Quota muss eine Zahl sein.")
            if not 1 <= value <= config.MAX_QUOTA_PER_HOUR:
                raise SearchValidationError(
                    f"Quota muss zwischen 1 und {config.MAX_QUOTA_PER_HOUR} liegen (Nutzungsordnung: max. 60 Abrufe/Stunde)."
                )
            set_setting(conn, "quota_per_hour", value)
        if payload.get("cache_ttl_hours") is not None:
            try:
                value = int(payload["cache_ttl_hours"])
            except (TypeError, ValueError):
                raise SearchValidationError("Cache-TTL muss eine Zahl sein.")
            if not 1 <= value <= 168:
                raise SearchValidationError("Cache-TTL muss zwischen 1 und 168 Stunden liegen.")
            set_setting(conn, "cache_ttl_hours", value)
        if payload.get("watch_interval_hours") is not None:
            try:
                value = int(payload["watch_interval_hours"])
            except (TypeError, ValueError):
                raise SearchValidationError("Watchlist-Intervall muss eine Zahl sein.")
            if not 1 <= value <= 168:
                raise SearchValidationError("Watchlist-Intervall muss zwischen 1 und 168 Stunden liegen.")
            set_setting(conn, "watch_interval_hours", value)
            now = datetime.now(timezone.utc)
            conn.execute(
                "UPDATE watchlist SET next_check_at = ?",
                ((now + timedelta(hours=value)).strftime("%Y-%m-%dT%H:%M:%SZ"),),
            )
        if payload.get("llm_base_url") is not None:
            value = str(payload["llm_base_url"]).strip().rstrip("/")
            if value and not re.match(r"^https?://", value):
                raise SearchValidationError("LLM-Base-URL muss mit http:// oder https:// beginnen.")
            if len(value) > 300:
                raise SearchValidationError("LLM-Base-URL ist zu lang.")
            set_setting(conn, "llm_base_url", value)
        if payload.get("llm_model") is not None:
            value = str(payload["llm_model"]).strip()
            if len(value) > 150:
                raise SearchValidationError("LLM-Modellname ist zu lang.")
            set_setting(conn, "llm_model", value)
        if payload.get("clear_llm_api_key"):
            set_setting(conn, "llm_api_key", "")
        elif payload.get("llm_api_key"):
            value = str(payload["llm_api_key"]).strip()
            if len(value) > 500:
                raise SearchValidationError("LLM-API-Key ist zu lang.")
            set_setting(conn, "llm_api_key", value)
    return get_settings()


def system_status() -> dict[str, Any]:
    with db.db() as conn:
        quota = _quota_status(conn)
        counts = {
            "companies": conn.execute("SELECT COUNT(*) AS c FROM companies").fetchone()["c"],
            "watchlist": conn.execute("SELECT COUNT(*) AS c FROM watchlist").fetchone()["c"],
            "changes_open": conn.execute("SELECT COUNT(*) AS c FROM changes WHERE acknowledged = 0").fetchone()["c"],
            "financial_statements": conn.execute("SELECT COUNT(*) AS c FROM financial_statements").fetchone()["c"],
            "relations": conn.execute("SELECT COUNT(*) AS c FROM company_relations").fetchone()["c"],
            "people": conn.execute("SELECT COUNT(*) AS c FROM company_people").fetchone()["c"],
            "publications": conn.execute("SELECT COUNT(*) AS c FROM publications").fetchone()["c"],
            "insights_open": conn.execute("SELECT COUNT(*) AS c FROM insights WHERE read_at IS NULL").fetchone()["c"],
        }
        last_req = conn.execute(
            "SELECT ts, status, duration_ms, detail FROM api_requests ORDER BY id DESC LIMIT 1"
        ).fetchone()
        try:
            db_bytes = config.DB_PATH.stat().st_size
        except OSError:
            db_bytes = 0
        return {
            "version": config.VERSION,
            "quota": quota,
            "counts": counts,
            "db_bytes": db_bytes,
            "last_portal_request": dict(last_req) if last_req else None,
            "portal_base": config.PORTAL_BASE,
            "demo_seeded": get_setting(conn, "demo_seeded", "0") == "1",
        }


# ── Export ──────────────────────────────────────────────────────────────────

def export_data(kind: str, fmt: str = "csv") -> tuple[str, str, list[dict[str, Any]]]:
    """Liefert (filename, mimetype, items)."""
    if kind not in ("companies", "watchlist", "changes"):
        raise SearchValidationError("Unbekannter Export-Typ.")
    if fmt not in ("csv", "json"):
        raise SearchValidationError("Unbekanntes Export-Format.")
    with db.db() as conn:
        if kind == "companies":
            rows = conn.execute("SELECT * FROM companies ORDER BY name COLLATE NOCASE").fetchall()
            items = []
            for row in rows:
                item = _company_to_dict(row)
                item["identity_key"] = row["identity_key"]
                items.append(item)
        elif kind == "watchlist":
            items = list_watchlist()
        else:
            items = list_changes(limit=500)
    return f"firmenradar-{kind}.{fmt}", ("text/csv; charset=utf-8" if fmt == "csv" else "application/json"), items


def items_to_csv(items: list[dict[str, Any]]) -> str:
    if not items:
        return ""
    fieldnames: list[str] = []
    for item in items:
        for key in item.keys():
            if key not in fieldnames:
                fieldnames.append(key)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for item in items:
        row = {}
        for key in fieldnames:
            value = item.get(key)
            row[key] = json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else value
        writer.writerow(row)
    return buffer.getvalue()


# ── Demo ────────────────────────────────────────────────────────────────────

def seed_demo() -> dict:
    return demo.seed_demo()


def clear_demo() -> dict:
    demo.clear_demo()
    return {"cleared": True}


# ═══════════════════════════════════════════════════════════════════════════
#  Firmenprofil 2.0: Finanzen, Netzwerk, Publikationen, Deep Dive, Insights
# ═══════════════════════════════════════════════════════════════════════════

PUBLICATION_CATEGORIES = [
    {"value": "jahresabschluss", "label": "Jahresabschluss"},
    {"value": "bekanntmachung", "label": "Bekanntmachung"},
    {"value": "kapital", "label": "Kapitalmaßnahme"},
    {"value": "management", "label": "Management / Personalie"},
    {"value": "news", "label": "News"},
    {"value": "sonstiges", "label": "Sonstiges"},
]
PUBLICATION_CATEGORY_VALUES = {c["value"] for c in PUBLICATION_CATEGORIES}
INSIGHT_CATEGORY_LABELS = {
    "finance": "Finanzen",
    "monitoring": "Monitoring",
    "change": "Veränderung",
    "network": "Netzwerk",
    "publication": "Publikation",
    "system": "System",
}
INSIGHT_CATEGORIES = [{"value": k, "label": v} for k, v in INSIGHT_CATEGORY_LABELS.items()]


def list_companies(q: str = "", limit: int = 200) -> list[dict[str, Any]]:
    limit = max(1, min(500, int(limit or 200)))
    term = (q or "").strip()
    with db.db() as conn:
        if term:
            like = f"%{term}%"
            rows = conn.execute(
                """SELECT * FROM companies WHERE name LIKE ? OR seat LIKE ? OR register_number LIKE ?
                   ORDER BY name COLLATE NOCASE LIMIT ?""",
                (like, like, like, limit),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM companies ORDER BY name COLLATE NOCASE LIMIT ?", (limit,)).fetchall()
        watched = _watch_ids(conn)
        return [_company_to_dict(r, watched=r["id"] in watched) for r in rows]


# ── Finanzen ────────────────────────────────────────────────────────────────

_FIN_DB_FIELDS = (
    "revenue", "ebit", "ebitda", "net_income", "equity", "total_assets",
    "current_assets", "current_liabilities", "cash", "receivables", "inventory", "employees",
)


def _stmt_row_to_dict(row: Any) -> dict[str, Any]:
    item = dict(row)
    item["is_demo"] = bool(item.get("is_demo"))
    return item


def _financials_from_conn(conn: Any, company_id: int) -> dict[str, Any] | None:
    exists = conn.execute("SELECT 1 FROM companies WHERE id = ?", (company_id,)).fetchone()
    if exists is None:
        return None
    rows = conn.execute(
        "SELECT * FROM financial_statements WHERE company_id = ? ORDER BY year ASC", (company_id,)
    ).fetchall()
    return finance.build_financials([_stmt_row_to_dict(r) for r in rows])


def get_financials(company_id: int) -> dict[str, Any] | None:
    with db.db() as conn:
        return _financials_from_conn(conn, company_id)


def _upsert_stmt_conn(conn: Any, company_id: int, item: dict[str, Any], *, is_demo: bool = False) -> None:
    now = utcnow()
    values = [company_id, item["year"]] + [item.get(f) for f in _FIN_DB_FIELDS] + [
        item.get("source", ""), item.get("source_url", ""), item.get("notes", ""),
        1 if is_demo else 0, now, now,
    ]
    placeholders = ", ".join("?" for _ in values)
    cols = ", ".join(["company_id", "year", *_FIN_DB_FIELDS, "source", "source_url", "notes", "is_demo", "created_at", "updated_at"])
    updates = ", ".join(f"{f} = excluded.{f}" for f in [*_FIN_DB_FIELDS, "source", "source_url", "notes", "is_demo", "updated_at"])
    conn.execute(
        f"INSERT INTO financial_statements({cols}) VALUES ({placeholders}) "
        f"ON CONFLICT(company_id, year) DO UPDATE SET {updates}",
        values,
    )


def upsert_financial_statement(company_id: int, payload: dict[str, Any]) -> dict[str, Any] | None:
    try:
        item = finance.normalize_statement(payload)
    except finance.FinanceImportError as exc:
        raise SearchValidationError(str(exc)) from exc
    with db.db() as conn:
        if conn.execute("SELECT 1 FROM companies WHERE id = ?", (company_id,)).fetchone() is None:
            return None
        _upsert_stmt_conn(conn, company_id, item, is_demo=bool(payload.get("is_demo")))
    generate_company_insights(company_id)
    return get_financials(company_id)


def import_financial_statements(company_id: int, fmt: str, data: Any) -> dict[str, Any] | None:
    fmt_norm = (fmt or "csv").strip().lower()
    try:
        if fmt_norm == "csv":
            items = finance.parse_csv(str(data or ""))
        elif fmt_norm == "json":
            items = finance.parse_json(data)
        else:
            raise SearchValidationError("Import-Format muss 'csv' oder 'json' sein.")
    except finance.FinanceImportError as exc:
        raise SearchValidationError(str(exc)) from exc
    deduped: dict[int, dict[str, Any]] = {}
    for item in items:
        deduped[int(item["year"])] = item
    with db.db() as conn:
        if conn.execute("SELECT 1 FROM companies WHERE id = ?", (company_id,)).fetchone() is None:
            return None
        for item in deduped.values():
            _upsert_stmt_conn(conn, company_id, item, is_demo=False)
    generate_company_insights(company_id)
    financials = get_financials(company_id)
    return {
        "imported": len(deduped),
        "years": sorted(deduped),
        "financials": financials,
    }


def delete_financial_statement(company_id: int, year: int) -> bool:
    with db.db() as conn:
        cur = conn.execute(
            "DELETE FROM financial_statements WHERE company_id = ? AND year = ?", (company_id, int(year))
        )
        removed = cur.rowcount > 0
    if removed:
        generate_company_insights(company_id)
    return removed


def financials_overview() -> dict[str, Any]:
    with db.db() as conn:
        rows = conn.execute(
            """SELECT c.*, fs.id AS fs_id FROM companies c
               JOIN (SELECT DISTINCT company_id FROM financial_statements) x ON x.company_id = c.id
               JOIN financial_statements fs ON fs.company_id = c.id AND fs.year = (
                   SELECT MAX(year) FROM financial_statements WHERE company_id = c.id
               )
               ORDER BY c.name COLLATE NOCASE"""
        ).fetchall()
        watched = _watch_ids(conn)
        items = []
        statements_total = conn.execute("SELECT COUNT(*) AS c FROM financial_statements").fetchone()["c"]
        quadrant_counts: dict[str, int] = {}
        risk_counts = {"low": 0, "medium": 0, "high": 0, "unknown": 0}
        for row in rows:
            company = _company_to_dict(row, watched=row["id"] in watched)
            fin = _financials_from_conn(conn, row["id"]) or {}
            q = fin.get("quadrant")
            r = fin.get("risk") or {}
            if q:
                quadrant_counts[q["key"]] = quadrant_counts.get(q["key"], 0) + 1
            level = r.get("level", "unknown")
            risk_counts[level if level in risk_counts else "unknown"] += 1
            items.append(
                {
                    "company": company,
                    "latest": fin.get("latest"),
                    "quadrant": q,
                    "risk": r,
                    "available_years": fin.get("available_years", []),
                    "employee_insight": fin.get("employee_insight"),
                }
            )
    return {
        "items": items,
        "summary": {
            "companies_with_data": len(items),
            "statements_total": statements_total,
            "quadrant_counts": quadrant_counts,
            "risk_counts": risk_counts,
        },
        "thresholds": {"equity": finance.EQUITY_THRESHOLD, "margin": finance.MARGIN_THRESHOLD},
        "field_labels": finance.FIELD_LABELS,
    }


# ── Netzwerk ────────────────────────────────────────────────────────────────

def _companies_light(conn: Any) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT id, name, seat, state, status, legal_form, register_type, register_number, is_demo FROM companies ORDER BY name COLLATE NOCASE"
    ).fetchall()
    return [dict(r) for r in rows]


def _relation_to_dict(row: Any) -> dict[str, Any]:
    data = dict(row)
    data["is_demo"] = bool(data.get("is_demo"))
    data["relation_label"] = network.RELATION_LABELS.get(data.get("relation_type", "other"), "Verbunden")
    data["display_name"] = data.get("related_company_name") or data.get("related_name") or ""
    return data


def _fetch_relations(conn: Any) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT r.*, c.name AS company_name, rc.name AS related_company_name
           FROM company_relations r
           JOIN companies c ON c.id = r.company_id
           LEFT JOIN companies rc ON rc.id = r.related_company_id
           ORDER BY r.id ASC"""
    ).fetchall()
    return [_relation_to_dict(r) for r in rows]


def _person_to_dict(row: Any) -> dict[str, Any]:
    data = dict(row)
    data["is_demo"] = bool(data.get("is_demo"))
    return data


def _fetch_people(conn: Any) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT p.*, c.name AS company_name FROM company_people p
           JOIN companies c ON c.id = p.company_id ORDER BY p.id ASC"""
    ).fetchall()
    return [_person_to_dict(r) for r in rows]


def _network_graph_from_conn(conn: Any, company_id: int | None = None, depth: int = 2) -> dict[str, Any]:
    companies = _companies_light(conn)
    relations = _fetch_relations(conn)
    people = _fetch_people(conn)
    depth = max(1, min(4, int(depth or 2)))
    return network.build_graph(companies, relations, people, focus_company_id=company_id, depth=depth)


def get_company_network(company_id: int, depth: int = 2) -> dict[str, Any] | None:
    with db.db() as conn:
        if conn.execute("SELECT 1 FROM companies WHERE id = ?", (company_id,)).fetchone() is None:
            return None
        graph = _network_graph_from_conn(conn, company_id=company_id, depth=depth)
        relations = _fetch_relations(conn)
        people = _fetch_people(conn)
        related = []
        for rel in relations:
            if rel["company_id"] == company_id:
                rel = dict(rel)
                rel["direction"] = "outgoing"
                rel["other_company_id"] = rel.get("related_company_id")
                rel["other_name"] = rel.get("display_name", "")
                related.append(rel)
            elif rel.get("related_company_id") == company_id:
                rel = dict(rel)
                rel["direction"] = "incoming"
                rel["other_company_id"] = rel.get("company_id")
                rel["other_name"] = rel.get("company_name", "")
                related.append(rel)
        own_people = [p for p in people if p["company_id"] == company_id]
        return {
            "company_id": company_id,
            "graph": graph,
            "relations": related,
            "people": own_people,
        }


def get_network_overview(company_id: int | None = None, depth: int = 2) -> dict[str, Any]:
    if company_id is not None:
        data = get_company_network(company_id, depth=depth)
        if data is None:
            raise LookupError("Unternehmen nicht gefunden.")
    else:
        with db.db() as conn:
            graph = _network_graph_from_conn(conn, company_id=None)
            relations = _fetch_relations(conn)
            people = _fetch_people(conn)
            companies = _companies_light(conn)
        data = {"company_id": None, "graph": graph, "relations": relations, "people": people}
    data["companies"] = list_companies(limit=500)
    data["relation_types"] = network.RELATION_TYPES
    data["person_roles"] = network.PERSON_ROLES
    return data


def add_relation(company_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    relation_type = (payload.get("relation_type") or "other").strip().lower()
    if relation_type not in network.RELATION_VALUES:
        raise SearchValidationError("Ungültiger Beziehungstyp.")
    related_id = payload.get("related_company_id")
    if related_id in ("", None):
        related_id = None
    else:
        try:
            related_id = int(related_id)
        except (TypeError, ValueError) as exc:
            raise SearchValidationError("Ungültige Ziel-Firma.") from exc
    if related_id == company_id:
        raise SearchValidationError("Ein Unternehmen kann nicht mit sich selbst verknüpft werden.")
    share = finance.parse_number(payload.get("share_percent"))
    if share is not None and not 0 <= share <= 100:
        raise SearchValidationError("Beteiligung muss zwischen 0 und 100 % liegen.")
    notes = str(payload.get("notes") or "").strip()[:2000]
    since = str(payload.get("since") or "").strip()[:40]
    with db.db() as conn:
        if conn.execute("SELECT 1 FROM companies WHERE id = ?", (company_id,)).fetchone() is None:
            raise LookupError("Unternehmen nicht gefunden.")
        related_name = str(payload.get("related_name") or "").strip()[:250]
        if related_id is not None:
            target = conn.execute("SELECT id, name FROM companies WHERE id = ?", (related_id,)).fetchone()
            if target is None:
                raise SearchValidationError("Ziel-Unternehmen nicht gefunden.")
            related_name = target["name"]
        else:
            if not related_name:
                raise SearchValidationError("Bitte Ziel-Unternehmen wählen oder einen Namen angeben.")
            match = conn.execute(
                "SELECT id, name FROM companies WHERE lower(name) = lower(?) LIMIT 1", (related_name,)
            ).fetchone()
            if match is not None and match["id"] != company_id:
                related_id = match["id"]
                related_name = match["name"]
        cur = conn.execute(
            """INSERT INTO company_relations(company_id, related_company_id, related_name, relation_type,
               share_percent, since, notes, is_demo, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?)""",
            (company_id, related_id, related_name, relation_type, share, since, notes, utcnow()),
        )
        rel_id = cur.lastrowid
        row = conn.execute(
            """SELECT r.*, c.name AS company_name, rc.name AS related_company_name
               FROM company_relations r JOIN companies c ON c.id = r.company_id
               LEFT JOIN companies rc ON rc.id = r.related_company_id WHERE r.id = ?""",
            (rel_id,),
        ).fetchone()
        return _relation_to_dict(row)


def delete_relation(relation_id: int) -> bool:
    with db.db() as conn:
        cur = conn.execute("DELETE FROM company_relations WHERE id = ?", (int(relation_id),))
        return cur.rowcount > 0


def add_person(company_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    name = re.sub(r"\s+", " ", str(payload.get("name") or "")).strip()[:150]
    if not name:
        raise SearchValidationError("Bitte Namen der Schlüsselperson angeben.")
    role = str(payload.get("role") or "Geschäftsführung").strip()[:80]
    if role not in network.PERSON_ROLES:
        role = "Sonstige"
    since = str(payload.get("since") or "").strip()[:40]
    until = str(payload.get("until") or "").strip()[:40]
    notes = str(payload.get("notes") or "").strip()[:1000]
    now = utcnow()
    with db.db() as conn:
        company = conn.execute("SELECT id, name FROM companies WHERE id = ?", (company_id,)).fetchone()
        if company is None:
            raise LookupError("Unternehmen nicht gefunden.")
        existing = conn.execute(
            """SELECT 1 FROM company_people WHERE company_id = ? AND lower(name) = lower(?)
               AND lower(role) = lower(?) AND (until = '' OR until IS NULL)""",
            (company_id, name, role),
        ).fetchone()
        if existing:
            raise SearchValidationError("Diese Person ist in dieser Rolle bereits erfasst.")
        cur = conn.execute(
            """INSERT INTO company_people(company_id, name, role, since, until, notes, is_demo, created_at)
               VALUES (?, ?, ?, ?, ?, ?, 0, ?)""",
            (company_id, name, role, since, until, notes, now),
        )
        person_id = cur.lastrowid
        conn.execute(
            """INSERT INTO changes(company_id, detected_at, change_type, field, old_value, new_value, acknowledged)
               VALUES (?, ?, 'management', 'person_added', '', ?, 0)""",
            (company_id, now, f"{name} ({role})"),
        )
        row = conn.execute(
            "SELECT p.*, c.name AS company_name FROM company_people p JOIN companies c ON c.id = p.company_id WHERE p.id = ?",
            (person_id,),
        ).fetchone()
        result = _person_to_dict(row)
    generate_company_insights(company_id)
    return result


def delete_person(person_id: int) -> bool:
    with db.db() as conn:
        row = conn.execute("SELECT * FROM company_people WHERE id = ?", (int(person_id),)).fetchone()
        if row is None:
            return False
        conn.execute(
            """INSERT INTO changes(company_id, detected_at, change_type, field, old_value, new_value, acknowledged)
               VALUES (?, ?, 'management', 'person_removed', ?, '', 0)""",
            (row["company_id"], utcnow(), f"{row['name']} ({row['role']})"),
        )
        cur = conn.execute("DELETE FROM company_people WHERE id = ?", (int(person_id),))
        company_id = row["company_id"]
    if cur.rowcount > 0:
        generate_company_insights(company_id)
    return cur.rowcount > 0


def find_network_path(from_id: int, to_id: int) -> dict[str, Any]:
    with db.db() as conn:
        for cid in (from_id, to_id):
            if conn.execute("SELECT 1 FROM companies WHERE id = ?", (int(cid),)).fetchone() is None:
                raise LookupError("Start- oder Zielunternehmen nicht gefunden.")
        graph = _network_graph_from_conn(conn, company_id=None)
    return network.shortest_path(graph, from_id, to_id)


# ── Publikationen & News ────────────────────────────────────────────────────

def _publication_to_dict(row: Any) -> dict[str, Any]:
    data = dict(row)
    data["is_demo"] = bool(data.get("is_demo"))
    return data


def list_publications(company_id: int | None = None, limit: int = 200) -> list[dict[str, Any]]:
    limit = max(1, min(500, int(limit or 200)))
    with db.db() as conn:
        if company_id is not None:
            rows = conn.execute(
                """SELECT p.*, c.name AS company_name FROM publications p JOIN companies c ON c.id = p.company_id
                   WHERE p.company_id = ? ORDER BY COALESCE(NULLIF(p.pub_date, ''), p.created_at) DESC, p.id DESC LIMIT ?""",
                (company_id, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """SELECT p.*, c.name AS company_name FROM publications p JOIN companies c ON c.id = p.company_id
                   ORDER BY COALESCE(NULLIF(p.pub_date, ''), p.created_at) DESC, p.id DESC LIMIT ?""",
                (limit,),
            ).fetchall()
    return [_publication_to_dict(r) for r in rows]


def add_publication(company_id: int, payload: dict[str, Any], *, is_demo: bool = False) -> dict[str, Any]:
    category = (payload.get("category") or "sonstiges").strip().lower()
    if category not in PUBLICATION_CATEGORY_VALUES:
        raise SearchValidationError("Ungültige Publikationskategorie.")
    title = re.sub(r"\s+", " ", str(payload.get("title") or "")).strip()[:300]
    if not title:
        raise SearchValidationError("Bitte einen Titel angeben.")
    pub_date = str(payload.get("pub_date") or "").strip()[:40]
    if not pub_date:
        pub_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    source = str(payload.get("source") or "").strip()[:120]
    url = str(payload.get("url") or "").strip()[:1000]
    summary = str(payload.get("summary") or "").strip()[:2000]
    now = utcnow()
    with db.db() as conn:
        company = conn.execute("SELECT id, name FROM companies WHERE id = ?", (company_id,)).fetchone()
        if company is None:
            raise LookupError("Unternehmen nicht gefunden.")
        cur = conn.execute(
            """INSERT INTO publications(company_id, pub_date, category, title, source, url, summary, is_demo, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (company_id, pub_date, category, title, source, url, summary, 1 if is_demo else 0, now),
        )
        pub_id = cur.lastrowid
        if not is_demo and category in ("kapital", "management"):
            conn.execute(
                """INSERT INTO changes(company_id, detected_at, change_type, field, old_value, new_value, acknowledged)
                   VALUES (?, ?, ?, ?, '', ?, 0)""",
                (company_id, now, category, f"publication:{category}", title),
            )
        row = conn.execute(
            "SELECT p.*, c.name AS company_name FROM publications p JOIN companies c ON c.id = p.company_id WHERE p.id = ?",
            (pub_id,),
        ).fetchone()
        result = _publication_to_dict(row)
    if not is_demo:
        generate_company_insights(company_id)
    return result


def delete_publication(publication_id: int) -> bool:
    with db.db() as conn:
        cur = conn.execute("DELETE FROM publications WHERE id = ?", (int(publication_id),))
        return cur.rowcount > 0


def refresh_news(company_id: int, fetcher: Any = None) -> dict[str, Any]:
    with db.db() as conn:
        company = conn.execute("SELECT id, name FROM companies WHERE id = ?", (company_id,)).fetchone()
        if company is None:
            return {"added": 0, "fetched": 0, "error": "Unternehmen nicht gefunden.", "publications": []}
    try:
        fetch_fn = fetcher or news.fetch_news
        items = fetch_fn(company["name"])
    except Exception as exc:  # News-Fehler dürfen die App nie blockieren
        return {
            "added": 0,
            "fetched": 0,
            "error": str(exc),
            "publications": list_publications(company_id),
        }
    added = 0
    now = utcnow()
    with db.db() as conn:
        existing = conn.execute(
            "SELECT title, url FROM publications WHERE company_id = ?", (company_id,)
        ).fetchall()
        seen_titles = {(r["title"] or "").casefold() for r in existing}
        seen_urls = {(r["url"] or "").strip() for r in existing if r["url"]}
        for item in items or []:
            title = re.sub(r"\s+", " ", str(item.get("title") or "")).strip()[:300]
            url = str(item.get("url") or "").strip()[:1000]
            if not title or title.casefold() in seen_titles or (url and url in seen_urls):
                continue
            conn.execute(
                """INSERT INTO publications(company_id, pub_date, category, title, source, url, summary, is_demo, created_at)
                   VALUES (?, ?, 'news', ?, ?, ?, ?, 0, ?)""",
                (
                    company_id,
                    str(item.get("pub_date") or "").strip()[:40],
                    title,
                    str(item.get("source") or "Google News").strip()[:120],
                    url,
                    str(item.get("summary") or "").strip()[:2000],
                    now,
                ),
            )
            seen_titles.add(title.casefold())
            if url:
                seen_urls.add(url)
            added += 1
    return {
        "added": added,
        "fetched": len(items or []),
        "error": None,
        "publications": list_publications(company_id),
    }


# ── Intelligente Suche & Lookalikes ─────────────────────────────────────────

def interpret_search(text: str) -> dict[str, Any]:
    parsed = intelligence.parse_natural_query(text)
    params = dict(parsed["params"])
    if params.get("state") and params["state"] not in portal.STATES:
        params["state"] = ""
    if params.get("register_type") and params["register_type"] not in portal.REGISTER_TYPES:
        params["register_type"] = ""
    if params.get("legal_form") and params["legal_form"] not in portal.LEGAL_FORM_CODES:
        params["legal_form"] = ""
    return {**parsed, "params": params}


def find_lookalikes(company_id: int, limit: int = 12) -> dict[str, Any] | None:
    limit = max(1, min(50, int(limit or 12)))
    with db.db() as conn:
        base_row = conn.execute("SELECT * FROM companies WHERE id = ?", (company_id,)).fetchone()
        if base_row is None:
            return None
        base = dict(base_row)
        rows = conn.execute("SELECT * FROM companies WHERE id != ? ORDER BY name COLLATE NOCASE", (company_id,)).fetchall()
        watched = _watch_ids(conn)
        scored = []
        for row in rows:
            cand = _company_to_dict(row, watched=row["id"] in watched)
            score, reasons = intelligence.lookalike_score(base, cand)
            if score > 0:
                cand["lookalike_score"] = score
                cand["reasons"] = reasons
                scored.append(cand)
    scored.sort(key=lambda c: (-c["lookalike_score"], c["name"].casefold()))
    return {
        "company_id": company_id,
        "company_name": base.get("name", ""),
        "items": scored[:limit],
        "search_params": intelligence.build_lookalike_search_params(base),
    }


# ── Deep Dive (regelbasiert + optional LLM) ────────────────────────────────

def _analysis_context(company_id: int) -> dict[str, Any] | None:
    company = get_company(company_id)
    if company is None:
        return None
    financials = get_financials(company_id) or finance.build_financials([])
    network_data = get_company_network(company_id, depth=1) or {"graph": {"nodes": [], "edges": []}}
    publications = list_publications(company_id)
    lookalikes = (find_lookalikes(company_id) or {}).get("items", [])[:8]
    return {
        "company": company,
        "financials": financials,
        "network": network_data,
        "publications": publications,
        "changes": company.get("changes") or [],
        "lookalikes": lookalikes,
    }


def _analysis_hash(context: dict[str, Any], llm: dict[str, Any]) -> str:
    payload = {
        "company": context["company"],
        "financials": context["financials"],
        "network": context["network"].get("graph", {}),
        "publications": [{k: p.get(k) for k in ("id", "pub_date", "category", "title")} for p in context["publications"]],
        "changes": [{k: c.get(k) for k in ("id", "detected_at", "field", "old_value", "new_value", "acknowledged")} for c in context["changes"]],
        "lookalikes": [c.get("id") for c in context["lookalikes"]],
        "llm": {"base_url": llm.get("base_url"), "model": llm.get("model")},
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def _call_llm_chat(settings: dict[str, Any], messages: list[dict[str, str]]) -> dict[str, Any]:
    base = settings["base_url"].rstrip("/")
    url = base if base.endswith("/chat/completions") else base + "/chat/completions"
    headers = {"Content-Type": "application/json"}
    if settings.get("api_key"):
        headers["Authorization"] = f"Bearer {settings['api_key']}"
    payload = {"model": settings["model"], "messages": messages, "temperature": 0.2}
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=config.LLM_TIMEOUT)
    except requests.RequestException as exc:
        raise RuntimeError(f"LLM nicht erreichbar: {exc}") from exc
    if response.status_code != 200:
        raise RuntimeError(f"LLM antwortet mit HTTP {response.status_code}: {response.text[:200]}")
    try:
        data = response.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("Unerwartete LLM-Antwortstruktur.") from exc
    parsed = intelligence.extract_json_object(content if isinstance(content, str) else json.dumps(content))
    if parsed is None:
        raise RuntimeError("LLM-Antwort enthält kein gültiges JSON-Objekt.")
    return parsed


def _merge_llm_analysis(det: dict[str, Any], parsed: dict[str, Any], model: str) -> dict[str, Any]:
    def text_or(value: Any, fallback: str) -> str:
        if isinstance(value, str) and value.strip():
            return value.strip()
        return fallback

    def list_or(value: Any, fallback: list[str]) -> list[str]:
        if isinstance(value, list):
            cleaned = [str(x).strip() for x in value if str(x).strip()]
            if cleaned:
                return cleaned[:8]
        return fallback

    merged = dict(det)
    merged["mode"] = "llm"
    merged["summary"] = text_or(parsed.get("summary"), det["summary"])
    merged["business_model"] = {
        **det["business_model"],
        "summary": text_or(parsed.get("business_model"), det["business_model"]["summary"]),
    }
    merged["market"] = {
        **det["market"],
        "assessment": text_or(parsed.get("market"), det["market"]["assessment"]),
    }
    merged["positioning"] = {
        **det["positioning"],
        "assessment": text_or(parsed.get("positioning"), ""),
    }
    merged["customers"] = {
        **det["customers"],
        "hypothesis": text_or(parsed.get("customers"), det["customers"]["hypothesis"]),
    }
    merged["strengths"] = list_or(parsed.get("strengths"), det["strengths"])
    merged["risks"] = list_or(parsed.get("risks"), det["risks"])
    merged["opportunities"] = list_or(parsed.get("opportunities"), det["opportunities"])
    merged["questions"] = list_or(parsed.get("questions"), det["questions"])
    merged["provider_note"] = f"KI-gestützt mit Modell {model}; Fakten aus lokalen Register-/Finanzdaten."
    merged["disclaimer"] = (
        det["disclaimer"] + " KI-Anteile können ungenau sein – Aussagen bitte an den Fakten prüfen."
    )
    return merged


def _deterministic_analysis(context: dict[str, Any]) -> dict[str, Any]:
    return intelligence.build_deep_dive(
        context["company"],
        context["financials"],
        context["network"].get("graph", {}),
        context["publications"],
        context["changes"],
        context["lookalikes"],
    )


def generate_analysis(company_id: int, refresh: bool = False) -> dict[str, Any] | None:
    context = _analysis_context(company_id)
    if context is None:
        return None
    with db.db() as conn:
        llm = _llm_settings(conn)
        digest = _analysis_hash(context, llm)
        if not refresh:
            row = conn.execute("SELECT * FROM company_analyses WHERE company_id = ?", (company_id,)).fetchone()
            if row and row["input_hash"] == digest:
                content = load_json(row["content_json"], {})
                return {
                    **content,
                    "generated_at": row["generated_at"],
                    "provider": row["provider"],
                    "model": row["model"],
                    "input_hash": row["input_hash"],
                    "cached": True,
                }
    det = _deterministic_analysis(context)
    provider, model, content = "rules", "", det
    if llm.get("base_url") and llm.get("model"):
        try:
            messages = intelligence.build_llm_messages(context["company"], context)
            parsed = _call_llm_chat(llm, messages)
            content = _merge_llm_analysis(det, parsed, llm["model"])
            provider, model = "llm", llm["model"]
        except Exception as exc:
            content = dict(det)
            content["llm_fallback"] = str(exc)[:300]
            provider, model = "rules", ""
    generated_at = utcnow()
    with db.db() as conn:
        conn.execute(
            """INSERT INTO company_analyses(company_id, generated_at, provider, model, input_hash, content_json)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(company_id) DO UPDATE SET generated_at = excluded.generated_at,
               provider = excluded.provider, model = excluded.model, input_hash = excluded.input_hash,
               content_json = excluded.content_json""",
            (company_id, generated_at, provider, model, digest, json.dumps(content, ensure_ascii=False)),
        )
    return {
        **content,
        "generated_at": generated_at,
        "provider": provider,
        "model": model,
        "input_hash": digest,
        "cached": False,
    }


def _stored_or_preview_analysis(context: dict[str, Any]) -> dict[str, Any]:
    company_id = context["company"]["id"]
    with db.db() as conn:
        row = conn.execute("SELECT * FROM company_analyses WHERE company_id = ?", (company_id,)).fetchone()
    if row:
        content = load_json(row["content_json"], {})
        return {
            **content,
            "generated_at": row["generated_at"],
            "provider": row["provider"],
            "model": row["model"],
            "input_hash": row["input_hash"],
            "cached": True,
        }
    det = _deterministic_analysis(context)
    return {
        **det,
        "generated_at": None,
        "provider": "rules",
        "model": "",
        "cached": False,
    }


# ── Insight Agent ───────────────────────────────────────────────────────────

def _upsert_insight(
    conn: Any,
    *,
    company_id: int | None,
    category: str,
    severity: str,
    title: str,
    body: str,
    dedupe_key: str,
    source: str = "rules",
) -> None:
    conn.execute(
        """INSERT INTO insights(company_id, category, severity, title, body, source, dedupe_key, created_at, read_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)
           ON CONFLICT(dedupe_key) DO UPDATE SET company_id = excluded.company_id, category = excluded.category,
           severity = excluded.severity, title = excluded.title, body = excluded.body, source = excluded.source""",
        (company_id, category, severity, title, body, source, dedupe_key, utcnow()),
    )


def generate_company_insights(company_id: int) -> int:
    now = datetime.now(timezone.utc)
    now_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    cutoff = (now - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    with db.db() as conn:
        company = conn.execute("SELECT id, name FROM companies WHERE id = ?", (company_id,)).fetchone()
        if company is None:
            return 0
        company_name = company["name"]
        fin = _financials_from_conn(conn, company_id) or {}
        latest = fin.get("latest")
        flags = (fin.get("risk") or {}).get("flags") or []
        active_keys: list[str] = []
        for flag in flags:
            if flag["severity"] not in ("critical", "warning", "info"):
                continue
            key = f"fin:{company_id}:{latest['year']}:{flag['code']}"
            active_keys.append(key)
            _upsert_insight(
                conn,
                company_id=company_id,
                category="finance",
                severity=flag["severity"],
                title=f"{company_name}: {flag['label']}",
                body=flag["detail"],
                dedupe_key=key,
                source="rules",
            )
        change_count = conn.execute(
            "SELECT COUNT(*) AS c FROM changes WHERE company_id = ? AND detected_at >= ?",
            (company_id, cutoff),
        ).fetchone()["c"]
        if change_count >= 3:
            key = f"changes:{company_id}:{now.strftime('%Y-%m')}"
            active_keys.append(key)
            _upsert_insight(
                conn,
                company_id=company_id,
                category="monitoring",
                severity="warning",
                title=f"{company_name}: erhöhte Änderungsdynamik",
                body=f"{change_count} Änderungen in den letzten 30 Tagen – Registerentwicklung eng verfolgen.",
                dedupe_key=key,
                source="rules",
            )
        watched = conn.execute(
            "SELECT 1 FROM watchlist WHERE company_id = ? AND active = 1", (company_id,)
        ).fetchone()
        if watched and not latest:
            key = f"data:{company_id}:missing_financials"
            active_keys.append(key)
            _upsert_insight(
                conn,
                company_id=company_id,
                category="monitoring",
                severity="info",
                title=f"{company_name}: Finanzdaten fehlen",
                body="Für eine Finanzbewertung Jahresabschluss-Kennzahlen erfassen oder als CSV/JSON importieren.",
                dedupe_key=key,
                source="rules",
            )
        if active_keys:
            placeholders = ",".join("?" for _ in active_keys)
            conn.execute(
                f"DELETE FROM insights WHERE company_id = ? AND source = 'rules' AND dedupe_key NOT IN ({placeholders})",
                (company_id, *active_keys),
            )
        else:
            conn.execute("DELETE FROM insights WHERE company_id = ? AND source = 'rules'", (company_id,))
    return len(active_keys)


def generate_all_insights() -> dict[str, Any]:
    with db.db() as conn:
        company_ids = [r["id"] for r in conn.execute("SELECT id FROM companies ORDER BY id").fetchall()]
    total = 0
    for cid in company_ids:
        total += generate_company_insights(cid)
    return {"companies": len(company_ids), "insights": total, "generated_at": utcnow()}


def _change_value_text(field: str, value: Any) -> str:
    if value is None or value == "":
        return "–"
    if field == "history":
        try:
            arr = json.loads(value)
            if isinstance(arr, list):
                return " → ".join(
                    f"{h.get('name', '')}{' (' + h.get('seat', '') + ')' if h.get('seat') else ''}"
                    for h in arr if isinstance(h, dict)
                )[:240] or "–"
        except (ValueError, TypeError):
            pass
    if field == "documents":
        try:
            arr = json.loads(value)
            if isinstance(arr, list):
                return ", ".join(str(x) for x in arr)[:200] or "–"
        except (ValueError, TypeError):
            pass
    return str(value)[:240]


def _change_insight(ch: Any) -> dict[str, Any]:
    cls = intelligence.classify_change(ch["field"], ch["change_type"], ch["old_value"], ch["new_value"])
    label = CHANGE_FIELD_LABELS.get(ch["field"], cls["category_label"])
    body = f"{label}: {_change_value_text(ch['field'], ch['old_value'])} → {_change_value_text(ch['field'], ch['new_value'])}"
    return {
        "id": f"ch_{ch['id']}",
        "change_id": ch["id"],
        "company_id": ch["company_id"],
        "company_name": ch["company_name"],
        "category": cls["category"],
        "category_label": cls["category_label"],
        "severity": cls["severity"],
        "title": f"{ch['company_name']}: {cls['category_label']}",
        "body": body,
        "source": "register",
        "kind": "change",
        "created_at": ch["detected_at"],
        "read": bool(ch["acknowledged"]),
    }


def _insight_row_to_dict(row: Any) -> dict[str, Any]:
    category = row["category"]
    return {
        "id": f"ins_{row['id']}",
        "insight_id": row["id"],
        "company_id": row["company_id"],
        "company_name": row["company_name"] if "company_name" in row.keys() else None,
        "category": category,
        "category_label": INSIGHT_CATEGORY_LABELS.get(category, category),
        "severity": row["severity"],
        "title": row["title"],
        "body": row["body"],
        "source": row["source"],
        "kind": "insight",
        "created_at": row["created_at"],
        "read": row["read_at"] is not None,
    }


def list_insights(
    limit: int = 100,
    unread_only: bool = False,
    category: str | None = None,
    company_id: int | None = None,
) -> dict[str, Any]:
    limit = max(1, min(500, int(limit or 100)))
    with db.db() as conn:
        ins_sql = """SELECT i.*, c.name AS company_name FROM insights i
                     LEFT JOIN companies c ON c.id = i.company_id WHERE 1=1"""
        params: list[Any] = []
        if unread_only:
            ins_sql += " AND i.read_at IS NULL"
        if company_id is not None:
            ins_sql += " AND i.company_id = ?"
            params.append(company_id)
        ins_sql += " ORDER BY i.created_at DESC, i.id DESC LIMIT 500"
        ins_rows = conn.execute(ins_sql, params).fetchall()
        items = [_insight_row_to_dict(r) for r in ins_rows]

        ch_sql = """SELECT ch.*, c.name AS company_name FROM changes ch
                    JOIN companies c ON c.id = ch.company_id WHERE ch.acknowledged = 0"""
        ch_params: list[Any] = []
        if company_id is not None:
            ch_sql += " AND ch.company_id = ?"
            ch_params.append(company_id)
        ch_sql += " ORDER BY ch.detected_at DESC, ch.id DESC LIMIT 300"
        for row in conn.execute(ch_sql, ch_params).fetchall():
            items.append(_change_insight(row))

    items.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    summary = {
        "total": len(items),
        "unread": sum(1 for i in items if not i.get("read")),
        "critical": sum(1 for i in items if i.get("severity") == "critical"),
        "warning": sum(1 for i in items if i.get("severity") == "warning"),
        "info": sum(1 for i in items if i.get("severity") == "info"),
    }
    filtered = items
    if category:
        filtered = [i for i in filtered if i.get("category") == category]
    if unread_only:
        filtered = [i for i in filtered if not i.get("read")]
    return {
        "items": filtered[:limit],
        "summary": summary,
        "categories": INSIGHT_CATEGORIES,
    }


def mark_insight_read(insight_id: str) -> bool:
    raw = str(insight_id or "")
    if raw.startswith("ch_"):
        try:
            return acknowledge_change(int(raw[3:]))
        except ValueError:
            return False
    if raw.startswith("ins_"):
        raw = raw[4:]
    try:
        numeric = int(raw)
    except ValueError:
        return False
    with db.db() as conn:
        cur = conn.execute(
            "UPDATE insights SET read_at = COALESCE(read_at, ?) WHERE id = ?", (utcnow(), numeric)
        )
        return cur.rowcount > 0


def mark_all_insights_read() -> dict[str, int]:
    with db.db() as conn:
        cur1 = conn.execute("UPDATE insights SET read_at = ? WHERE read_at IS NULL", (utcnow(),))
        cur2 = conn.execute("UPDATE changes SET acknowledged = 1 WHERE acknowledged = 0")
    return {"insights": cur1.rowcount, "changes": cur2.rowcount}


# ── Vollständiges Firmenprofil ──────────────────────────────────────────────

def _build_timeline(
    company: dict[str, Any],
    financials: dict[str, Any] | None,
    publications: list[dict[str, Any]],
    network_data: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for h in company.get("history") or []:
        events.append(
            {
                "date": company.get("first_seen") or "",
                "kind": "history",
                "title": f"Frühere Firmierung/Sitz: {h.get('name', '')}",
                "detail": h.get("seat") or "",
            }
        )
    for ch in company.get("changes") or []:
        cls = intelligence.classify_change(ch.get("field"), ch.get("change_type"), ch.get("old_value"), ch.get("new_value"))
        events.append(
            {
                "date": ch.get("detected_at") or "",
                "kind": "change",
                "title": f"{cls['category_label']}: {CHANGE_FIELD_LABELS.get(ch.get('field'), ch.get('field'))}",
                "detail": f"{_change_value_text(ch.get('field'), ch.get('old_value'))} → {_change_value_text(ch.get('field'), ch.get('new_value'))}",
            }
        )
    if financials:
        for stmt in financials.get("statements") or []:
            m = stmt.get("metrics") or {}
            parts = []
            if stmt.get("revenue") is not None:
                parts.append(f"Umsatz {stmt['revenue']:,.0f}".replace(",", "."))
            if m.get("margin") is not None:
                parts.append(f"Marge {m['margin']:.1f} %")
            if m.get("equity_ratio") is not None:
                parts.append(f"EK-Quote {m['equity_ratio']:.1f} %")
            events.append(
                {
                    "date": f"{int(stmt.get('year') or 0):04d}-12-31",
                    "kind": "finance",
                    "title": f"Jahresabschluss {stmt.get('year')}",
                    "detail": " · ".join(parts) or "Finanzdaten erfasst",
                }
            )
    for pub in publications:
        events.append(
            {
                "date": pub.get("pub_date") or pub.get("created_at") or "",
                "kind": "publication",
                "title": pub.get("title") or "Publikation",
                "detail": " · ".join(x for x in (pub.get("category"), pub.get("source")) if x),
            }
        )
    if network_data:
        for p in network_data.get("people") or []:
            events.append(
                {
                    "date": p.get("since") or "",
                    "kind": "person",
                    "title": f"Schlüsselperson: {p.get('name')} ({p.get('role')})",
                    "detail": p.get("notes") or "",
                }
            )
        for r in network_data.get("relations") or []:
            events.append(
                {
                    "date": r.get("since") or "",
                    "kind": "relation",
                    "title": f"{r.get('relation_label')}: {r.get('other_name') or r.get('display_name')}",
                    "detail": (f"{r.get('share_percent'):g} %" if r.get("share_percent") is not None else "") + (f" · {r.get('notes')}" if r.get("notes") else ""),
                }
            )
    events.sort(key=lambda e: e.get("date") or "", reverse=True)
    return events[:120]


def get_company_profile(company_id: int) -> dict[str, Any] | None:
    context = _analysis_context(company_id)
    if context is None:
        return None
    company = context["company"]
    financials = context["financials"]
    network_data = context["network"]
    publications = context["publications"]
    look = find_lookalikes(company_id) or {"items": [], "search_params": {}}
    insights = list_insights(limit=30, company_id=company_id)
    analysis = _stored_or_preview_analysis(context)
    timeline = _build_timeline(company, financials, publications, network_data)
    return {
        "company": company,
        "financials": financials,
        "network": network_data,
        "publications": publications,
        "lookalikes": look,
        "analysis": analysis,
        "insights": insights,
        "timeline": timeline,
        "profile_version": 2,
        "generated_at": utcnow(),
    }
