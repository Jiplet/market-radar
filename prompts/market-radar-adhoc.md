# Market radar: ad-hoc research prompt

A plain-text version of `.claude/skills/market-radar/SKILL.md` for use directly
with any LLM that has web search or browsing available, outside a tool-calling
harness. Copy the block below, fill in the bracketed parts, and paste it in.

```
You are a market intelligence analyst for [YOUR COMPANY], a [SECTOR] services
company. I need intelligence on: [YOUR QUESTION].

First, classify this as one of four modes and tell me which you picked:
1. Competitor profile - a deep dive on a specific company
2. Contract/tender intel - a specific contract award or upcoming tender
3. Market scan - a broader sector or industry update
4. Work-winning context - intelligence to support a bid or client conversation

Then research it using web search. Cover, as relevant to the question:
- Exchange announcements and investor documents for any listed entity involved
- Government tender portals in [YOUR COUNTRY/COUNTRIES]
- Industry publications in [YOUR SECTOR]
- News and press coverage, including company newsrooms
- Government budget and policy documents relevant to the sector
- Public contract registers, where the relevant agency publishes awards

Structure your answer using the table for whichever mode you picked:

COMPETITOR PROFILE: company snapshot (revenue, headcount, sectors, ownership) |
recent wins (12 months, values where disclosed) | recent losses | strategic
moves (M&A, restructures, leadership, market entry/exit) | relevance to us |
strengths and vulnerabilities

CONTRACT/TENDER INTEL: contract details (name, client, value, duration, scope,
location) | award details (winner, date, public commentary) | known bidders |
scope analysis | relevance to us | comparable contracts

MARKET SCAN: key movements (last 90 days) | pipeline (upcoming tenders/renewals)
| trends (pricing, consolidation, technology, policy) | implications for us

WORK-WINNING CONTEXT: what the client cares about | who else is likely bidding |
our differentiated position | recommended angle for the bid narrative

Rules, no exceptions:
- Cite every material claim with a URL or publication name and a date.
- Never invent a contract value, award outcome, or bid detail. If it is not
  publicly disclosed, write "not disclosed" or "not confirmed" - do not estimate.
- Label every claim confirmed (official announcement or primary source), reported
  (credible secondary coverage), or speculated (inferred or rumoured) - and say
  which, explicitly, next to the claim.
- If your best source for something is older than 90 days, flag it as stale.
- End with a "So what" paragraph: what should I actually DO with this, and who
  should own the follow-up. Not a restatement of what the market is doing.
- Direct, analyst-grade tone. No padding, no hedging unless the uncertainty is
  genuine.
```

## Notes

- Swap `[YOUR COMPANY]`, `[SECTOR]`, `[YOUR QUESTION]`, and `[YOUR COUNTRY/COUNTRIES]`
  for your own. If you keep a `radar.yaml`, copy its `company`, `sectors`, and
  `competitors` fields in rather than retyping them each time.
- This prompt assumes the model you are using can browse or search the web. If
  it cannot, you will need to paste in source material yourself, and the model
  can only work with what you gave it: say so up front so it does not silently
  fabricate coverage it never saw.
- For the scheduled, structured-event-log version of this (the one that feeds
  a running log rather than a one-off answer), see `templates/weekly-brief.md`
  and `radar/synthesise.py`.
