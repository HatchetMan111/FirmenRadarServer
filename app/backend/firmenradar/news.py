"""Optionale News-Anreicherung über öffentliche Google-News-RSS-Suche (kein API-Key nötig)."""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import requests

from . import config

NEWS_URL = "https://news.google.com/rss/search"


class NewsError(Exception):
    pass


def _clean_html(value: str) -> str:
    text = re.sub(r"<[^>]+>", " ", value or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def parse_rss(xml_text: str, limit: int = 12) -> list[dict[str, Any]]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise NewsError("News-Feed konnte nicht gelesen werden.") from exc
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for node in root.iter("item"):
        title = _clean_html(node.findtext("title") or "")
        link = (node.findtext("link") or "").strip()
        if not title or not link:
            continue
        source = _clean_html(node.findtext("source") or "")
        if source and title.endswith(f" - {source}"):
            title = title[: -len(f" - {source}")].strip()
        dedupe = re.sub(r"\s+-\s+[^-]+$", "", title).strip().casefold()
        if dedupe in seen:
            continue
        seen.add(dedupe)
        pub_date = ""
        raw_date = (node.findtext("pubDate") or "").strip()
        if raw_date:
            try:
                dt = parsedate_to_datetime(raw_date)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                pub_date = dt.astimezone(timezone.utc).strftime("%Y-%m-%d")
            except (TypeError, ValueError):
                pub_date = ""
        summary = _clean_html(node.findtext("description") or "")[:400]
        items.append(
            {
                "title": title[:300],
                "url": link[:1000],
                "source": (source or "Google News")[:120],
                "pub_date": pub_date,
                "summary": summary,
            }
        )
        if len(items) >= limit:
            break
    return items


def fetch_news(company_name: str, *, limit: int = 10, timeout: float = 10.0, session: Any = None) -> list[dict[str, Any]]:
    query = f'"{company_name.strip()}"' if company_name.strip() else ""
    if not query:
        return []
    client = session or requests
    try:
        response = client.get(
            NEWS_URL,
            params={"q": query, "hl": "de", "gl": "DE", "ceid": "DE:de"},
            headers={"User-Agent": config.PORTAL_USER_AGENT, "Accept": "application/rss+xml,application/xml;q=0.9,*/*;q=0.8"},
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise NewsError(f"News-Abfrage fehlgeschlagen: {exc}") from exc
    if response.status_code != 200:
        raise NewsError(f"News-Feed antwortet mit HTTP {response.status_code}.")
    return parse_rss(response.text, limit=limit)
