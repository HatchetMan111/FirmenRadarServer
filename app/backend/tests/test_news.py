from __future__ import annotations

import pytest

from firmenradar import news

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <title>Test</title>
  <item>
    <title>Nordlicht erweitert Flotte - Hamburger Abendblatt</title>
    <link>https://example.com/news/1</link>
    <pubDate>Tue, 17 Dec 2024 08:30:00 GMT</pubDate>
    <description>&lt;a href="x"&gt;Mehr&lt;/a&gt; Fiktive Meldung.</description>
    <source url="https://example.com">Hamburger Abendblatt</source>
  </item>
  <item>
    <title>Nordlicht erweitert Flotte - Hamburger Abendblatt</title>
    <link>https://example.com/news/1-dupe</link>
    <pubDate>Tue, 17 Dec 2024 08:30:00 GMT</pubDate>
  </item>
  <item>
    <title>Zweite Meldung</title>
    <link>https://example.com/news/2</link>
    <pubDate>invalid date</pubDate>
    <source>Demo Quelle</source>
  </item>
</channel></rss>"""


def test_parse_rss_extracts_and_dedupes():
    items = news.parse_rss(RSS)
    assert len(items) == 2
    assert items[0]["title"] == "Nordlicht erweitert Flotte"
    assert items[0]["source"] == "Hamburger Abendblatt"
    assert items[0]["pub_date"] == "2024-12-17"
    assert "Fiktive Meldung" in items[0]["summary"]
    assert "<a" not in items[0]["summary"]
    assert items[1]["pub_date"] == ""
    assert items[1]["title"] == "Zweite Meldung"


def test_parse_rss_invalid_xml():
    with pytest.raises(news.NewsError):
        news.parse_rss("nicht xml")


class FakeResponse:
    def __init__(self, status=200, text=RSS):
        self.status_code = status
        self.text = text


class FakeSession:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.error:
            raise self.error
        return self.response


def test_fetch_news_success_and_params():
    session = FakeSession(FakeResponse())
    items = news.fetch_news("Nordlicht Logistik GmbH", session=session, limit=5)
    assert len(items) == 2
    assert session.calls[0][0] == news.NEWS_URL
    assert session.calls[0][1]["params"]["q"] == '"Nordlicht Logistik GmbH"'
    assert session.calls[0][1]["params"]["hl"] == "de"


def test_fetch_news_errors_and_empty():
    assert news.fetch_news("   ") == []
    session = FakeSession(FakeResponse(status=503, text=""))
    with pytest.raises(news.NewsError):
        news.fetch_news("Alpha GmbH", session=session)
    import requests

    session2 = FakeSession(error=requests.ConnectionError("offline"))
    with pytest.raises(news.NewsError):
        news.fetch_news("Alpha GmbH", session=session2)
