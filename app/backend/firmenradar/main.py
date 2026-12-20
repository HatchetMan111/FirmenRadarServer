"""FastAPI-Anwendung für FirmenRadar."""
from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from typing import Any, Optional

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import auth, config, db, finance, intelligence, network, portal, service

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("firmenradar")

WATCH_WORKER_INTERVAL_SECONDS = 180


async def _watchlist_worker() -> None:
    await asyncio.sleep(15)
    while True:
        try:
            processed = await asyncio.to_thread(service.process_watchlist_due)
            if processed:
                logger.info("Watchlist-Prüfung: %s", processed)
            await asyncio.to_thread(service.generate_all_insights)
        except asyncio.CancelledError:
            raise
        except Exception:  # pragma: no cover - defensiver Worker
            logger.exception("Watchlist-Worker fehlgeschlagen")
        await asyncio.sleep(WATCH_WORKER_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()
    task = asyncio.create_task(_watchlist_worker())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="FirmenRadar", version=config.VERSION, lifespan=lifespan, docs_url=None, redoc_url=None)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    return response


# ── Auth-Helfer ─────────────────────────────────────────────────────────────

def require_auth(request: Request) -> None:
    token = request.cookies.get(config.COOKIE_NAME)
    if not auth.session_valid(token):
        raise HTTPException(status_code=401, detail={"code": "unauthorized", "message": "Bitte anmelden."})


def _set_session_cookie(response: Response, token: str, max_age: int) -> None:
    response.set_cookie(
        config.COOKIE_NAME,
        token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=config.COOKIE_SECURE,
        path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    response.delete_cookie(config.COOKIE_NAME, path="/")


def _error(code: str, message: str, status: int, extra: dict[str, Any] | None = None) -> HTTPException:
    detail: dict[str, Any] = {"code": code, "message": message}
    if extra:
        detail.update(extra)
    return HTTPException(status_code=status, detail=detail)


# ── Pydantic-Modelle ────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    password: str = ""


class SetupRequest(BaseModel):
    password: str = ""


class PasswordChangeRequest(BaseModel):
    current_password: str = ""
    new_password: str = ""


class SearchRequest(BaseModel):
    q: str = ""
    mode: str = "all"
    similar: bool = False
    include_deleted: bool = False
    register_type: str = ""
    state: str = ""
    court: str = ""
    register_number: str = ""
    legal_form: str = ""
    plz: str = ""
    city: str = ""
    street: str = ""
    page_size: int = 100
    refresh: bool = False


class NotesRequest(BaseModel):
    note: str = ""
    tags: list[str] = []


class WatchRequest(BaseModel):
    company_id: int


class SettingsRequest(BaseModel):
    quota_per_hour: Optional[int] = None
    cache_ttl_hours: Optional[int] = None
    watch_interval_hours: Optional[int] = None
    llm_base_url: Optional[str] = None
    llm_model: Optional[str] = None
    llm_api_key: Optional[str] = None
    clear_llm_api_key: Optional[bool] = None


class SmartSearchRequest(BaseModel):
    text: str = ""


class RelationRequest(BaseModel):
    related_company_id: Optional[int] = None
    related_name: str = ""
    relation_type: str = "other"
    share_percent: Optional[float] = None
    since: str = ""
    notes: str = ""


class PersonRequest(BaseModel):
    name: str = ""
    role: str = "Geschäftsführung"
    since: str = ""
    until: str = ""
    notes: str = ""


class PublicationRequest(BaseModel):
    pub_date: str = ""
    category: str = "sonstiges"
    title: str = ""
    source: str = ""
    url: str = ""
    summary: str = ""


class AnalysisRequest(BaseModel):
    refresh: bool = True


class FinancialImportRequest(BaseModel):
    format: str = "csv"
    data: Any = ""


# ── Öffentliche Endpunkte ───────────────────────────────────────────────────

@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "version": config.VERSION, "time": db.utcnow()}


@app.get("/api/auth/status")
def auth_status(request: Request) -> dict[str, Any]:
    return {
        "setup_required": auth.setup_required(),
        "authenticated": auth.session_valid(request.cookies.get(config.COOKIE_NAME)),
    }


