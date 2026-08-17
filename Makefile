# market-radar: convenience targets. See README.md for the full quick start.
#
# Assumes a virtualenv is active (or system Python has requirements.txt
# installed): python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt

.PHONY: test dry-run offline run install-schedule

test:
	python3 -m pytest -q

# Fetch fixtures only, print counts and the assembled prompt. No LLM call, no
# files written, no network. Safe to run with no API key configured.
dry-run:
	python3 -m radar.run --offline --dry-run --config radar.yaml.example

# Fetch fixtures, then call the LLM for real (spends whatever llm.model in the
# config costs for one call). Needs ANTHROPIC_API_KEY (or OPENAI_API_KEY) set.
offline:
	python3 -m radar.run --offline --config radar.yaml.example

# Live run against your own radar.yaml (not the example config). Copy
# radar.yaml.example to radar.yaml and edit it first.
run:
	python3 -m radar.run --config radar.yaml

install-schedule:
	@echo "See schedule/README.md for launchd (macOS) and cron (Linux) setup - not automated here on purpose, since it edits files outside this repo."
