---
name: market-radar
description: Research and deliver structured market intelligence on competitors, contracts, tenders, and market movements for a services company's bid pipeline.
---

# Skill: market radar (ad-hoc)

This is the on-demand counterpart to the scheduled pipeline in `radar/run.py`.
Use it when someone asks a specific question between scheduled runs, rather than
waiting for the next brief. Read `radar.yaml` first if one exists in the
workspace: it has your company name, competitors, clients, sectors, and sources
already defined, so you are not starting from nothing.

## When to invoke

- "who won [contract/tender]", "what's [competitor] doing", "market intel on [topic]"
- "competitor profile", "contract award", "tender intelligence", "work-winning"
- Someone names a specific competitor or a specific contract/tender
- "what are we competing against", "market update", "pipeline intel"

## Step 1: Classify the request

Identify which mode applies before researching. If the request spans more than
one, note that and structure the output with more than one section.

| Mode | Description |
|---|---|
| **Competitor profile** | Deep dive on a specific company |
| **Contract/tender intel** | A specific contract award or upcoming tender |
| **Market scan** | Broader sector or industry update |
| **Work-winning context** | Intelligence to support a bid or client conversation |

## Step 2: Research

Search the web. Cover the source types your `radar.yaml` lists, adapted to the
question:

- **Exchange announcements & investor docs** for any listed entity involved (your
  company, competitors, clients)
- **Tender portals** for your country and sector (see `radar.yaml.example` for
  AU/NZ examples and US/UK/EU pointers)
- **Industry publications** relevant to your sectors
- **News & press**: company newsrooms, business press, wire services
- **Government budgets and policy**: infrastructure/procurement pipelines, sector
  policy statements
- **Contract registers** where the relevant agencies publish awards publicly

Search broadly first, then drill into specifics. Note the date of every source.

## Step 3: Structure the output

### Competitor profile

| Section | Content |
|---|---|
| Company snapshot | Revenue, headcount, sectors, ownership structure (listed/private/subsidiary) |
| Recent wins | Contract awards in the last 12 months, values where disclosed |
| Recent losses | Contracts lost, not renewed, or retendered |
| Strategic moves | M&A, restructures, leadership changes, market entries/exits |
| Relevance to you | Where you compete head-to-head; where you don't |
| Strengths / vulnerabilities | What they do well; where you have a credible advantage |

### Contract / tender intel

| Section | Content |
|---|---|
| Contract details | Name, client, estimated value, duration, scope, location |
| Award details | Winner, award date, any public commentary from client or awardee |
| Known bidders | Entities known to have bid (news, announcements, market intelligence) |
| Scope analysis | Services in scope, sectors covered, geographic footprint |
| Relevance | Whether you bid, could have bid, or should track the renewal |
| Comparable contracts | Similar contracts you hold or adjacent pipeline opportunities |

### Market scan

| Section | Content |
|---|---|
| Key movements | Contract awards, M&A, leadership changes, regulatory changes in the last 90 days |
| Pipeline | Known upcoming tenders, contract renewals, or procurement events |
| Trends | Pricing direction, consolidation signals, technology adoption, policy changes |
| Implications | What this means for positioning, strategy, or specific business units |

### Work-winning context

Lead with: what does the client care about, who else is likely bidding, and what
is your differentiated position. End with a recommended angle or emphasis for
the bid narrative.

## Step 4: Deliver

### In-conversation (default)

Present the full structured output in markdown. Always include:

- Source citations (URL or publication + date) for every material claim
- An "as at [date]" flag on time-sensitive intelligence
- A closing **"so what"** paragraph: what to DO with this information

### Document output (if requested)

Generate a document using whatever tooling your workspace uses for that format
(the original of this skill used python-docx for Word output; adapt to yours).
Structure: cover/title -> executive summary -> the relevant mode's sections
above -> sources appendix.

## Rules

- **Cite every claim.** URL, publication name, and date. No exceptions.
- **Never fabricate** contract values, award details, or bid outcomes. If not
  publicly available: "not disclosed" or "not confirmed."
- **Distinguish confirmed vs. reported vs. speculated.** Label rumours or
  inferred intelligence explicitly, the same three-way split `radar/synthesise.py`
  uses for the scheduled brief's event log.
- **Flag staleness.** If a source is older than 90 days, say so.
- **Be specific about action.** End every output with what to DO, not just what
  the market IS doing.
- **Tone:** analyst-grade, direct, no padding, no hedging unless the uncertainty
  is genuine.

## Related

- `radar.yaml` (or `radar.yaml.example`) for your company/competitor/client/sector
  configuration, so you are not re-deriving it each time.
- `prompts/market-radar-adhoc.md` for a plain-LLM version of this skill, usable
  outside a tool-calling harness.
- `templates/weekly-brief.md` for the fixed section order the scheduled pipeline
  uses, if you want this ad-hoc output to read consistently with the weekly brief.
