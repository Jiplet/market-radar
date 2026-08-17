# market-radar

Scheduled market intelligence for a services company's bid pipeline: fetch public sources, filter and dedupe, synthesise with an LLM, write a brief for humans and an event log for machines, repeat next week.

```mermaid
flowchart LR
    subgraph Sources
        A1[Company newsroom]
        A2[Google News queries]
        A3[Tender portals]
        A4[Exchange announcements]
        A5[Trade press]
        A6[Regulator releases]
    end
    A1 & A2 & A3 & A4 & A5 & A6 --> B[Filter to last N days<br/>Dedupe by URL]
    B --> C[LLM synthesis<br/>fixed brief template]
    C --> D1[Weekly brief<br/>reports/YYYY-MM-DD-brief.md]
    C --> D2[Event log<br/>pipeline-log.md + .jsonl]
    D1 --> E1[git sink]
    D1 --> E2[chat sink]
```

## The idea

Most of what a bid pipeline team wants to know is already public: who won what,
who is retendering, what a competitor's newsroom just posted, what a regulator
just published. The work is not finding it, it is checking a dozen places every
week, filtering out what does not matter, and remembering what you already knew
so you notice what changed. That is bookkeeping, and bookkeeping decays fast:
an item that mattered on Monday is noise by the following Monday if nobody
looked at it.

