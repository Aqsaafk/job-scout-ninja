import os
import re
from datetime import datetime, timezone
from datetime import date
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

load_dotenv()

MISTRAL_MODEL = os.getenv("MISTRAL_MODEL", "mistral-small-latest")


def _to_telegram_markdown(text: str) -> str:
    """
    Convert standard markdown to Telegram legacy Markdown.

    Telegram supports: *bold*, _italic_, `code`, [text](url)
    It does NOT support: **bold**, ### headers, ---, ___ dividers
    """
    # ### / ## / # headers → *bold*
    text = re.sub(r"^#{1,6}\s+(.+)$", r"*\1*", text, flags=re.MULTILINE)
    # **bold** → *bold*
    text = re.sub(r"\*\*(.+?)\*\*", r"*\1*", text)
    # __bold__ → *bold*
    text = re.sub(r"__(.+?)__", r"*\1*", text)
    # Horizontal rules (---, ___, ***) → blank line
    text = re.sub(r"^(\s*[-_*]{3,}\s*)$", "", text, flags=re.MULTILINE)
    # Collapse 3+ consecutive blank lines into 2
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()
SEPARATOR     = "=" * 80

DATA_REGIONS: dict[str, str] = {
    "japan":    "data/japan",
    "korea":    "data/korea",
    "thailand": "data/thailand",
}

WELCOME_MESSAGE = r"""*Welcome to JobAgent\!*

I help you find and understand jobs in Asia \(Japan, Korea & Thailand\)\.

*COMMANDS*
/jobs — Show today's job summaries
/search \[word\] — Search jobs by keyword \(e\.g\. /search engineer\)
/subscribe — Get notified when new job listings are added
/unsubscribe — Stop job alert notifications
/help — Show this guide

*THINGS YOU CAN ASK ME*
• Find me backend jobs in Korea
• Any remote roles in Japan today?
• What does \[company name\] do?
• What is a good salary for a software engineer in Tokyo?
• How do I write a Japanese\-style CV?

_I only answer career and job\-related questions\._"""

# ─────────────────────────────────────────
#  Summaries reader (used by /jobs + /search)
# ─────────────────────────────────────────

def load_summaries(filepath: str) -> list[dict]:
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
    filename = f"summaries_{date.today()}.txt"
    all_summaries = []
    for data_dir in DATA_REGIONS.values():
        all_summaries.extend(load_summaries(str(Path(data_dir) / filename)))
    return all_summaries


def format_summary_message(s: dict) -> str:
    return f"{s['body']}\n\n[View listing]({s['url']})"


# ─────────────────────────────────────────
#  Command handlers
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
            "Ask me to *refresh* a region, or run the CLI:\n"
            "`uv run run_scraper\\.py \\-\\-region japan`",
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
#  Subscription handlers
# ─────────────────────────────────────────

async def cmd_subscribe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    try:
        from db.client import get_users_collection
        get_users_collection().update_one(
            {"user_id": user.id},
            {"$set": {
                "user_id":       user.id,
                "username":      user.username,
                "first_name":    user.first_name,
                "subscribed":    True,
                "regions":       ["japan", "korea", "thailand"],
                "subscribed_at": datetime.now(timezone.utc),
            }},
            upsert=True,
        )
        await update.message.reply_text(
            "You're subscribed to job alerts! I'll message you whenever new "
            "listings are scraped. Use /unsubscribe to stop at any time."
        )
    except Exception as e:
        await update.message.reply_text(f"Subscription failed: {e}")


async def cmd_unsubscribe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    try:
        from db.client import get_users_collection
        result = get_users_collection().update_one(
            {"user_id": user.id},
            {"$set": {"subscribed": False}},
        )
        if result.matched_count == 0:
            await update.message.reply_text("You weren't subscribed.")
        else:
            await update.message.reply_text("You've been unsubscribed from job alerts.")
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")


# ─────────────────────────────────────────
#  Message handler — LangGraph agent
# ─────────────────────────────────────────

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id   = update.effective_user.id
    user_name = update.effective_user.first_name
    user_text = update.message.text

    print(f"[{user_name} | {user_id}] {user_text}")

    await context.bot.send_chat_action(
        chat_id=update.effective_chat.id, action="typing"
    )

    agent = context.bot_data.get("agent")
    if agent is None:
        await update.message.reply_text(
            "Agent is not initialised yet. Please try again in a moment."
        )
        return

    try:
        result = await agent.ainvoke(
            {"messages": [HumanMessage(content=user_text)]},
            config={"configurable": {"thread_id": str(user_id)}},
        )
        reply = result["messages"][-1].content
    except Exception as e:
        reply = f"Sorry, something went wrong: {e}"
        print(f"[error] agent: {e}")

    reply = _to_telegram_markdown(reply)
    try:
        await update.message.reply_text(reply, parse_mode=ParseMode.MARKDOWN)
    except Exception:
        # Fallback: send as plain text if markdown parsing fails
        await update.message.reply_text(reply)

    print(f"[bot → {user_name}] {reply[:80]}{'...' if len(reply) > 80 else ''}")
