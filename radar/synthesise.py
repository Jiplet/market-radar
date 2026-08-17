"""Turn fetched items into a brief plus a structured event stream.

What this does: assembles a prompt from the fetched items, radar.yaml, and the
brief template, sends it to an LLM, and splits the response into two things:
the markdown brief (for humans) and a JSON array of events (for the running
pipeline log). Three backends: Anthropic (default) or OpenAI, both via an
environment-variable API key, or claude-cli, which shells out to a local Claude
Code installation and needs no API key at all (billed against your Claude
subscription instead). See call_llm() and llm.provider in radar.yaml.example.

Why two outputs from one call: asking the model for prose alone gives you
something to read but nothing to query later ("how many awards did Northbridge
Group pick up this quarter"). Asking for structured JSON alone gives you a
database with no narrative. One call, two outputs, keeps them in sync with each
other because they came from the same read of the same evidence.

Inputs: items dict from radar.fetch.fetch_all, the loaded radar.yaml config dict,
and the brief template file.
Outputs: (brief_markdown: str, events: list[dict]).

How to run it: not run directly. Called by radar/run.py. Set --dry-run there to
see the assembled prompt without spending anything on a model call.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
OPENAI_URL = "https://api.openai.com/v1/chat/completions"

EVENT_FIELDS = ["date", "type", "entity", "headline", "value", "source_url", "confidence", "as_at"]
EVENT_TYPES = ["award", "tender", "renewal", "competitor move", "leadership", "policy", "financial"]
CONFIDENCE_LEVELS = ["confirmed", "reported", "speculated"]


def _format_items(items: dict[str, list[dict[str, Any]]]) -> str:
    """Render the fetched items as a compact, readable block for the prompt.
    Grouped by source category so the model can tell a tender from a newsroom post
    without guessing from the text alone."""
    lines = []
    for group, group_items in items.items():
        lines.append(f"### {group} ({len(group_items)} items)")
        if not group_items:
            lines.append("(nothing this period)")
        for it in group_items:
            published = it.get("published") or "date unknown"
            summary = (it.get("summary") or "").strip()
            summary = (summary[:220] + "...") if len(summary) > 220 else summary
            lines.append(f"- [{published}] {it.get('title', '').strip()}: {it.get('url', '')}")
            if summary:
                lines.append(f"  {summary}")
        lines.append("")
    return "\n".join(lines)


def build_prompt(items: dict[str, list[dict[str, Any]]], config: dict[str, Any], template_path: str | Path) -> str:
    """Build the full synthesis prompt: instructions, the brief template with
    section order, the event schema, and the fetched items as evidence."""
    company = config.get("company", {}).get("name", "the company")
    template = Path(template_path).read_text(encoding="utf-8")
    window_days = config.get("window_days", 7)
    now = datetime.now(timezone.utc)

    instructions = f"""You are a market intelligence analyst for {company}, writing a weekly brief for
that company's bid pipeline team. Use only the evidence provided below under EVIDENCE.
Do not invent facts, values, or outcomes that are not in the evidence.

Rules:
- Cite every material claim: include the source URL next to it.
- Label every claim confirmed, reported, or speculated. "Confirmed" means an official
  announcement or primary source. "Reported" means credible secondary coverage.
  "Speculated" means inferred or rumoured; say so explicitly.
- If a contract or deal value is not disclosed in the evidence, write "not disclosed."
  Never estimate or guess a number.
- Flag anything sourced from an item older than {window_days} days as stale.
- Write in plain, direct, executive-ready language. No filler, no hedging unless the
  uncertainty is genuine.
- Never use an em dash (the long dash character, Unicode U+2014). Use a colon, a comma,
  or split the sentence into two.

Produce TWO outputs, in this exact order:

1. The brief, in markdown, following this template's section order exactly (fill in
   the placeholders, keep the headings):

{template}

2. After the brief, a fenced code block labelled json containing a single JSON object
   with one key, "events", an array of every discrete event you found in the evidence.
   Each event is an object with these exact keys: {", ".join(EVENT_FIELDS)}.
   - "type" must be one of: {", ".join(EVENT_TYPES)}.
   - "confidence" must be one of: {", ".join(CONFIDENCE_LEVELS)}.
   - "value" is the disclosed deal/contract value as a string, or null if not disclosed.
   - "as_at" is the date (YYYY-MM-DD) this event was current as at, usually the source's
     published date.
   - Only include events actually present in the evidence. An empty list is fine.

EVIDENCE (fetched {now.strftime('%Y-%m-%d')}, window {window_days} days):