The insight this repo builds on: separate the two things a brief actually does.
One is a snapshot for a human to read on a Monday morning. The other is a
record, an append-only stream of discrete events (an award, a tender, a
leadership move) that you can query later ("how many times has this competitor
lost an incumbency this year"). A chat message or a one-off report gives you
the first and throws away the second. Running the same synthesis call every
week and asking it for both, in one call, keeps a narrative you can read and a
database you can query in sync with each other, because they came from reading
the same evidence at the same time.

This is an idea file plus a working reference implementation. It is not a
product and I am not going to support it as one. The RSS parsing is
regex-and-stdlib, not a hardened feed reader. The tender portal adapter is one
plausible shape for one API, not a maintained integration. Feeds change without
notice; expect to fix something within the first month of running this for
real.

## What happens each Sunday morning

1. The scheduler (launchd or cron, see `schedule/`) runs `python -m radar.run --config radar.yaml`.
2. `radar/fetch.py` pulls every source in `radar.yaml`: RSS/Atom feeds, JSON list
   APIs, a couple of Google News queries built on the fly, one basic HTML list
   page adapter for sources with no feed. Each source that fails (dead URL,
   timeout, malformed response) is skipped with a warning, not a crash.
3. Items are filtered to the last `window_days` (7 by default) and deduped by
   URL, per source group.
4. `radar/synthesise.py` builds one prompt from the filtered items plus
   `templates/weekly-brief.md`, and sends it to an LLM (Anthropic by default,
   OpenAI optional, or claude-cli if you have Claude Code but no funded API
   key). The prompt asks for two things in one response: the brief in a fixed
   section order, and a fenced JSON block of discrete events.
5. `radar/run.py` writes the brief to `reports/YYYY-MM-DD-brief.md` and appends
   any new events to `pipeline-log.md` and `pipeline-log.jsonl`, deduped against
   everything already logged.
6. If configured, it pings a chat channel and/or lets a git sink commit the new
   files. Both are optional and off by default.

## Quick start

Prerequisites: Python 3.10+, and either an Anthropic or OpenAI API key, or a
local Claude Code installation you are already logged into (set
`llm.provider: claude-cli` in `radar.yaml` and skip the API key entirely). Only
needed once you go past `--dry-run`.

```bash
git clone https://github.com/Jiplet/market-radar.git && cd market-radar
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env            # then fill in ANTHROPIC_API_KEY (or OPENAI_API_KEY) - skip this if using claude-cli
cp radar.yaml.example radar.yaml   # then edit it for your own company - see Adapting below

# No network, no LLM call, no files written. Prints item counts per source and
# the exact prompt that would be sent.
python -m radar.run --offline --dry-run --config radar.yaml.example

# Still offline (uses the fixtures/ sample data), but this one spends a real
# LLM call. Confirms the whole pipeline end to end before you touch a live URL.
python -m radar.run --offline --config radar.yaml.example

# Live: fetches your real sources, using your own radar.yaml.
python -m radar.run --config radar.yaml
```

Expected output from the dry run: a list of item counts per source group (most
will be 0 against the fictional example config until you have live URLs), then
the full assembled prompt printed to the terminal. Expected output from the
offline run: `reports/YYYY-MM-DD-brief.md` written, `N new event(s) logged`
printed, and `pipeline-log.md` / `pipeline-log.jsonl` created or appended to.

Run the tests any time with `make test` or `pytest -q`. Schedule it for real
with `schedule/launchd/` (macOS) or `schedule/cron.example` (Linux); see
`schedule/README.md`.

## What's here

| Path | What it is | When you touch it |
|---|---|---|
| `radar.yaml.example` | Config template: company, competitors, clients, sources, LLM, sinks | Copy to `radar.yaml`, edit once, revisit when sources change |
| `radar/fetch.py` | RSS/Atom, JSON API, basic HTML, and Google News adapters, plus filter and dedupe | When a source changes shape or you add a new source type |
| `radar/synthesise.py` | Prompt assembly, LLM call (Anthropic/OpenAI/claude-cli), response parsing | When you change the brief template or the event schema |
| `radar/pipeline_log.py` | Append-only event log writer, dedupe on URL or entity+headline | Rarely; this is meant to be stable |
| `radar/notify.py` | Optional Telegram ping | If you swap in a different chat tool |
| `radar/run.py` | The CLI entry point: fetch -> synthesise -> write -> log -> notify | Rarely |
| `templates/weekly-brief.md` | The brief's fixed section order | When you want different sections |
| `n8n/market-radar.workflow.json` | The same pipeline as an importable n8n workflow | If you run n8n instead of a Python scheduler |
| `.claude/skills/market-radar/SKILL.md` | Ad-hoc research skill: 4 modes for one-off questions | When you want intelligence between scheduled runs |
| `prompts/market-radar-adhoc.md` | Plain-text version of the ad-hoc skill, no tool harness needed | Same as above, without a skill-capable client |
| `schedule/` | launchd plist, cron line, and setup instructions | Once, when you first schedule it |
| `fixtures/` | Synthetic sample data (fictional companies) for offline runs and tests | When you add a new source type and need a fixture for it |
| `examples/` | One real (or clearly marked hand-authored) run's output | Reference only |
| `tests/` | pytest suite, no network | When you change fetch/synthesise/log logic |

## Adapting it to your setup

Everything specific to you lives in `radar.yaml` (gitignored; start from
`radar.yaml.example`). Every field has a one-line comment in the file itself.
The parts worth knowing about before you start editing:

- **Your company and competitors**: `company`, `competitors`, `clients`,
  `sectors`, `keywords`. These feed both the fetch step (Google News queries are
  built from them) and the synthesis prompt (so the model knows what it is
  writing about).
- **Your country's tender portal**: the example config wires up AusTender
  (Australia) and GETS (New Zealand) as a JSON and an RSS adapter respectively.
  Pointers for SAM.gov (US), Contracts Finder (UK), and TED (EU) are in the
  comments; none of the three are wired up here since none were tested against
  live data for this repo. The two adapter shapes (`type: json` with an
  `items_path` and `field_map`, or `type: rss`) cover most portals; you should
  not need a new adapter function for a new country.
- **Fixtures**: each source entry can have a `fixture:` path. Offline runs
  (`--offline`) use it instead of a live request; live runs ignore it. Add a
  fixture whenever you add a source, so you can test it without waiting for a
  live match.
- **Your chat tool**: `radar/notify.py` implements Telegram. Swap the HTTP call
  for Slack, Discord, or whatever you use; the interface (`send_telegram(message,
  config) -> bool`) is small enough to copy and adjust.
- **n8n instead of Python**: `n8n/market-radar.workflow.json` is a parallel
  implementation of the same pipeline, not a wrapper around the Python one. See
  `n8n/README.md` for which placeholders to replace and which credentials to
  create.

## Design notes

**Why a fixed brief template.** An LLM asked to "write a market brief" free-form
will vary section order and headings run to run, which makes five weeks of
briefs hard to skim together. `templates/weekly-brief.md` is filled in, not
generated from scratch, every time.

**Why events are extracted as JSON alongside the prose, in the same call.**
Two separate calls (one for the narrative, one for structured extraction) cost
twice as much and can disagree with each other if the model reads the evidence
slightly differently each time. One call, asked for both outputs in a fixed
order, keeps them consistent by construction. `radar/synthesise.py` splits on
the last fenced ` ```json ` block in the response; if the model forgets it
(happens occasionally with smaller models), the whole response degrades
gracefully to "brief only, no events" instead of raising.

**Why dedupe on URL, and on entity+headline as a fallback.** Most events have a
canonical source URL, and two mentions of the same award nearly always share
one, even from different feeds. Some do not: a policy change reported without
a stable link, or the same story picked up by two outlets with different URLs
but describing the identical event. Entity+headline (case-folded) catches the
second case at the cost of occasionally merging two genuinely different events
from the same company with very similar wording. That tradeoff favours a
smaller log over a noisier one; adjust `pipeline_log._dedupe_key` if your
sources make the opposite tradeoff better for you.

**Confirmed vs. reported vs. speculated, and the "as at" date.** The prompt
requires every event to carry one of these three confidence labels and a date
it was current as at. This is the difference between a brief you can act on and
one you have to re-verify before you act on it: "Northbridge Group lost the
contract" reads very differently once you know it is speculated from one
unconfirmed trade press line versus confirmed by an official notice.

**Why the offline fixtures don't filter by wall-clock date.** The first version
of this filtered fixture items the same way as live items, against the real
current date. That meant `--offline` silently returned zero items for anyone
running it more than `window_days` after the fixture dates were written, which
is most people, most of the time (see `radar/fetch.py::fetch_all` and
`tests/test_dedupe.py`). Offline mode now skips the recency filter unless you
explicitly pass `--since-days`, since fixtures are static sample data, not a
simulation of "publishing right now."

**Why a claude-cli backend exists alongside two API backends.** `_call_claude_cli`
in `radar/synthesise.py` shells out to a local Claude Code installation
(`claude -p <prompt> --model <alias> --output-format text --setting-sources ""`,
run from a neutral directory so your own CLAUDE.md and memory stay out of the
brief) instead of calling an API directly. It exists for the case where you have a Claude subscription
but no funded API key: no credit balance to spend means no API call, but Claude
Code usage is billed differently. It takes a short model alias ("sonnet",
"haiku", "opus"), not the full API model string the other two backends expect,
and it does not honour `max_tokens` since the CLI has no equivalent flag.
`examples/2026-08-17-brief.md` was produced through this backend for exactly
that reason; see its header note for the full story. The Anthropic and OpenAI
backends are exercised in `tests/test_llm_backends.py` against a mocked HTTP
response, not by a live call: worth a real end-to-end run with a funded key
before you rely on either one for real.

**What broke, running the original of this since March 2026**: Google News RSS
occasionally rate-limits on a shared IP (n8n cloud, a shared runner, anything
not a residential address) - build in retry or accept the occasional gap.
Government tender APIs change their JSON shape without a changelog entry more
often than their RSS feeds change format, which is one reason the JSON adapter
takes an explicit `items_path` and `field_map` rather than assuming a shape.
Date parsing across portals is inconsistent enough (RFC 822, ISO 8601, and at
least one portal that used neither) that `radar/fetch.py::_parse_date` tries
two formats and, on failure, keeps the item rather than dropping it silently.

## Limitations and non-goals

- Not a hardened feed reader. XML parsing uses the Python standard library's
  `xml.etree.ElementTree`, which does not resolve external entities but is not
  hardened against entity-expansion payloads; swap in `defusedxml` if you are
  pointing this at a source you do not trust.
- The Google News adapter uses an undocumented, unauthenticated RSS endpoint.
  It has no SLA and can change or rate-limit without notice.
- The tender portal `field_map` in `radar.yaml.example` is one plausible shape
  for AusTender's OCDS API, not verified against the live endpoint at the time
  of writing. Check the current API docs before relying on it.
- The basic HTML list adapter (`fetch_html_list`) is a last resort for a source
  with no feed at all: no JavaScript rendering, no pagination, picks up
  navigation links along with real content. Expect to filter its output more
  than the feed-based adapters.
- No deduping across a full historical backfill: the log dedupes against
  whatever is already in `pipeline-log.md`/`.jsonl`, so if you delete those
  files and re-run, you will get repeats of anything still inside the fetch
  window.
- Not a notification-first tool. It is designed to write to a log you query,
  not to be the first place you see urgent news; the chat sink is a convenience
  ping, not an alerting system.

## FAQ

**Can I use a different LLM?** `radar/synthesise.py` supports three backends via
`llm.provider` in `radar.yaml`: Anthropic and OpenAI (each needs its own
environment variable, `ANTHROPIC_API_KEY` or `OPENAI_API_KEY`, neither
hardcoded anywhere), and claude-cli, which shells out to a local, already
logged-in Claude Code installation and needs no API key at all, billed against
your Claude subscription instead. Useful if you have a subscription but no
funded API key.

**Does this replace a paid market intelligence service?** No. It replaces the
manual weekly check of a dozen public sources you would otherwise do yourself,
using only what those sources publish for free. It does not have access to
anything a paid service's proprietary data or analyst judgement would add.

**Why is the sample data so obviously fake?** So you can run the whole pipeline
before you have touched a single real URL, and so nothing in this public repo
implies it names or reveals anything about a real company. See `fixtures/`.

**What happens if a source is temporarily down?** It is skipped for that run
with a warning printed to stderr; every other source still runs, and the brief
notes how many source groups failed. Nothing crashes the run over one dead feed.

**Can I run this more or less often than weekly?** Yes: it is a CLI invocation
on a schedule you control (`schedule/`), not a fixed weekly job. Adjust
`window_days` in `radar.yaml` to match your actual run frequency, or the filter
window and your run cadence will drift apart.

## Related

- `.claude/skills/market-radar/SKILL.md` and `prompts/market-radar-adhoc.md` for
  one-off questions between scheduled runs, using the same confirmed/reported/
  speculated discipline as the scheduled brief.

## Licence

MIT. See `LICENSE`.
