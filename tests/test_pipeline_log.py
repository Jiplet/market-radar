"""Tests for radar.pipeline_log: append-only writes, dedupe on URL and on
entity+headline, and that re-running never rewrites existing history."""

import json

from radar import pipeline_log


def make_event(**overrides):
    base = {
        "date": "2026-08-10",
        "type": "award",
        "entity": "Northbridge Group",
        "headline": "Loses Federal Department facilities contract",
        "value": None,
        "source_url": "https://example.com/a",
        "confidence": "reported",
        "as_at": "2026-08-10",
    }
    base.update(overrides)
    return base


def test_append_events_writes_md_and_jsonl(tmp_path):
    md = tmp_path / "log.md"
    jsonl = tmp_path / "log.jsonl"
    events = [make_event()]
    written = pipeline_log.append_events(events, md, jsonl)
    assert len(written) == 1
    assert "Northbridge Group" in md.read_text()
    lines = jsonl.read_text().strip().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["entity"] == "Northbridge Group"


def test_append_events_dedupes_on_url_across_runs(tmp_path):
    md = tmp_path / "log.md"
    jsonl = tmp_path / "log.jsonl"
    event = make_event()
    pipeline_log.append_events([event], md, jsonl)
    # Same URL, different headline wording: still a duplicate by URL.
    again = make_event(headline="Different wording of the same story")
    written = pipeline_log.append_events([again], md, jsonl)
    assert written == []
    assert len(jsonl.read_text().strip().splitlines()) == 1


def test_append_events_dedupes_on_entity_and_headline_when_no_url(tmp_path):
    md = tmp_path / "log.md"
    jsonl = tmp_path / "log.jsonl"
    event = make_event(source_url=None, headline="Announces restructure")
    pipeline_log.append_events([event], md, jsonl)
    duplicate = make_event(source_url=None, headline="Announces restructure")
    written = pipeline_log.append_events([duplicate], md, jsonl)
    assert written == []


def test_append_events_never_rewrites_existing_history(tmp_path):
    md = tmp_path / "log.md"
    jsonl = tmp_path / "log.jsonl"
    pipeline_log.append_events([make_event(source_url="https://example.com/first")], md, jsonl)
    original_md = md.read_text()
    original_jsonl = jsonl.read_text()

    pipeline_log.append_events([make_event(source_url="https://example.com/second")], md, jsonl)

    # Original content is a strict prefix of the new content: nothing already
    # written was altered, only appended to.
    assert md.read_text().startswith(original_md)
    assert jsonl.read_text().startswith(original_jsonl)
    assert len(jsonl.read_text().strip().splitlines()) == 2


def test_append_events_within_same_run_also_dedupes(tmp_path):
    md = tmp_path / "log.md"
    jsonl = tmp_path / "log.jsonl"
    events = [make_event(), make_event()]  # identical URL, submitted together
    written = pipeline_log.append_events(events, md, jsonl)
    assert len(written) == 1


def test_append_events_empty_list_creates_nothing(tmp_path):
    md = tmp_path / "log.md"
    jsonl = tmp_path / "log.jsonl"
    written = pipeline_log.append_events([], md, jsonl)
    assert written == []
    assert not md.exists()
    assert not jsonl.exists()
