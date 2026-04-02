import os
from datetime import date
from pathlib import Path
from dotenv import load_dotenv
from mistralai import Mistral
from telegram import Update
from telegram.ext import ContextTypes
from telegram.constants import ParseMode

load_dotenv()

# ─────────────────────────────────────────
#  CONFIG
# ─────────────────────────────────────────
MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY", "")
MISTRAL_MODEL   = os.getenv("MISTRAL_MODEL", "mistral-small-latest")

SEPARATOR = "=" * 80

# Regions the bot knows about — maps region name to its data directory
DATA_REGIONS: dict[str, str] = {
    "japan":    "data/japan",
    "korea":    "data/korea",
    "thailand": "data/thailand",
}

# ─────────────────────────────────────────
#  PROMPTS & MESSAGES
# ─────────────────────────────────────────
SYSTEM_PROMPT = (
    "You are a job search assistant specializing in the Asian job market — "
    "particularly Japan, South Korea, and Thailand. You help users understand "
    "job listings, explain company cultures, decode job requirements, and give "
    "career advice for working in these countries.\n\n"
    "You do not answer questions unrelated to jobs or careers. If asked "
    "something off-topic, politely redirect the user back to job-related topics.\n\n"
    "Keep responses concise and practical. Use bullet points where helpful."
)

WELCOME_MESSAGE = r"""*Welcome to JobAgent\!*

I help you find and understand jobs in Asia \(Japan, Korea & Thailand\)\.

*COMMANDS*
/jobs — Show today's job summaries
/search \[word\] — Search jobs by keyword \(e\.g\. /search engineer\)
/help — Show this guide

*THINGS YOU CAN ASK*
• What does \[company name\] do?
• Explain this job requirement: \[paste text\]
• What is a good salary for a software engineer in Tokyo or Bangkok?
• How do I write a Japanese\-style CV?
• What should I know about working in Japan, Korea or Thailand?

_I only answer career and job\-related questions\._"""

# ─────────────────────────────────────────
#  MISTRAL SETUP
# ─────────────────────────────────────────
client = Mistral(api_key=MISTRAL_API_KEY)

# Per-user conversation history — ephemeral, resets on bot restart
user_history: dict[int, list] = {}


def get_history(user_id: int) -> list:
    if user_id not in user_history:
        user_history[user_id] = [{"role": "system", "content": SYSTEM_PROMPT}]
    return user_history[user_id]


# ─────────────────────────────────────────
#  SUMMARIES READER
# ─────────────────────────────────────────
def load_summaries(filepath: str) -> list[dict]:
    """Parse a summaries txt file into a list of summary dicts."""
    path = Path(filepath)
    if not path.exists():
        return []

    text   = path.read_text(encoding="utf-8")
    blocks = text.split(SEPARATOR)
    summaries = []

    for block in blocks:
        block = block.strip()
        if not block or block.startswith("Job Summaries"):
            continue

        lines      = block.splitlines()
        source     = ""
        url        = ""
        body_lines = []

        for line in lines:
            if line.startswith("SOURCE:"):
                source = line.replace("SOURCE:", "").strip()
            elif line.startswith("URL:"):
                url = line.replace("URL:", "").strip()
            elif line.strip():
                body_lines.append(line)

        body = "\n".join(body_lines).strip()
        if body:
            summaries.append({"source": source, "url": url, "body": body})

    return summaries


def get_today_summaries() -> list[dict]:
    """Load today's summaries from all configured regions."""
    filename = f"summaries_{date.today()}.txt"
    all_summaries = []
    for data_dir in DATA_REGIONS.values():
        all_summaries.extend(load_summaries(str(Path(data_dir) / filename)))
    return all_summaries


def format_summary_message(s: dict) -> str:
    return f"{s['body']}\n\n[View listing]({s['url']})"


# ─────────────────────────────────────────
#  COMMAND HANDLERS
# ─────────────────────────────────────────
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(WELCOME_MESSAGE, parse_mode=ParseMode.MARKDOWN_V2)


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(WELCOME_MESSAGE, parse_mode=ParseMode.MARKDOWN_V2)


async def cmd_jobs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    summaries = get_today_summaries()

    if not summaries:
        await update.message.reply_text(
            "No job summaries found for today\\.\n"
            "Run the scraper and summariser first:\n"
            "`uv run run_scraper\\.py && uv run run_summarizer\\.py`",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    await update.message.reply_text(
        f"Found *{len(summaries)}* job listings for today:",
        parse_mode=ParseMode.MARKDOWN_V2,
    )

    for s in summaries:
        try:
            await update.message.reply_text(
                format_summary_message(s),
                parse_mode=ParseMode.MARKDOWN,
                disable_web_page_preview=True,
            )
        except Exception:
            await update.message.reply_text(
                f"{s['body']}\n\n{s['url']}",
                disable_web_page_preview=True,
            )


async def cmd_search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyword = " ".join(context.args).strip().lower() if context.args else ""

    if not keyword:
        await update.message.reply_text(
            "Please provide a keyword\\. Example: `/search engineer`",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    summaries = get_today_summaries()
    matches   = [s for s in summaries if keyword in s["body"].lower()]

    if not matches:
        await update.message.reply_text(
            f'No jobs found matching "*{keyword}*"\\.',
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    await update.message.reply_text(
        f'Found *{len(matches)}* job\\(s\\) matching "*{keyword}*":',
        parse_mode=ParseMode.MARKDOWN_V2,
    )

    for s in matches:
        try:
            await update.message.reply_text(
                format_summary_message(s),
                parse_mode=ParseMode.MARKDOWN,
                disable_web_page_preview=True,
            )
        except Exception:
            await update.message.reply_text(
                f"{s['body']}\n\n{s['url']}",
                disable_web_page_preview=True,
            )


# ─────────────────────────────────────────
#  MESSAGE HANDLER
# ─────────────────────────────────────────
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id   = update.effective_user.id
    user_name = update.effective_user.first_name
    user_text = update.message.text

    print(f"[{user_name} | {user_id}] {user_text}")

    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id, action="typing"
    )

    history = get_history(user_id)
    history.append({"role": "user", "content": user_text})

    try:
        response = client.chat.complete(
            model=MISTRAL_MODEL,
            messages=history,
        )
        reply = response.choices[0].message.content
        history.append({"role": "assistant", "content": reply})
    except Exception as e:
        reply = f"Sorry, something went wrong: {e}"
        print(f"[error] Mistral: {e}")

    await update.message.reply_text(reply)
    print(f"[bot → {user_name}] {reply[:80]}{'...' if len(reply) > 80 else ''}")
