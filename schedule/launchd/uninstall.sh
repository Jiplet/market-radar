#!/usr/bin/env bash
# Removes the market-radar launchd job installed by install.sh.
#
# What it does: unloads and deletes ~/Library/LaunchAgents/com.example.market-radar.plist.
# Does not touch anything inside this repo (radar.yaml, state/, reports/ are left alone).
#
# Inputs: none.
# Outputs: none (removes the installed plist).
#
# How to run it: bash schedule/launchd/uninstall.sh

set -euo pipefail

LABEL="com.example.market-radar"
DEST="$HOME/Library/LaunchAgents/$LABEL.plist"

if [ -f "$DEST" ]; then
  launchctl unload "$DEST" 2>/dev/null || true
  rm "$DEST"
  echo "removed $DEST"
else
  echo "nothing to remove: $DEST does not exist"
fi
