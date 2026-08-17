"""Tests for radar.synthesise: prompt assembly and response parsing. No network
calls: call_llm is never invoked here, only build_prompt and parse_response."""

import json

from radar import synthesise


def make_config():
    return {
        "company": {"name": "Acme Services"},
        "window_days": 7,
        "llm": {"provider": "anthropic", "model": "claude-haiku-4-5-20251001", "max_tokens": 4000},
    }


def test_build_prompt_includes_company_and_items(tmp_path):
    template = tmp_path / "template.md"
    template.write_text("# Weekly market intelligence - {{company}}\n## Executive summary\n")
    items = {
        "newsroom_rss": [
            {"source": "newsroom", "title": "Acme wins contract", "url": "https://example.com/a",
             "published": "2026-08-10", "summary": "A summary."}
        ],
        "tender_portals": [],
    }
    prompt = synthesise.build_prompt(items, make_config(), template)
    assert "Acme Services" in prompt
    assert "Acme wins contract" in prompt
    assert "https://example.com/a" in prompt
    assert "confirmed, reported, or speculated" in prompt
    assert "nothing this period" in prompt  # empty tender_portals group noted, not silently dropped


def test_parse_response_splits_brief_and_events():
    text = (
        "# Weekly market intelligence - Acme Services\n\nSome brief content here.\n\n"
        "```json\n"
        '{"events": [{"date": "2026-08-10", "type": "award", "entity": "Northbridge Group", '
        '"headline": "Loses contract", "value": null, "source_url": "https://example.com/a", '
        '"confidence": "reported", "as_at": "2026-08-10"}]}\n'
        "```\n"
    )
    brief, events = synthesise.parse_response(text)
    assert "Some brief content here." in brief
    assert "```json" not in brief
    assert len(events) == 1
    assert events[0]["entity"] == "Northbridge Group"
    assert events[0]["type"] == "award"
    assert set(events[0].keys()) == set(synthesise.EVENT_FIELDS)


def test_parse_response_no_json_block_returns_whole_text_as_brief():
    text = "Just a plain brief, no structured block."
    brief, events = synthesise.parse_response(text)
    assert brief == text
    assert events == []


def test_parse_response_malformed_json_degrades_gracefully():
    text = "Brief text.\n```json\n{not valid json\n```\n"
    brief, events = synthesise.parse_response(text)
    assert "Brief text." in brief
    assert events == []


def test_parse_response_uses_last_json_block_if_multiple():
    text = (
        "Brief.\n```json\n{\"events\": [{\"entity\": \"first\"}]}\n```\n"
        "more text\n```json\n{\"events\": [{\"entity\": \"second\"}]}\n```\n"
    )
    _brief, events = synthesise.parse_response(text)
    assert len(events) == 1
    assert events[0]["entity"] == "second"


def test_parse_response_ignores_non_list_events():
    text = 'Brief.\n```json\n{"events": "not a list"}\n```\n'
    brief, events = synthesise.parse_response(text)
    assert events == []
