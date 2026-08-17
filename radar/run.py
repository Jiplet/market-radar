"""The weekly (or on-demand) pipeline runner: fetch -> synthesise -> write -> log -> notify.

What this does: loads radar.yaml, fetches every configured source, hands the
results to the LLM for synthesis, writes the resulting brief to reports/, appends
any new events to the pipeline log, and (if enabled) pings a chat. This is the one
thing a scheduler (launchd or cron, see schedule/) needs to call.

Inputs: --config path to a radar.yaml (or radar.yaml.example to try it before you
have your own), plus flags below.
Outputs: reports/YYYY-MM-DD-brief.md, pipeline-log.md, pipeline-log.jsonl (paths
configurable via sinks in radar.yaml). Exit code 0 on success, 1 on a fetch/config
error before any output is written, 2 on a synthesis failure after fetch succeeded.

How to run it:
    python -m radar.run --offline --dry-run --config radar.yaml.example
    python -m radar.run --offline --config radar.yaml.example   # spends the one real call
    python -m radar.run --config radar.yaml                     # live fetch, your own config

Flags:
    --dry-run     Fetch only. Print item counts per source and the assembled
                  prompt. No LLM call, no files written. Use this to sanity-check
                  a new radar.yaml before spending anything on synthesis.
    --offline     Use the fixture files declared in radar.yaml instead of live
                  HTTP requests. Combine with --dry-run for a fully offline,
                  no-network check; combine without --dry-run to test synthesis
                  end to end without waiting on live feeds.
    --since-days  Override window_days from the config for this run only.
    --config      Path to the YAML config file. Required.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from radar import fetch as fetch_mod
from radar import notify as notify_mod
from radar import pipeline_log as log_mod
from radar import synthesise as synth_mod

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TEMPLATE = REPO_ROOT / "templates" / "weekly-brief.md"


def load_config(path: str | Path) -> dict:
    with open(path, encoding="utf-8") as f:
        config = yaml.safe_load(f)
    if not isinstance(config, dict):
        raise ValueError(f"{path}: expected a YAML mapping at the top level")
    return config


def _resolve(base: Path, relative: str) -> Path:
    """Resolve a sink path from radar.yaml relative to the repo root, so the tool
    behaves the same whichever directory you run it from."""
    p = Path(relative)
    return p if p.is_absolute() else base / p


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m radar.run", description=__doc__)
    parser.add_argument("--config", required=True, help="path to radar.yaml")
    parser.add_argument("--dry-run", action="store_true", help="fetch and print only, no LLM call, no files written")
    parser.add_argument("--offline", action="store_true", help="use fixture files instead of live HTTP requests")
    parser.add_argument("--since-days", type=int, default=None, help="override window_days for this run")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    config_path = Path(args.config)
    base_dir = config_path.resolve().parent

    try:
        config = load_config(config_path)
    except (OSError, yaml.YAMLError, ValueError) as exc:
        print(f"error loading {config_path}: {exc}", file=sys.stderr)
        return 1

    print(f"[run] fetching sources (offline={args.offline}) ...")
    try:
        items = fetch_mod.fetch_all(config, offline=args.offline, since_days=args.since_days)
    except Exception as exc:  # noqa: BLE001 - a fetch bug should not look like a silent hang
        print(f"error during fetch: {exc}", file=sys.stderr)
        return 1

    total = 0
    for group, group_items in items.items():
        print(f"  {group}: {len(group_items)} items")
        total += len(group_items)
    print(f"[run] {total} items total after filter + dedupe")

    if args.dry_run:
        prompt = synth_mod.build_prompt(items, config, DEFAULT_TEMPLATE)
        print("\n[run] --dry-run: assembled prompt follows, no LLM call made\n")
        print(prompt)
        return 0

    print("[run] calling the LLM for synthesis ...")
    try:
        brief, events, _prompt = synth_mod.synthesise(items, config, DEFAULT_TEMPLATE)
    except Exception as exc:  # noqa: BLE001 - surface any synthesis failure clearly
        print(f"error during synthesis: {exc}", file=sys.stderr)
        return 2

    sinks = config.get("sinks", {})
    reports_dir = _resolve(base_dir, sinks.get("reports_dir", "reports"))
    reports_dir.mkdir(parents=True, exist_ok=True)
    date_str = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d")
    brief_path = reports_dir / f"{date_str}-brief.md"
    brief_path.write_text(brief, encoding="utf-8")
    print(f"[run] wrote {brief_path}")

    log_md = _resolve(base_dir, sinks.get("pipeline_log_md", "pipeline-log.md"))
    log_jsonl = _resolve(base_dir, sinks.get("pipeline_log_jsonl", "pipeline-log.jsonl"))
    new_events = log_mod.append_events(events, log_md, log_jsonl)
    print(f"[run] logged {len(new_events)} new event(s) of {len(events)} found ({log_md.name}, {log_jsonl.name})")

    telegram_cfg = sinks.get("telegram", {})
    if telegram_cfg.get("enabled"):
        message = f"Market radar brief ready: {brief_path.name}\n{len(new_events)} new event(s) logged."
        sent = notify_mod.send_telegram(message, config)
        print(f"[run] telegram notification: {'sent' if sent else 'skipped/failed'}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
