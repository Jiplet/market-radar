#!/usr/bin/env bash
# Installs the market-radar launchd job (macOS) for the clone this script lives in.
#
# What it does: substitutes the __REPO__ placeholder in com.example.market-radar.plist
# with this repo's actual absolute path, copies the result to
# ~/Library/LaunchAgents/, and loads it with launchctl. Safe to re-run: it
# unloads any existing copy first.
#
# Inputs: none (reads its own location to find the repo root).
# Outputs: ~/Library/LaunchAgents/com.example.market-radar.plist, loaded.
#
# How to run it: bash schedule/launchd/install.sh
# To remove it again: bash schedule/launchd/uninstall.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
LABEL="com.example.market-radar"
DEST="$HOME/Library/LaunchAgents/$LABEL.plist"

if [ ! -f "$REPO_ROOT/radar.yaml" ]; then
  echo "warning: $REPO_ROOT/radar.yaml does not exist yet."
  echo "Copy radar.yaml.example to radar.yaml and edit it before this job runs for real,"
  echo "or the scheduled run will fail with a config error every time it fires."
fi

mkdir -p "$REPO_ROOT/state"

sed "s#__REPO__#$REPO_ROOT#g" "$SCRIPT_DIR/com.example.market-radar.plist" > "$DEST"

if launchctl list "$LABEL" >/dev/null 2>&1; then
  echo "unloading existing job..."
  launchctl unload "$DEST" || true
fi

launchctl load "$DEST"

echo "installed and loaded: $DEST"
echo "repo path baked in: $REPO_ROOT"
echo ""
echo "test it now without waiting for the schedule:"
echo "  launchctl start $LABEL"
echo "  tail -f $REPO_ROOT/state/run.log"