@app.post("/api/auth/setup")
def auth_setup(payload: SetupRequest, response: Response) -> dict[str, Any]:
    if not auth.setup_required():
        raise _error("already_setup", "Die Erstinstallation ist bereits abgeschlossen.", 400)
    try:
        auth.set_password(payload.password)
    except ValueError as exc:
        raise _error("weak_password", str(exc), 400)
    token, max_age = auth.create_session()
    _set_session_cookie(response, token, max_age)
    return {"ok": True}


@app.post("/api/auth/login")
def auth_login(payload: LoginRequest, response: Response) -> dict[str, Any]:
    if auth.setup_required():
        raise _error("setup_required", "Bitte zuerst ein Admin-Passwort festlegen.", 400)
    if not auth.check_password(payload.password):
        raise _error("bad_credentials", "Falsches Passwort.", 401)
    token, max_age = auth.create_session()
    _set_session_cookie(response, token, max_age)
    return {"ok": True}


@app.post("/api/auth/logout")
def auth_logout(request: Request, response: Response) -> dict[str, Any]:
    auth.delete_session(request.cookies.get(config.COOKIE_NAME))
    _clear_session_cookie(response)
    return {"ok": True}


# ── Geschützte API ──────────────────────────────────────────────────────────

router = APIRouter(prefix="/api", dependencies=[Depends(require_auth)])


@router.get("/auth/me")
def auth_me() -> dict[str, Any]:
    return {"authenticated": True}


@router.post("/auth/password")
def auth_change_password(payload: PasswordChangeRequest, request: Request, response: Response) -> dict[str, Any]:
    if not auth.check_password(payload.current_password):
        raise _error("bad_credentials", "Das aktuelle Passwort ist falsch.", 400)
    try:
        auth.set_password(payload.new_password)
    except ValueError as exc:
        raise _error("weak_password", str(exc), 400)
    auth.delete_all_sessions()
    token, max_age = auth.create_session()
    _set_session_cookie(response, token, max_age)
    return {"ok": True}


@router.get("/meta")
def meta() -> dict[str, Any]:
    return {
        "version": config.VERSION,
        "states": portal.STATES,
        "register_types": portal.REGISTER_TYPES,
        "courts": portal.COURTS,
        "legal_forms": portal.LEGAL_FORMS,
        "modes": [{"value": k, "label": v} for k, v in (("all", "Alle Schlagwörter"), ("min", "Mindestens ein Schlagwort"), ("exact", "Exakter Firmenname"))],
        "page_sizes": portal.PAGE_SIZES,
        "quota": service.quota_status(),
        "settings": service.get_settings(),
        "publication_categories": service.PUBLICATION_CATEGORIES,
        "relation_types": network.RELATION_TYPES,
        "person_roles": network.PERSON_ROLES,
        "change_categories": intelligence.CHANGE_CATEGORIES,
        "insight_categories": service.INSIGHT_CATEGORIES,
        "financial_field_labels": finance.FIELD_LABELS,
        "financial_thresholds": {
            "equity": finance.EQUITY_THRESHOLD,
            "margin": finance.MARGIN_THRESHOLD,
        },
    }


@router.post("/search")
def search(payload: SearchRequest) -> dict[str, Any]:
    try:
        return service.perform_search(payload.model_dump(), refresh=payload.refresh)
    except service.SearchValidationError as exc:
        raise _error("validation", str(exc), 400)
    except service.QuotaExceeded as exc:
        raise _error("quota_exceeded", str(exc), 429, {"quota": exc.quota})
    except portal.PortalFormatError as exc:
        raise _error("portal_format", str(exc), 502)
    except portal.PortalUnavailableError as exc:
        raise _error("portal_unavailable", str(exc), 502)
    except portal.PortalError as exc:
        raise _error("portal_error", str(exc), 502)


@router.post("/search/interpret")
def search_interpret(payload: SmartSearchRequest) -> dict[str, Any]:
    if not payload.text.strip():
        raise _error("validation", "Bitte einen Suchtext eingeben.", 400)
    return service.interpret_search(payload.text)


@router.get("/companies")
def companies_list(q: str = "", limit: int = Query(200, ge=1, le=500)) -> dict[str, Any]:
    return {"items": service.list_companies(q, limit)}


