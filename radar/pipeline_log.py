"""Append events to the running pipeline log. Never rewrite history.

What this does: takes the events list a synthesis run produced and appends only
the ones not already logged to two files: a markdown table (for a human skimming
"what happened this quarter") and a JSONL file (for anything that wants to query
it later, such as a script, a notebook, or a dashboard). Dedupe key is the URL
if present, otherwise entity + headline (some events, like a policy change, do
not have a single source URL).

Why append-only: the log is the one artefact in this repo that is supposed to
accumulate. A brief is a snapshot; the log is the record. Rewriting it, even to
"clean it up," throws away the one thing that made it worth keeping: that you
can see what you knew, and when.

Inputs: a list of event dicts (see radar.synthesise.EVENT_FIELDS for the shape)
and the two output file paths.
Outputs: none returned; writes/appends the two files in place. Returns the events
actually appended (i.e. minus duplicates) so callers can report a count.

How to run it: not run directly. Called by radar/run.py after a synthesis call.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

MD_HEADER = "| Date | Type | Entity | Headline | Value | Source | Confidence | As at |\n"
MD_SEPARATOR = "|---|---|---|---|---|---|---|---|\n"


def _dedupe_key(event: dict[str, Any]) -> tuple[str, str]:
    """URL if we have one, else entity+headline. Case-folded so "Northbridge Group"
    and "northbridge group" collide, which matters more than it sounds: the same
    event often shows up worded slightly differently across two sources."""
    url = (event.get("source_url") or "").strip().lower()
    if url:
        return ("url", url)
    entity = (event.get("entity") or "").strip().lower()
    headline = (event.get("headline") or "").strip().lower()
    return ("entity_headline", f"{entity}|{headline}")


def _load_existing_keys_md(path: Path) -> set[tuple[str, str]]:
    """Reconstruct dedupe keys from an existing markdown log by re-parsing its
    table rows. Used when the JSONL file is missing or out of sync, so the two
    files can be regenerated from whichever one survived."""
    keys = set()
    if not path.exists():
        return keys
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|") or line.startswith("| Date") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 8:
            continue
        _date, _type, entity, headline, _value, source, _confidence, _as_at = cells[:8]
        if source and source != "-":
            keys.add(("url", source.lower()))
        else:
            keys.add(("entity_headline", f"{entity.lower()}|{headline.lower()}"))
    return keys


def _load_existing_keys_jsonl(path: Path) -> set[tuple[str, str]]:
    keys = set()
    if not path.exists():
        return keys
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        keys.add(_dedupe_key(event))
    return keys


def _md_row(event: dict[str, Any]) -> str:
    def cell(value: Any) -> str:
        text = "-" if value in (None, "") else str(value)
        return text.replace("|", "/").replace("\n", " ")

    return (
        "| "
        + " | ".join(
            cell(event.get(k))
            for k in ["date", "type", "entity", "headline", "value", "source_url", "confidence", "as_at"]
        )
        + " |\n"
    )


def append_events(
    events: list[dict[str, Any]],
    log_md_path: str | Path,
    log_jsonl_path: str | Path,
) -> list[dict[str, Any]]:
    """Append new (non-duplicate) events to both log files. Returns the events
    actually written. Creates both files with headers if they do not exist yet.
    """
    md_path = Path(log_md_path)
    jsonl_path = Path(log_jsonl_path)

    existing_keys = _load_existing_keys_jsonl(jsonl_path) | _load_existing_keys_md(md_path)

    new_events = []
    seen_this_run: set[tuple[str, str]] = set()
    for event in events:
        key = _dedupe_key(event)
        if key in existing_keys or key in seen_this_run:
            continue
        seen_this_run.add(key)
        new_events.append(event)

    if not new_events:
        return []

    md_path.parent.mkdir(parents=True, exist_ok=True)
    jsonl_path.parent.mkdir(parents=True, exist_ok=True)

    if not md_path.exists() or not md_path.read_text(encoding="utf-8").strip():
        md_path.write_text(MD_HEADER + MD_SEPARATOR, encoding="utf-8")
    with md_path.open("a", encoding="utf-8") as f:
        for event in new_events:
            f.write(_md_row(event))

    with jsonl_path.open("a", encoding="utf-8") as f:
        for event in new_events:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")

    return new_events
