# gmail-ctrl

A CLI tool that digs through your unread Gmail inbox, judges it with AI, and hands you back a prioritized todo list with one-click links back to every email.

**Runs entirely on your machine.** Your emails never leave your computer — the tool talks directly to Gmail via OAuth and to your own Azure OpenAI deployment. No third-party servers, no cloud sync, no data retention.

Built for the person with 2000+ unread emails and no shame about it.

---

## What it does

1. **Fetches** all unread emails via the Gmail API (batched, rate-limit-safe)
2. **Summarizes** each email with Azure OpenAI — category, one-line summary, action item, priority score
3. **Auto-archives** stale emails (past events, expired promos, old automated notifications)
4. **Roasts your inbox** — infers a persona from your email habits, then generates 14 personalized roast lines
5. **Writes a report** as both `todos.md` and `todos.html`

The HTML report has search, priority filtering, checkboxes, and direct links back to Gmail.

---

## Setup

### 1. Prerequisites

- Python 3.11+
- [`uv`](https://github.com/astral-sh/uv) for dependency management
- An [Azure OpenAI](https://azure.microsoft.com/en-us/products/ai-services/openai-service) deployment
- A Google Cloud project with the Gmail API enabled

### 2. Install

```bash
git clone <repo>
cd gmail-ctrl
uv venv .venv
source .venv/bin/activate
uv pip install -e .
```

### 3. Google Cloud credentials

1. Go to [Google Cloud Console](https://console.cloud.google.com/) → APIs & Services → Credentials
2. Create an OAuth 2.0 Client ID (Desktop app)
3. Download as `credentials.json` and place it in the project root

### 4. Environment variables

Copy `.env.example` to `.env` and fill in your values:

```env
AZURE_OPENAI_ENDPOINT=https://your-resource.openai.azure.com/
AZURE_OPENAI_API_KEY=your-api-key
AZURE_OPENAI_DEPLOYMENT=gpt-4o
AZURE_OPENAI_API_VERSION=2024-02-01
```

---

## Usage

```bash
gmail-ctrl
```

On first run, a browser window opens for Gmail OAuth. The token is cached in `token.json` for subsequent runs.

### Options

| Flag | Default | Description |
|------|---------|-------------|
| `--limit N` | `2000` | Max unread emails to fetch and process |
| `--report-only` | — | Skip fetch/summarize, regenerate output files from DB |

### Examples

```bash
# Process up to 2000 unread emails (default)
gmail-ctrl

# Quick test run with 20 emails
gmail-ctrl --limit 20

# Regenerate todos.md and todos.html without hitting Gmail or the LLM
gmail-ctrl --report-only
```

---

## Output

### `todos.html` (recommended)

A self-contained dashboard — open it in any browser, no server needed.

- Priority filter bar (P5 critical → P1 noise)
- Live search across all emails
- Checkboxes on action items
- Direct links to each email in Gmail
- Executive TL;DR digest at the top

### `todos.md`

Same content as a Markdown file, for viewing in editors or note-taking apps.

Here's what a real run looks like:

```markdown
## TL;DR
> The most urgent item is the CS feedback survey from the Associate Dean,
> which appears multiple times and should be completed promptly.
> Overall, your inbox is heavy on repetitive action items and survey requests.

## Action Required (22)
- [ ] 🚨 [DROP EVERYTHING] Complete mid-semester feedback survey — Final reminder.
- [ ] 🔥 [This Week Or Else] Submit TA evaluations by deadline — Extended to Oct 16, 9am.
- [ ] 📬 [Probably Should] Pick up delivery at front desk. — UPS box ready for pickup.
- [ ] 📬 [Probably Should] Pick up delivery at front desk. — USPS box ready for pickup.
- [ ] 📬 [Probably Should] Pick up delivery at front desk. — USPS box ready for pickup.
- [ ] 📬 [Probably Should] Pick up delivery at front desk. — USPS box ready for pickup.
  (your package has been waiting longer than your replies)

## Archived (203)
- Pumpkin Decorating Contest happening today at Masters' Studio. past event
- Reminder for Gratitude Tree event today at 11:30 AM. past event
- Games & Coffee event happening now in Master's Studio. past event
- Cornell encourages use of non-toxic ammo for hunters. newsletter/past news
- Trello promo about saving time with automation commands. · Taco from Trello <taco@trello.com>
- Weekly Canvas notifications report for week ending Oct 28. automated notification older than 7 days
- Tram service between Manhattan and Roosevelt Island restored. old service update
- StoryMaps Premium free trial has ended. expired promo
```

### Priority scale

| Score | Label | Meaning |
|-------|-------|---------|
| 5 | DROP EVERYTHING | Hard deadline today/tomorrow, legal/financial urgency |
| 4 | This Week Or Else | Named deadline within 7 days, direct ask |
| 3 | Probably Should | Action needed, no stated deadline |
| 2 | It Knows You Saw It | FYI, soft ask |
| 1 | Cornell Chronicle (Again) | Newsletter, promo, automated noise |

### `roast_log.md`

A running log of every inbox roast session — timestamped persona profiles and roast lines. Accumulates over time.

Each run first infers a **persona** from your inbox habits, then uses it to generate 14 targeted roast lines:

> *You are a perpetually overwhelmed grad student drowning in institutional spam, academic bureaucracy, and tech-laden regrets. You signed up for every campus newsletter out of FOMO and possibly mild panic, but now ghost the lot. Your fatal flaw: chronic avoidance, especially when "action required" flashes in the subject line.*

```
- Your relationship with unread emails is longer than most marriages.
- You are so unreachable even Anthropic AI flagged you as a lost cause.
- NCRC sent 12 emails. Your response rate is a flatlined EKG.
- Google Scholar Alerts: You are cited less than Bigfoot.
- Academic Affairs: We see your grades and your Gmail. Both tragic.
- Career Management sent 34 desperate pleas. You left them all on read.
- The Graduate School: 36 chances to help. You used none. Academic masochist.
- If unread emails were friends, you would finally be popular.
- You skipped more emails than you skipped classes, no wonder your life is on mute.
- Procrastination is not a personality. It is the only thing you finish on time.
```

---

## LLM backend

This project uses the **Azure OpenAI Responses API** (`client.responses.create`) — not the standard Chat Completions API. The Responses API is stateless and slightly simpler: you pass `instructions` (system prompt) and `input` (user message) and get back `response.output_text` as a plain string.

All LLM calls live in three files:

| File | What it does | Temperature |
|------|-------------|-------------|
| `src/gmail_ctrl/summarize.py` | Categorizes and scores emails in batches | `0` (deterministic) |
| `src/gmail_ctrl/digest.py` | Writes the executive inbox briefing | `0.3` |
| `src/gmail_ctrl/roast.py` | Infers inbox persona + generates roast lines | `0.9` / `1.0` |

**To swap the model or tune prompts**, edit the relevant file directly. The deployment name comes from `AZURE_OPENAI_DEPLOYMENT` in your `.env` — just change that to point at a different model. The prompts are plain string constants at the top of each file.

**To use a different provider** (OpenAI directly, Anthropic, etc.), the `get_client()` function in `src/gmail_ctrl/summarize.py` returns an `AzureOpenAI` client — replace it with whatever client your provider SDK uses and update the `.responses.create()` calls accordingly.

---

## Contributing

PRs are welcome. Some ideas if you want to dig in:

- **Other LLM providers** — swap Azure OpenAI for Anthropic, Gemini, or local Ollama
- **HTML improvements** — dark mode, keyboard shortcuts, tag filtering
- **Export targets** — push to Notion, Linear, or Apple Reminders
- **Smarter archiving** — teach it to recognize more stale patterns
- **Multi-account support** — run across several Gmail inboxes in one shot

To get started:

```bash
git clone <repo>
cd gmail-ctrl
uv venv .venv
source .venv/bin/activate
uv pip install -e ".[dev]"
```

Please keep PRs focused — one feature or fix per PR makes review much easier.

---

## How it works

```
Gmail API → fetch all unread (batched, ~50/call, 1s delay)
         → filter already-processed via SQLite cache
         → generate inbox roast (2-step LLM: persona → roasts)
         → summarize in parallel (3 LLM workers, batches of 20)
         → persist results to SQLite
         → archive stale emails (batchModify, removes INBOX + UNREAD labels)
         → generate digest (executive briefing, top P3+ items)
         → render todos.md + todos.html
```

Processed emails are cached in `gmail_ctrl.db` — re-runs skip already-seen emails and only process new ones.

---

## Project structure

```
src/gmail_ctrl/
├── main.py          CLI entry point
├── auth.py          Gmail OAuth2
├── fetch.py         Batch email fetching with rate limit handling
├── pipeline.py      Producer-consumer: fetch → roast → summarize
├── summarize.py     LLM categorization and priority scoring
├── archive.py       Auto-archive via Gmail batchModify
├── digest.py        Executive inbox briefing
├── roast.py         Two-step inbox roast generation
├── output.py        Markdown renderer
├── output_html.py   Self-contained HTML dashboard
└── db.py            SQLite cache
```

---

## Files created at runtime

| File | Description |
|------|-------------|
| `token.json` | Cached Gmail OAuth token |
| `gmail_ctrl.db` | SQLite cache of processed emails |
| `todos.md` | Markdown report |
| `todos.html` | HTML dashboard |
| `roast_log.md` | Accumulated inbox roast history |

All are gitignored by default.

---

## Running tests

```bash
uv pip install -e ".[dev]"
pytest tests/
```

The Azure OpenAI connection tests require a valid `.env` and are skipped automatically if env vars are missing.