def _validation_or_404(exc: Exception) -> HTTPException:
    if isinstance(exc, service.SearchValidationError):
        return _error("validation", str(exc), 400)
    if isinstance(exc, LookupError):
        return _error("not_found", str(exc), 404)
    raise exc


@router.get("/companies/{company_id}")
def company_detail(company_id: int) -> dict[str, Any]:
    data = service.get_company(company_id)
    if data is None:
        raise _error("not_found", "Unternehmen nicht gefunden.", 404)
    return data


@router.get("/companies/{company_id}/profile")
def company_profile(company_id: int) -> dict[str, Any]:
    data = service.get_company_profile(company_id)
    if data is None:
        raise _error("not_found", "Unternehmen nicht gefunden.", 404)
    return data


@router.get("/companies/{company_id}/financials")
def company_financials(company_id: int) -> dict[str, Any]:
    data = service.get_financials(company_id)
    if data is None:
        raise _error("not_found", "Unternehmen nicht gefunden.", 404)
    return data


@router.post("/companies/{company_id}/financials")
def company_financials_upsert(company_id: int, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        data = service.upsert_financial_statement(company_id, payload)
    except Exception as exc:  # noqa: BLE001
        raise _validation_or_404(exc)
    if data is None:
        raise _error("not_found", "Unternehmen nicht gefunden.", 404)
    return data


@router.post("/companies/{company_id}/financials/import")
def company_financials_import(company_id: int, payload: FinancialImportRequest) -> dict[str, Any]:
    try:
        data = service.import_financial_statements(company_id, payload.format, payload.data)
    except Exception as exc:  # noqa: BLE001
        raise _validation_or_404(exc)
    if data is None:
        raise _error("not_found", "Unternehmen nicht gefunden.", 404)
    return data


@router.delete("/companies/{company_id}/financials/{year}")
def company_financials_delete(company_id: int, year: int) -> dict[str, Any]:
    return {"removed": service.delete_financial_statement(company_id, year)}


@router.get("/financials")
def financials_all() -> dict[str, Any]:
    return service.financials_overview()


@router.get("/companies/{company_id}/relations")
def company_relations(company_id: int) -> dict[str, Any]:
    data = service.get_company_network(company_id, depth=1)
    if data is None:
        raise _error("not_found", "Unternehmen nicht gefunden.", 404)
    return {"items": data["relations"]}


@router.post("/companies/{company_id}/relations")
def company_relations_add(company_id: int, payload: RelationRequest) -> dict[str, Any]:
    try:
        return service.add_relation(company_id, payload.model_dump())
    except Exception as exc:  # noqa: BLE001
        raise _validation_or_404(exc)


@router.delete("/relations/{relation_id}")
def relation_delete(relation_id: int) -> dict[str, Any]:
    return {"removed": service.delete_relation(relation_id)}


@router.get("/companies/{company_id}/people")
def company_people_list(company_id: int) -> dict[str, Any]:
    data = service.get_company_network(company_id, depth=1)
    if data is None:
        raise _error("not_found", "Unternehmen nicht gefunden.", 404)
    return {"items": data["people"]}


@router.post("/companies/{company_id}/people")
def company_people_add(company_id: int, payload: PersonRequest) -> dict[str, Any]:
    try:
        return service.add_person(company_id, payload.model_dump())
    except Exception as exc:  # noqa: BLE001
        raise _validation_or_404(exc)


@router.delete("/people/{person_id}")
def person_delete(person_id: int) -> dict[str, Any]:
    return {"removed": service.delete_person(person_id)}


@router.get("/network")
def network_get(company_id: Optional[int] = None, depth: int = Query(2, ge=1, le=4)) -> dict[str, Any]:
    try:
        return service.get_network_overview(company_id, depth=depth)
    except LookupError as exc:
        raise _error("not_found", str(exc), 404)


@router.get("/network/path")
def network_path(from_id: int = Query(...), to_id: int = Query(...)) -> dict[str, Any]:
    try:
        return service.find_network_path(from_id, to_id)
    except LookupError as exc:
        raise _error("not_found", str(exc), 404)


@router.get("/companies/{company_id}/publications")
def company_publications(company_id: int) -> dict[str, Any]:
    if service.get_company(company_id) is None:
        raise _error("not_found", "Unternehmen nicht gefunden.", 404)
    return {"items": service.list_publications(company_id)}


@router.post("/companies/{company_id}/publications")
def company_publications_add(company_id: int, payload: PublicationRequest) -> dict[str, Any]:
    try:
        return service.add_publication(company_id, payload.model_dump())
    except Exception as exc:  # noqa: BLE001
        raise _validation_or_404(exc)


@router.delete("/publications/{publication_id}")
def publication_delete(publication_id: int) -> dict[str, Any]:
    return {"removed": service.delete_publication(publication_id)}


@router.post("/companies/{company_id}/news/refresh")
def company_news_refresh(company_id: int) -> dict[str, Any]:
    if service.get_company(company_id) is None:
        raise _error("not_found", "Unternehmen nicht gefunden.", 404)
    return service.refresh_news(company_id)


@router.get("/companies/{company_id}/lookalike")
def company_lookalike(company_id: int, limit: int = Query(12, ge=1, le=50)) -> dict[str, Any]:
    data = service.find_lookalikes(company_id, limit)
    if data is None:
        raise _error("not_found", "Unternehmen nicht gefunden.", 404)
    return data


@router.get("/companies/{company_id}/analysis")
def company_analysis_get(company_id: int) -> dict[str, Any]:
    data = service.generate_analysis(company_id, refresh=False)
    if data is None:
        raise _error("not_found", "Unternehmen nicht gefunden.", 404)
    return data


@router.post("/companies/{company_id}/analysis")
def company_analysis_generate(company_id: int, payload: AnalysisRequest | None = None) -> dict[str, Any]:
    refresh = True if payload is None else bool(payload.refresh)
    data = service.generate_analysis(company_id, refresh=refresh)
    if data is None:
        raise _error("not_found", "Unternehmen nicht gefunden.", 404)
    return data


@router.get("/insights")
def insights_list(
    limit: int = Query(100, ge=1, le=500),
    unread_only: bool = False,
    category: Optional[str] = None,
    company_id: Optional[int] = None,
) -> dict[str, Any]:
    return service.list_insights(limit=limit, unread_only=unread_only, category=category, company_id=company_id)


@router.post("/insights/run")
def insights_run() -> dict[str, Any]:
    result = service.generate_all_insights()
    result["feed"] = service.list_insights(limit=100)
    return result


@router.post("/insights/read-all")
def insights_read_all() -> dict[str, Any]:
    return service.mark_all_insights_read()


@router.post("/insights/{insight_id}/read")
def insight_read(insight_id: str) -> dict[str, Any]:
    if not service.mark_insight_read(insight_id):
        raise _error("not_found", "Hinweis nicht gefunden.", 404)
    return {"ok": True}


@router.patch("/companies/{company_id}/notes")
def company_notes(company_id: int, payload: NotesRequest) -> dict[str, Any]:
    data = service.update_notes(company_id, payload.note, payload.tags)
    if data is None:
        raise _error("not_found", "Unternehmen nicht gefunden.", 404)
    return data


@router.get("/watchlist")
def watchlist_list() -> dict[str, Any]:
    return {"items": service.list_watchlist()}


@router.post("/watchlist")
def watchlist_add(payload: WatchRequest) -> dict[str, Any]:
    try:
        item = service.add_watchlist(payload.company_id)
    except LookupError as exc:
        raise _error("not_found", str(exc), 404)
    return {"ok": True, "item": item}


@router.delete("/watchlist/{company_id}")
def watchlist_remove(company_id: int) -> dict[str, Any]:
    return {"removed": service.remove_watchlist(company_id)}


@router.post("/watchlist/{company_id}/check")
def watchlist_check(company_id: int) -> dict[str, Any]:
    try:
        return service.check_watchlist_company(company_id)
    except LookupError as exc:
        raise _error("not_found", str(exc), 404)
    except service.QuotaExceeded as exc:
        raise _error("quota_exceeded", str(exc), 429, {"quota": exc.quota})
    except portal.PortalFormatError as exc:
        raise _error("portal_format", str(exc), 502)
    except portal.PortalUnavailableError as exc:
        raise _error("portal_unavailable", str(exc), 502)
    except portal.PortalError as exc:
        raise _error("portal_error", str(exc), 502)


@router.get("/changes")
def changes_list(limit: int = Query(100, ge=1, le=500), open_only: bool = False) -> dict[str, Any]:
    return {"items": service.list_changes(limit=limit, unacknowledged_only=open_only)}


@router.post("/changes/ack-all")
def changes_ack_all() -> dict[str, Any]:
    return {"updated": service.acknowledge_all_changes()}


@router.post("/changes/{change_id}/ack")
def changes_ack(change_id: int) -> dict[str, Any]:
    if not service.acknowledge_change(change_id):
        raise _error("not_found", "Änderung nicht gefunden.", 404)
    return {"ok": True}


@router.get("/stats/overview")
def stats_overview(days: int = Query(30, ge=1, le=3650)) -> dict[str, Any]:
    return service.stats_overview(days)


@router.get("/stats/breakdown")
def stats_breakdown(dimension: str = "state") -> dict[str, Any]:
    try:
        return service.stats_breakdown(dimension)
    except service.SearchValidationError as exc:
        raise _error("validation", str(exc), 400)


@router.get("/stats/timeseries")
def stats_timeseries(days: int = Query(30, ge=1, le=365)) -> dict[str, Any]:
    return service.stats_timeseries(days)


@router.get("/stats/dashboard")
def stats_dashboard(days: int = Query(30, ge=1, le=3650)) -> dict[str, Any]:
    breakdowns = {
        dim: service.stats_breakdown(dim)["items"]
        for dim in ("state", "court", "register_type", "status", "legal_form", "city")
    }
    return {
        "overview": service.stats_overview(days),
        "timeseries": service.stats_timeseries(min(days, 365)),
        "breakdowns": breakdowns,
        "meta": {
            "state": "Bundesland",
            "court": "Registergericht",
            "register_type": "Registerart",
            "status": "Status",
            "legal_form": "Rechtsform",
            "city": "Sitz",
        },
    }


@router.get("/history")
def history(limit: int = Query(50, ge=1, le=500)) -> dict[str, Any]:
    return {"items": service.search_history(limit)}


@router.get("/export")
def export(kind: str = Query("companies"), fmt: str = Query("csv")) -> Response:
    try:
        filename, media_type, items = service.export_data(kind, fmt)
    except service.SearchValidationError as exc:
        raise _error("validation", str(exc), 400)
    if fmt == "csv":
        content = service.items_to_csv(items)
    else:
        content = json.dumps(
            {"exported_at": db.utcnow(), "type": kind, "count": len(items), "items": items},
            ensure_ascii=False,
            indent=2,
        )
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/settings")
def settings_get() -> dict[str, Any]:
    return service.get_settings()


@router.patch("/settings")
def settings_patch(payload: SettingsRequest) -> dict[str, Any]:
    try:
        return service.update_settings(payload.model_dump(exclude_none=True))
    except service.SearchValidationError as exc:
        raise _error("validation", str(exc), 400)


@router.post("/demo/seed")
def demo_seed() -> dict[str, Any]:
    return service.seed_demo()


@router.post("/demo/clear")
def demo_clear() -> dict[str, Any]:
    return service.clear_demo()


@router.get("/system/status")
def system_status() -> dict[str, Any]:
    return service.system_status()


app.include_router(router)


# ── Frontend (statisch) + SPA-Fallback ──────────────────────────────────────

if config.FRONTEND_DIST.is_dir() and (config.FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(config.FRONTEND_DIST / "assets")), name="assets")


@app.get("/{full_path:path}", include_in_schema=False)
def spa_fallback(full_path: str):
    if full_path.startswith("api/") or full_path == "api":
        return JSONResponse({"detail": {"code": "not_found", "message": "Nicht gefunden."}}, status_code=404)
    dist = config.FRONTEND_DIST
    try:
        dist_resolved = dist.resolve()
    except OSError:
        dist_resolved = dist
    if full_path:
        candidate = (dist / full_path).resolve()
        try:
            candidate.relative_to(dist_resolved)
            if candidate.is_file():
                return FileResponse(candidate)
        except ValueError:
            pass
    index = dist / "index.html"
    if index.is_file():
        return FileResponse(index)
    return JSONResponse(
        {"detail": {"code": "frontend_missing", "message": "Frontend ist noch nicht gebaut."}},
        status_code=404,
    )
