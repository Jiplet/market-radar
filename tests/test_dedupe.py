"""Tests for URL-based dedupe in radar.fetch, plus the fetch_all orchestration
dedupe/filter behaviour end to end using offline fixtures. No network calls."""

from radar import fetch


def test_dedupe_by_url_drops_repeats_keeps_first():
    items = [
        {"title": "first", "url": "https://example.com/a"},
        {"title": "duplicate", "url": "https://example.com/a"},
        {"title": "second", "url": "https://example.com/b"},
    ]
    out = fetch.dedupe_by_url(items)
    assert [i["title"] for i in out] == ["first", "second"]


def test_dedupe_by_url_keeps_items_with_no_url():
    items = [
        {"title": "no url one", "url": ""},
        {"title": "no url two", "url": None},
    ]
    out = fetch.dedupe_by_url(items)
    assert len(out) == 2


def test_dedupe_by_url_empty_list():
    assert fetch.dedupe_by_url([]) == []


def test_fetch_all_offline_uses_fixtures_and_dedupes(tmp_path):
    # Two entries pointing at the same fixture (same URLs inside) should collapse
    # to one set of items per group after dedupe.
    fixture = tmp_path / "feed.rss"
    fixture.write_bytes(
        b"<rss><channel>"
        b"<item><title>One</title><link>https://example.com/1</link>"
        b"<pubDate>Mon, 10 Aug 2026 08:00:00 +1000</pubDate></item>"
        b"</channel></rss>"
    )
    config = {
        "window_days": 7,
        "sources": {
            "newsroom_rss": [
                {"name": "a", "url": "https://example.com/should-not-fetch", "fixture": str(fixture)},
                {"name": "b", "url": "https://example.com/should-not-fetch-2", "fixture": str(fixture)},
            ]
        },
    }
    results = fetch.fetch_all(config, offline=True, since_days=3650)
    assert len(results["newsroom_rss"]) == 1  # same URL from both entries, deduped
    assert results["newsroom_rss"][0]["title"] == "One"


def test_fetch_all_skips_sources_without_fixture_when_offline(capsys):
    config = {
        "window_days": 7,
        "sources": {
            "newsroom_rss": [{"name": "no_fixture", "url": "https://example.com/live-only"}],
        },
    }
    results = fetch.fetch_all(config, offline=True)
    assert results["newsroom_rss"] == []
    captured = capsys.readouterr()
    assert "no_fixture" in captured.err
