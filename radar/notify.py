"""Optional chat notification when a run finishes.

What this does: sends a short message to a Telegram chat once a brief has been
written and logged. Entirely optional: controlled by sinks.telegram.enabled in
radar.yaml, and needs TELEGRAM_BOT_TOKEN + TELEGRAM_CHAT_ID as environment
variables (never in a config file). If either is missing, this no-ops with a
warning rather than failing the run: a chat ping is a nice-to-have, not a reason
to fail a Sunday morning brief that already wrote to disk successfully.

Inputs: the message text and the loaded radar.yaml config dict.
Outputs: none returned. Prints a warning on failure, does not raise.

How to run it: not run directly. Called by radar/run.py as the last step.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from typing import Any


def _warn(msg: str) -> None:
    print(f"[notify] warning: {msg}", file=sys.stderr)


def send_telegram(message: str, config: dict[str, Any]) -> bool:
    """Send message to the configured Telegram chat. Returns True on success,
    False on any failure (missing config, network error, bad token), never
    raises, since a notification failure should not fail the pipeline run.
    """
    telegram_cfg = config.get("sinks", {}).get("telegram", {})
    if not telegram_cfg.get("enabled"):
        return False

    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        _warn("sinks.telegram.enabled is true but TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID "
              "are not set in the environment. Skipping notification.")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    body = json.dumps({"chat_id": chat_id, "text": message}).encode("utf-8")
    req = urllib.request.Request(
        url, data=body, method="POST", headers={"content-type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            resp.read()
        return True
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        _warn(f"Telegram send failed ({exc})")
        return False