{_format_items(items)}
"""
    return instructions


def _call_anthropic(prompt: str, model: str, max_tokens: int) -> str:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is not set. Copy .env.example to .env and fill it in.")
    body = json.dumps(
        {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        ANTHROPIC_URL,
        data=body,
        method="POST",
        headers={
            "content-type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read())
    return data["content"][0]["text"]


def _call_openai(prompt: str, model: str, max_tokens: int) -> str:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set. Copy .env.example to .env and fill it in.")
    body = json.dumps(
        {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
    ).encode("utf-8")
    req = urllib.request.Request(
        OPENAI_URL,
        data=body,
        method="POST",
        headers={"content-type": "application/json", "authorization": f"Bearer {api_key}"},
    )
    with urllib.request.urlopen(req, timeout=120) as resp:
        data = json.loads(resp.read())
    return data["choices"][0]["message"]["content"]


def _call_claude_cli(prompt: str, model: str, timeout: int = 300) -> str:
    """Call a local Claude Code installation as the synthesis backend instead of
    a metered API. No API key needed: this is billed against your Claude
    subscription the same as any other Claude Code usage, not against API
    credits, which makes it a useful fallback when you have a subscription but
    no funded API key.

    model here is a short CLI alias ("sonnet", "haiku", "opus"), not the full
    API model string _call_anthropic expects: the two backends take model names
    in different formats, both correct for their own provider.

    Requires the `claude` CLI on PATH and already authenticated (`claude auth
    login` or equivalent). max_tokens from radar.yaml is not enforced by this
    backend: the CLI has no equivalent flag, so a very large brief is possible
    with an unhelpfully small window_days/source list.
    """
    if shutil.which("claude") is None:
        raise RuntimeError(
            "llm.provider is 'claude-cli' but no 'claude' executable was found on PATH. "
            "Install Claude Code, or switch radar.yaml to llm.provider: anthropic or openai."
        )
    try:
        # --setting-sources "" and a neutral cwd keep the operator's own CLAUDE.md,
        # memory and project context out of the model's view: the brief should be
        # built from the evidence in the prompt and nothing else.
        result = subprocess.run(
            ["claude", "-p", prompt, "--model", model, "--output-format", "text",
             "--setting-sources", ""],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=tempfile.gettempdir(),
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"claude CLI call timed out after {timeout}s") from exc
    if result.returncode != 0:
        raise RuntimeError(f"claude CLI exited {result.returncode}: {result.stderr.strip()}")
    return result.stdout


def call_llm(prompt: str, config: dict[str, Any]) -> str:
    """Call the configured LLM provider and return its raw text response.

    Raises urllib.error.URLError/HTTPError on network failure, RuntimeError if
    the relevant API key env var (or the claude CLI) is missing, and ValueError
    on an unknown provider. run.py lets these surface: a failed synthesis call
    should stop the run loudly, not write a broken brief.
    """
    llm_cfg = config.get("llm", {})
    provider = llm_cfg.get("provider", "anthropic")
    model = llm_cfg.get("model", "claude-haiku-4-5-20251001")
    max_tokens = llm_cfg.get("max_tokens", 4000)
    if provider == "anthropic":
        return _call_anthropic(prompt, model, max_tokens)
    if provider == "openai":
        return _call_openai(prompt, model, max_tokens)
    if provider == "claude-cli":
        return _call_claude_cli(prompt, model)
    raise ValueError(f"unknown llm.provider: {provider!r} (use 'anthropic', 'openai', or 'claude-cli')")


_JSON_FENCE_RE = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)


def parse_response(text: str) -> tuple[str, list[dict[str, Any]]]:
    """Split a model response into (brief_markdown, events).

    Looks for the LAST ```json ... ``` fenced block in the response and treats
    everything before it as the brief. If no JSON block is found (the model
    forgot the instruction, or this is being fed a hand-written response in a
    test), returns the whole text as the brief and an empty events list rather
    than raising: a missing structured block should degrade gracefully, not
    break the run.
    """
    matches = list(_JSON_FENCE_RE.finditer(text))
    if not matches:
        return text.strip(), []

    last = matches[-1]
    brief = text[: last.start()].strip()
    try:
        payload = json.loads(last.group(1))
    except json.JSONDecodeError:
        return brief, []

    events = payload.get("events", [])
    if not isinstance(events, list):
        return brief, []

    # Normalise: ensure every expected key is present so downstream code never
    # has to guess. Missing keys become None rather than raising a KeyError.
    normalised = []
    for ev in events:
        if not isinstance(ev, dict):
            continue
        normalised.append({field: ev.get(field) for field in EVENT_FIELDS})
    return brief, normalised


def synthesise(
    items: dict[str, list[dict[str, Any]]],
    config: dict[str, Any],
    template_path: str | Path,
) -> tuple[str, list[dict[str, Any]], str]:
    """End-to-end: build the prompt, call the LLM, parse the response.

    Returns (brief_markdown, events, prompt). The prompt is returned too so
    --dry-run can print exactly what would have been sent without spending
    anything on a call.
    """
    prompt = build_prompt(items, config, template_path)
    raw = call_llm(prompt, config)
    brief, events = parse_response(raw)
    return brief, events, prompt
