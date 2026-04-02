# JobAgent

An automated job crawler and Telegram bot for the Asian job market — currently supporting **Japan** (Rikunabi), with **Korea** (Saramin) coming soon.

The pipeline runs in three stages: scrape → summarize → serve via Telegram.

---

## How It Works

```
run_scraper.py
   │  Playwright (headless Chromium) navigates job boards
   │  BeautifulSoup parses each listing page
   │  GoogleTranslator translates all fields to English
   ▼
data/<region>/jobs_YYYY-MM-DD.txt       ← raw listings with [EN] translations
   │
run_summarizer.py
   │  Reads the [EN] fields from the jobs file
   │  Mistral AI generates a clean 5-field English summary per listing
   ▼
data/<region>/summaries_YYYY-MM-DD.txt  ← structured markdown summaries
   │
run_bot.py  (long-running)
   │  /jobs — sends today's summaries to the user
   │  /search <keyword> — filters summaries by keyword
   │  free text — Mistral AI chat assistant for career Q&A
   ▼
Telegram user
```

---

## Project Structure

```
jobAgent/
├── scrapers/
│   ├── base.py                  # BaseScraper ABC, JobListing model, translate(), save_jobs()
│   ├── japan/
│   │   └── rikunabi.py          # RikunabiScraper — Rikunabi new-grad listings
│   └── korea/
│       └── saramin.py           # SaraminScraper — placeholder (not yet implemented)
│
├── summarizers/
│   └── summarizer.py            # parse_jobs_file(), summarise_jobs(), save_summaries()
│
├── bot/
│   ├── handlers.py              # Telegram command handlers + Mistral chat logic
│   └── main.py                  # Bot app setup and polling loop
│
├── data/
│   ├── japan/                   # Output files for Japan (gitignored *.txt)
│   └── korea/                   # Output files for Korea (gitignored *.txt)
│
├── run_scraper.py               # Entry point: scrape job listings
├── run_summarizer.py            # Entry point: summarize with Mistral AI
├── run_bot.py                   # Entry point: start Telegram bot
│
├── .env.example                 # Required environment variables template
├── pyproject.toml               # Dependencies (managed with uv)
└── uv.lock
```

---

## Setup

**Prerequisites:** Python 3.10+, [uv](https://github.com/astral-sh/uv)

```bash
# 1. Install dependencies
uv sync

# 2. Install the headless browser
uv run playwright install chromium

# 3. Configure secrets
cp .env.example .env
# Edit .env — add your BOT_TOKEN and MISTRAL_API_KEY
```

### Environment Variables

| Variable | Required | Description |
|---|---|---|
| `BOT_TOKEN` | Yes | Telegram bot token — get from [@BotFather](https://t.me/BotFather) |
| `MISTRAL_API_KEY` | Yes | Mistral AI key — get from [console.mistral.ai](https://console.mistral.ai) |
| `MISTRAL_MODEL` | No | Mistral model name (default: `mistral-small-latest`) |

---

## Running the Pipeline

Run the three stages in order each day. The scraper and summarizer are one-shot scripts; the bot runs persistently.

```bash
# Stage 1 — scrape listings (takes a few minutes due to per-page waits)
uv run run_scraper.py --region japan

# Stage 2 — summarize with Mistral AI
uv run run_summarizer.py --region japan

# Stage 3 — start the Telegram bot (runs until Ctrl+C)
uv run run_bot.py
```

### CLI Options

**`run_scraper.py`**
```
--region japan   Region to scrape (default: japan)
--debug          Dump all links and field-detection info for debugging
```

**`run_summarizer.py`**
```
--region japan   Region to summarize (default: japan)
--file PATH      Use a specific jobs file instead of today's
```

---

## Telegram Bot Commands

| Command | Description |
|---|---|
| `/start` | Show welcome message and usage guide |
| `/help` | Same as /start |
| `/jobs` | Show today's job summaries from all regions |
| `/search <keyword>` | Filter today's jobs by keyword (case-insensitive) |
| free text | Ask the AI assistant anything about jobs or careers in Japan/Korea |

---

## Adding a New Region

1. Create `scrapers/<region>/` with an `__init__.py`
2. Implement a scraper class extending `BaseScraper`:
   - `get_listing_urls()` — return a list of listing page URLs
   - `parse_listing(url)` — return a `JobListing` with all fields populated
3. Register it in `run_scraper.py` under `REGION_CONFIG`
4. Add a `data/<region>/` directory (a `.gitkeep` is enough)
5. The bot automatically picks up summaries from all regions in `data/`

See `scrapers/korea/saramin.py` for a starting template.

---

## Data File Format

### `data/<region>/jobs_YYYY-MM-DD.txt`

One block per listing, separated by `=` × 80:
```
================================================================================
SOURCE:       rikunabi
URL:          https://job.rikunabi.com/n/selection/job_descriptions/...
TITLE:        [original Japanese title]
TITLE [EN]:   [translated title]
COMPANY:      [original name]
COMPANY [EN]: [translated name]
LOCATION:     [original]
LOCATION [EN]:[translated]
SALARY:       [original]
SALARY [EN]:  [translated]
DEADLINE:     [original]
DEADLINE [EN]:[translated]
DESCRIPTION:
[raw text, up to 1500 chars]
DESCRIPTION [EN]:
[translated text]
```

### `data/<region>/summaries_YYYY-MM-DD.txt`

One block per listing, same separator:
```
================================================================================
SOURCE: rikunabi
URL:    https://...

**Job Title:** ...
**Company:** ...
**Salary:** ...
**Location:** ...
**About:** ...
```

---

## Dependencies

| Package | Used by | Purpose |
|---|---|---|
| `playwright` | scraper | Headless Chromium for JS-heavy job boards |
| `beautifulsoup4` | scraper | HTML parsing |
| `deep-translator` | scraper | Google Translate for field-level translation |
| `mistralai` | summarizer, bot | AI summarization and chat |
| `python-dotenv` | summarizer, bot | Load `.env` secrets |
| `python-telegram-bot` | bot | Telegram Bot API |
