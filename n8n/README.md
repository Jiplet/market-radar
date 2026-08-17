# Running market-radar in n8n instead of Python

`market-radar.workflow.json` is the same pipeline as `radar/run.py` (fan out to
sources, filter and dedupe, synthesise with an LLM, write the outputs) built as
an n8n workflow instead. Use this if you already run n8n and would rather not
manage a scheduled Python process, or if you want the pipeline behind a visual
editor for your team.

## Import

1. In n8n: **Workflows > Import from file**, select `n8n/market-radar.workflow.json`.
2. It imports inactive. Do not activate it until you have replaced the
   placeholders below and run it manually once.

## Placeholders to replace

| Node | Placeholder | Replace with |
|---|---|---|
| Company Newsroom RSS | `https://example.com/newsroom/rss` | your own newsroom/investor RSS feed |
| Google News - Company | `"Acme Services"` | your company name |
| Google News - Competitor | `"Northbridge Group" infrastructure` | a competitor name (duplicate the node per competitor) |
| Tender Portal (AU example) | AusTender URL | your country's tender portal (see `radar.yaml.example` for AU/NZ/US/UK/EU pointers) |
| Exchange Announcements | `https://example.com/asx-api/...` and `YOUR_TICKER` | your exchange announcement API and ticker |
| Trade Press RSS | `https://example.com/trade-press/feed` | an industry publication feed relevant to your sector |
| Regulator Media Releases | `https://example.com/regulator/media-releases/rss` | your sector or competition regulator's feed |
| Build Prompt | `const company = 'Acme Services'` | your company name |
| Commit Brief (optional) | `YOUR_GITHUB_USERNAME/YOUR_REPORTS_REPO` | your reports repo, if you use the git sink |
| Weekly Schedule Trigger | `0 19 * * 6` | your preferred day/time, in UTC |

## Credentials to create

n8n credentials are referenced by name only in the workflow JSON; nothing secret
ships in the file itself.

| Credential name | Type | Used by | Value |
|---|---|---|---|
| `Anthropic API` | Header Auth | LLM Synthesis (Anthropic) | Header name `x-api-key`, value your Anthropic API key |
| `GitHub API` | Header Auth | Commit Brief (optional) | Header name `Authorization`, value `token <fine-grained PAT with Contents: read/write on the reports repo>` |

The Chat Notification node reads `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`
from n8n environment variables (**Settings > Variables**), not from a credential
or a hardcoded value. Delete that node if you are not using Telegram, or swap
the HTTP call for your own chat tool's webhook.

## Swapping the LLM provider or model

The `LLM Synthesis (Anthropic)` node posts directly to
`https://api.anthropic.com/v1/messages`. To use OpenAI instead, point the URL
at `https://api.openai.com/v1/chat/completions`, change the header auth to
`Authorization: Bearer <key>`, and adjust the JSON body to the Chat Completions
shape (`model`, `messages`, no `anthropic-version` header). The `radar/synthesise.py`
Python module already supports both providers if you would rather run this part
locally and only use n8n for the fan-out and sinks.

## Optional sinks

Both `Commit Brief` and `Chat Notification` are optional and disconnected from
anything else downstream: delete either node (or both) if you do not need them.
If you delete both, `Format Brief` becomes the end of the workflow; add a
`Write Binary File` node (n8n running self-hosted with filesystem access) or a
Google Drive / Notion / Slack node instead, using `$json.brief` as the content.

## Differences from the Python runner

The n8n workflow and `radar/run.py` implement the same logic (same filter
window, same prompt shape, same event schema) but are two independent
implementations, not one calling the other. If you change the prompt or the
event schema in one, update the other to match, or pick one and delete the
other from your setup.
