"""Fetch adapters for market-radar.

What this does: pulls raw items from the source types a bid pipeline actually cares
about (RSS/Atom feeds, JSON list APIs such as a tender portal, basic HTML list pages,
and Google News queries built on the fly), filters them to the last N days, and
dedupes by URL. Every adapter returns the same normalised shape so the rest of the
pipeline never has to know where an item came from:

    {"source": str, "title": str, "url": str, "published": str | None, "summary": str}

Inputs: a source config dict (see radar.yaml.example) and, in offline mode, a fixture
file on disk instead of a live HTTP call.
Outputs: lists of normalised item dicts.

How to run it: not run directly. Called by radar/run.py, or import the functions you
need (fetch_rss, fetch_json, fetch_html_list, google_news_query_url, filter_since,
dedupe_by_url, fetch_all).

No third-party dependencies. Everything here is Python standard library on purpose:
one less thing to break when a source changes shape at 2am on a Sunday.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

USER_AGENT = "market-radar/0.1 (+https://github.com/; contact via repo issues)"

ATOM_NS = "{http://www.w3.org/2005/Atom}"


def _warn(msg: str) -> None:
    """Print a warning to stderr. A failed source should not crash the run."""
    print(f"[fetch] warning: {msg}", file=sys.stderr)


def fetch_url(url: str, timeout: int = 20) -> bytes:
    """Fetch raw bytes from a URL with a short timeout and a real user agent.

    Raises urllib.error.URLError / HTTPError / socket.timeout on failure. Callers
    catch these so one dead source does not take down the whole run (this mirrors
    the n8n workflow's continueOnFail on every fan-out branch).
    """
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def load_fixture(path: str | Path) -> bytes:
    """Read a fixture file from disk for offline / test runs."""
    return Path(path).read_bytes()


# --------------------------------------------------------------------------------
# RSS / Atom
# --------------------------------------------------------------------------------


def _text(el: ET.Element | None) -> str:
    return (el.text or "").strip() if el is not None else ""


def parse_rss(xml_bytes: bytes, source_name: str) -> list[dict[str, Any]]:
    """Parse RSS 2.0 <item> or Atom <entry> elements into normalised items.

    Best effort: a feed that fails to parse returns an empty list with a warning
    rather than raising, so one malformed feed does not kill the run.

    Security note: this uses the standard library's xml.etree.ElementTree, which
    does not resolve external entities (so it is not exposed to classic XXE) but
    is not hardened against entity-expansion ("billion laughs") payloads. Feeds are
    third-party input. If you point this at a source you do not trust, swap this
    for the defusedxml package instead of stdlib ElementTree.
    """
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        _warn(f"{source_name}: could not parse feed XML ({exc})")
        return []

    items: list[dict[str, Any]] = []

    # RSS 2.0: <rss><channel><item>...
    for item in root.findall(".//item"):
        title = _text(item.find("title"))
        link = _text(item.find("link"))
        pub_date = _text(item.find("pubDate"))
        summary = _text(item.find("description"))
        items.append(
            {
                "source": source_name,
                "title": title,
                "url": link,
                "published": pub_date or None,
                "summary": summary,
            }
        )

    # Atom: <feed><entry>...
    for entry in root.findall(f".//{ATOM_NS}entry"):
        title = _text(entry.find(f"{ATOM_NS}title"))
        link_el = entry.find(f"{ATOM_NS}link")
        link = link_el.get("href", "") if link_el is not None else ""
        published = _text(entry.find(f"{ATOM_NS}published")) or _text(
            entry.find(f"{ATOM_NS}updated")
        )
        summary = _text(entry.find(f"{ATOM_NS}summary")) or _text(
            entry.find(f"{ATOM_NS}content")
        )
        items.append(
            {
                "source": source_name,
                "title": title,
                "url": link,
                "published": published or None,
                "summary": summary,
            }
        )

    return items


def fetch_rss(
    url: str,
    source_name: str,
    timeout: int = 20,
    fixture: str | Path | None = None,
    offline: bool = False,
) -> list[dict[str, Any]]:
    """Fetch and parse an RSS/Atom feed. Uses the fixture file when offline=True."""
    try:
        raw = load_fixture(fixture) if offline else fetch_url(url, timeout=timeout)
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        _warn(f"{source_name}: fetch failed ({exc})")
        return []
    return parse_rss(raw, source_name)


def google_news_query_url(query: str, hl: str = "en-AU", gl: str = "AU", ceid: str = "AU:en") -> str:
    """Build a Google News RSS search URL for a query string.

    Google News does not have a documented public API; this RSS search endpoint is
    the same one most people reverse-engineer by hand. It has no authentication and
    no published SLA, so treat it as best-effort and expect it to occasionally
    rate-limit or change shape (see README design notes).
    """
    q = urllib.parse.quote(query)
    return f"https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={ceid}"


# --------------------------------------------------------------------------------
# JSON list APIs (tender portals, exchange announcement feeds, etc.)
# --------------------------------------------------------------------------------


def _dig(obj: Any, dotted_path: str) -> Any:
    """Walk a dotted path ("tender.title") through nested dicts/lists. Returns None
    on any missing key rather than raising, because upstream JSON shapes drift."""
    cur = obj
    for part in dotted_path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        elif isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return None
        else:
            return None
        if cur is None:
            return None
    return cur


DEFAULT_FIELD_MAP = {
    "title": "title",
    "url": "url",
    "published": "published",
    "summary": "summary",
}


def parse_json_items(
    raw: bytes,
    source_name: str,
    items_path: str | None = None,
    field_map: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Turn a JSON API response into normalised items.

    items_path: dotted path to the list of records inside the response (e.g.
    "releases" for an OCDS-shaped tender feed, "data" for a simple wrapper). If
    None, the response itself is assumed to be the list.

    field_map: maps our four normalised fields to dotted paths inside each record.
    Missing fields default to DEFAULT_FIELD_MAP (flat "title"/"url"/"published"/
    "summary" keys), which covers most simple JSON APIs out of the box.
    """
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        _warn(f"{source_name}: could not parse JSON ({exc})")
        return []

    records = _dig(data, items_path) if items_path else data
    if not isinstance(records, list):
        _warn(f"{source_name}: items_path did not resolve to a list, got {type(records)}")
        return []

    fmap = {**DEFAULT_FIELD_MAP, **(field_map or {})}
    items: list[dict[str, Any]] = []
    for rec in records:
        items.append(
            {
                "source": source_name,
                "title": str(_dig(rec, fmap["title"]) or ""),
                "url": str(_dig(rec, fmap["url"]) or ""),
                "published": (_dig(rec, fmap["published"]) or None),
                "summary": str(_dig(rec, fmap["summary"]) or ""),
            }
        )
    return items


def fetch_json(
    url: str,
    source_name: str,
    items_path: str | None = None,
    field_map: dict[str, str] | None = None,
    timeout: int = 20,
    fixture: str | Path | None = None,
    offline: bool = False,
) -> list[dict[str, Any]]:
    """Fetch and parse a JSON list API. Uses the fixture file when offline=True."""
    try:
        raw = load_fixture(fixture) if offline else fetch_url(url, timeout=timeout)
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        _warn(f"{source_name}: fetch failed ({exc})")
        return []
    return parse_json_items(raw, source_name, items_path=items_path, field_map=field_map)


# --------------------------------------------------------------------------------
# Basic HTML list pages (best effort, no HTML parser dependency)
# --------------------------------------------------------------------------------

_LINK_RE = re.compile(r'<a\s+[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")


def parse_html_list(html_bytes: bytes, source_name: str, base_url: str = "") -> list[dict[str, Any]]:
    """Extract (link text, href) pairs from an HTML page with a regex.

    This is deliberately basic: no HTML parser dependency, no JavaScript rendering,
    no pagination handling. It is a starting point for a source that only publishes
    a plain list page with no feed. Expect to tighten item_pattern per site; a
    generic regex over every <a> tag on a page picks up navigation and footer links
    too, so treat the output as raw material to filter, not a finished list.
    """
    try:
        html = html_bytes.decode("utf-8", errors="replace")
    except Exception as exc:  # pragma: no cover - decode errors are rare
        _warn(f"{source_name}: could not decode HTML ({exc})")
        return []

    items: list[dict[str, Any]] = []
    for match in _LINK_RE.finditer(html):
        href, inner = match.group(1), match.group(2)
        text = _TAG_RE.sub("", inner).strip()
        if not text or len(text) < 8:
            continue  # skip icons, "skip to content", empty anchors etc.
        url = urllib.parse.urljoin(base_url, href) if base_url else href
        items.append({"source": source_name, "title": text, "url": url, "published": None, "summary": ""})
    return items


def fetch_html_list(
    url: str,
    source_name: str,
    timeout: int = 20,
    fixture: str | Path | None = None,
    offline: bool = False,
) -> list[dict[str, Any]]:
    """Fetch a plain HTML list page and extract links. See parse_html_list caveats."""
    try:
        raw = load_fixture(fixture) if offline else fetch_url(url, timeout=timeout)
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        _warn(f"{source_name}: fetch failed ({exc})")
        return []
    return parse_html_list(raw, source_name, base_url=url)


# --------------------------------------------------------------------------------
# Filtering and dedupe
# --------------------------------------------------------------------------------


def _parse_date(value: str) -> datetime | None:
    """Try RFC 822 (RSS pubDate) then ISO 8601 (Atom / JSON APIs). Returns None,
    never raises, on anything else: a date we cannot parse is not a reason to drop
    an item (see README design notes on date parsing across portals)."""
    if not value:
        return None
    try:
        dt = parsedate_to_datetime(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (TypeError, ValueError):
        pass
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def filter_since(items: list[dict[str, Any]], since_days: int, now: datetime | None = None) -> list[dict[str, Any]]:
    """Keep items published within the last since_days days.

    Items with a missing or unparseable published date are kept, not dropped: an
    over-eager filter that silently drops undated items is worse than a slightly
    noisy brief. The synthesis prompt is told to flag anything undated.
    """
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=since_days)
    kept = []
    for item in items:
        dt = _parse_date(item.get("published") or "")
        if dt is None or dt >= cutoff:
            kept.append(item)
    return kept


def dedupe_by_url(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop later items that repeat an already-seen URL, keeping the first occurrence.
    Items with no URL are always kept (nothing to dedupe them against)."""
    seen: set[str] = set()
    out = []
    for item in items:
        url = item.get("url") or ""
        if url and url in seen:
            continue
        if url:
            seen.add(url)
        out.append(item)
    return out


# --------------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------------


def fetch_all(config: dict[str, Any], offline: bool = False, since_days: int | None = None) -> dict[str, list[dict[str, Any]]]:
    """Run every source in config["sources"] and return items grouped by source
    group (newsroom_rss, google_news_queries, tender_portals, exchange_announcements,
    trade_press_rss, regulator_rss). Dedupes by URL within each group. A source
    with no fixture in offline mode is skipped with a note, not an error: fixtures
    only need to cover what the tests exercise.

    Recency filtering: on a live run, items are filtered to the last since_days
    (or config["window_days"] if since_days is not given). In offline mode, the
    filter is skipped unless since_days is explicitly passed: fixtures are static
    sample data with fixed dates, and filtering them against the real wall clock
    would mean --offline quietly returns nothing once the fixture dates fall
    outside the window, which is most of the time for anyone who clones this repo
    after the fixture dates. Pass --since-days explicitly if you want to exercise
    the filter itself against fixtures (see tests/test_dedupe.py).
    """
    if since_days is not None:
        effective_since_days: int | None = since_days
    elif offline:
        effective_since_days = None
    else:
        effective_since_days = config.get("window_days", 7)

    def _filter(group_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if effective_since_days is None:
            return group_items
        return filter_since(group_items, effective_since_days)

    sources = config.get("sources", {})
    results: dict[str, list[dict[str, Any]]] = {}

    def run_rss_entry(entry: dict[str, Any]) -> list[dict[str, Any]]:
        name = entry.get("name", entry.get("url", "unnamed"))
        fixture = entry.get("fixture")
        if offline and not fixture:
            _warn(f"{name}: no fixture configured, skipping in offline mode")
            return []
        return fetch_rss(entry.get("url", ""), name, fixture=fixture, offline=offline)

    def run_json_entry(entry: dict[str, Any]) -> list[dict[str, Any]]:
        name = entry.get("name", entry.get("url", "unnamed"))
        fixture = entry.get("fixture")
        if offline and not fixture:
            _warn(f"{name}: no fixture configured, skipping in offline mode")
            return []
        return fetch_json(
            entry.get("url", ""),
            name,
            items_path=entry.get("items_path"),
            field_map=entry.get("field_map"),
            fixture=fixture,
            offline=offline,
        )

    # newsroom_rss: plain RSS/Atom feeds
    group_items = []
    for entry in sources.get("newsroom_rss", []) or []:
        group_items.extend(run_rss_entry(entry))
    results["newsroom_rss"] = dedupe_by_url(_filter(group_items))

    # google_news_queries: build the URL, then treat as RSS
    group_items = []
    for entry in sources.get("google_news_queries", []) or []:
        name = entry.get("name", entry.get("query", "unnamed"))
        fixture = entry.get("fixture")
        if offline and not fixture:
            _warn(f"{name}: no fixture configured, skipping in offline mode")
            continue
        url = google_news_query_url(entry.get("query", ""))
        group_items.extend(fetch_rss(url, name, fixture=fixture, offline=offline))
    results["google_news_queries"] = dedupe_by_url(_filter(group_items))

    # tender_portals: mixed rss / json, type field decides the adapter
    group_items = []
    for entry in sources.get("tender_portals", []) or []:
        if entry.get("type") == "json":
            group_items.extend(run_json_entry(entry))
        else:
            group_items.extend(run_rss_entry(entry))
    results["tender_portals"] = dedupe_by_url(_filter(group_items))

    # exchange_announcements: usually json, but allow rss too
    group_items = []
    for entry in sources.get("exchange_announcements", []) or []:
        if entry.get("type") == "rss":
            group_items.extend(run_rss_entry(entry))
        else:
            group_items.extend(run_json_entry(entry))
    results["exchange_announcements"] = dedupe_by_url(_filter(group_items))

    # trade_press_rss: plain RSS/Atom
    group_items = []
    for entry in sources.get("trade_press_rss", []) or []:
        group_items.extend(run_rss_entry(entry))
    results["trade_press_rss"] = dedupe_by_url(_filter(group_items))

    # regulator_rss: plain RSS/Atom
    group_items = []
    for entry in sources.get("regulator_rss", []) or []:
        group_items.extend(run_rss_entry(entry))
    results["regulator_rss"] = dedupe_by_url(_filter(group_items))

    return results
