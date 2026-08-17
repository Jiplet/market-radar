"""Tests for radar.fetch: RSS/JSON parsing, the last-N-days filter, and the
Google News query URL builder. No network calls: everything reads fixture bytes
directly or constructs XML/JSON in-memory.
"""

from datetime import datetime, timedelta, timezone

from radar import fetch


def test_parse_rss_extracts_items():
    xml = b"""<?xml version="1.0"?>
    <rss><channel>
      <item>
        <title>Acme Services wins new contract</title>
        <link>https://example.com/a</link>
        <pubDate>Mon, 10 Aug 2026 08:00:00 +1000</pubDate>
        <description>A short summary.</description>
      </item>
    </channel></rss>"""
    items = fetch.parse_rss(xml, "test_source")
    assert len(items) == 1
    assert items[0]["source"] == "test_source"
    assert items[0]["title"] == "Acme Services wins new contract"
    assert items[0]["url"] == "https://example.com/a"
    assert items[0]["published"] == "Mon, 10 Aug 2026 08:00:00 +1000"
    assert items[0]["summary"] == "A short summary."


def test_parse_rss_handles_atom_entries():
    xml = b"""<?xml version="1.0"?>
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <title>Northbridge Group restructure</title>
        <link href="https://example.com/b"/>
        <published>2026-08-07T11:00:00+10:00</published>
        <summary>Restructure summary.</summary>
      </entry>
    </feed>"""
    items = fetch.parse_rss(xml, "atom_source")
    assert len(items) == 1
    assert items[0]["url"] == "https://example.com/b"
    assert items[0]["published"] == "2026-08-07T11:00:00+10:00"


def test_parse_rss_malformed_returns_empty_not_raise():
    items = fetch.parse_rss(b"<not><valid", "broken_source")
    assert items == []


def test_fetch_rss_offline_uses_fixture(tmp_path):
    fixture = tmp_path / "feed.rss"
    fixture.write_bytes(
        b"<rss><channel><item><title>T</title><link>https://example.com/x</link>"
        b"<pubDate>Mon, 10 Aug 2026 08:00:00 +1000</pubDate></item></channel></rss>"
    )
    items = fetch.fetch_rss("https://example.com/should-not-be-called", "src", fixture=fixture, offline=True)
    assert len(items) == 1
    assert items[0]["title"] == "T"


def test_parse_json_items_with_dotted_field_map():
    raw = b"""
    {
      "releases": [
        {"tender": {"id": "T-1", "title": "Water asset management", "description": "desc"},
         "date": "2026-08-08T09:00:00Z"}
      ]
    }
    """
    items = fetch.parse_json_items(
        raw,
        "austender",
        items_path="releases",
        field_map={"title": "tender.title", "url": "tender.id", "published": "date", "summary": "tender.description"},
    )
    assert len(items) == 1
    assert items[0]["title"] == "Water asset management"
    assert items[0]["url"] == "T-1"
    assert items[0]["published"] == "2026-08-08T09:00:00Z"


def test_parse_json_items_default_field_map():
    raw = b'[{"title": "Plain item", "url": "https://example.com/c", "published": "2026-08-09", "summary": "s"}]'
    items = fetch.parse_json_items(raw, "simple_source")
    assert items[0]["title"] == "Plain item"
    assert items[0]["url"] == "https://example.com/c"


def test_parse_json_items_bad_items_path_returns_empty():
    raw = b'{"nope": "not a list"}'
    items = fetch.parse_json_items(raw, "src", items_path="nope")
    assert items == []


def test_google_news_query_url_builds_expected_shape():
    url = fetch.google_news_query_url('"Acme Services"')
    assert url.startswith("https://news.google.com/rss/search?q=")
    assert "hl=en-AU" in url
    assert "gl=AU" in url
    assert "ceid=AU%3Aen" in url or "ceid=AU:en" in url


def test_filter_since_keeps_recent_drops_old():
    now = datetime(2026, 8, 11, 12, 0, tzinfo=timezone.utc)
    recent = {"title": "recent", "published": (now - timedelta(days=2)).strftime("%a, %d %b %Y %H:%M:%S +0000")}
    old = {"title": "old", "published": (now - timedelta(days=30)).strftime("%a, %d %b %Y %H:%M:%S +0000")}
    undated = {"title": "undated", "published": None}
    kept = fetch.filter_since([recent, old, undated], since_days=7, now=now)
    titles = {i["title"] for i in kept}
    assert titles == {"recent", "undated"}
    assert "old" not in titles


def test_filter_since_keeps_unparseable_dates():
    now = datetime(2026, 8, 11, 12, 0, tzinfo=timezone.utc)
    weird = {"title": "weird", "published": "not a real date"}
    kept = fetch.filter_since([weird], since_days=7, now=now)
    assert kept == [weird]


def test_parse_html_list_extracts_links_and_skips_short_text():
    html = b"""
    <html><body>
    <a href="/skip">x</a>
    <a href="https://example.com/tender/123">Water infrastructure inspection tender</a>
    </body></html>
    """
    items = fetch.parse_html_list(html, "html_source", base_url="https://example.com")
    assert len(items) == 1
    assert items[0]["url"] == "https://example.com/tender/123"
    assert "Water infrastructure" in items[0]["title"]
