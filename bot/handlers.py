import os
import re
from datetime import datetime, timezone

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage
from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from bot.guardrails import GuardrailViolation, check_input, check_output
from bot.observability import get_trace_handler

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


WELCOME_MESSAGE = r"""*Welcome to JobAgent\!*

I help you find and understand jobs in Asia \(Japan, Korea & Thailand\)\.

*COMMANDS*
/jobs — Show the latest job summaries
/search \[word\] — Search jobs by keyword \(e\.g\. /search engineer\)
/subscribe — Get notified when new job listings are added
/unsubscribe — Stop job alert notifications
/clear — Reset conversation history
/help — Show this guide

*THINGS YOU CAN ASK ME*
• Jobs in Japan
• Backend roles in Korea
• Any remote roles in Thailand?
• What does \[company name\] do?
• What is a good salary for a software engineer in Tokyo?
• How do I write a Japanese\-style CV?

_I only answer career and job\-related questions\._"""

# ─────────────────────────────────────────
#  Summaries reader (used by /jobs + /search)
#  Uses MongoDB as primary source, falls back to the most recent txt file.
# ─────────────────────────────────────────

def get_latest_summaries(region: str | None = None) -> list[dict]:
    """
    Return the most recent job summaries regardless of date.
    Tries MongoDB first, then falls back to the newest local txt file.
    """
    from bot.tools import _get_summaries
    return _get_summaries(region)


def format_summary_message(s: dict) -> str:
    url = s.get("url", "")
    body = s.get("body", "")
    if url:
        return f"{body}\n\n[View listing]({url})"
    return body


# ─────────────────────────────────────────
#  Command handlers
# ─────────────────────────────────────────

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(WELCOME_MESSAGE, parse_mode=ParseMode.MARKDOWN_V2)


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(WELCOME_MESSAGE, parse_mode=ParseMode.MARKDOWN_V2)


async def cmd_jobs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    summaries = get_latest_summaries()

    if not summaries:
        await update.message.reply_text(
            "No job listings are in the database yet\\. "
            "The pipeline hasn't been run — try again later or ask me about a specific region\\.",
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        return

    data_date = summaries[0].get("data_date", "")
    date_note = f" \\(data from {data_date}\\)" if data_date else ""
    await update.message.reply_text(
        f"Found *{len(summaries)}* job listings{date_note}:",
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
                f"{s.get('body', '')}\n\n{s.get('url', '')}",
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

    summaries = get_latest_summaries()
    matches   = [s for s in summaries if keyword in s.get("body", "").lower()]

    if not matches:
        if not summaries:
            await update.message.reply_text(
                "No job listings are in the database yet\\. Try again after the pipeline runs\\.",
                parse_mode=ParseMode.MARKDOWN_V2,
            )
        else:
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
                f"{s.get('body', '')}\n\n{s.get('url', '')}",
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
#  Clear conversation history
# ─────────────────────────────────────────

async def cmd_clear(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Delete the LangGraph checkpoint for this user so they start fresh.

    MongoDBSaver stores checkpoints across three collections:
      - checkpoints
      - checkpoint_writes
      - checkpoint_blobs
    All use thread_id = str(telegram user_id) as the primary key.
    """
    user_id = str(update.effective_user.id)
    try:
        from db.client import get_db
        db      = get_db()
        deleted = 0
        for col_name in ("checkpoints", "checkpoint_writes", "checkpoint_blobs"):
            result   = db[col_name].delete_many({"thread_id": user_id})
            deleted += result.deleted_count

        await update.message.reply_text(
            "Conversation history cleared. Starting fresh — what would you like to know?"
        )
        print(f"[clear] Removed {deleted} checkpoint docs for user {user_id}")
    except Exception as exc:
        await update.message.reply_text("Couldn't clear history. Please try again.")
        print(f"[error] cmd_clear: {exc}")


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

    # ── Input guardrails ──────────────────────────────────────────────────────
    try:
        check_input(user_text)
    except GuardrailViolation as gv:
        print(f"[guardrail:input] {gv}")
        await update.message.reply_text(gv.safe_response)
        return

    agent = context.bot_data.get("agent")
    if agent is None:
        await update.message.reply_text(
            "Agent is not initialised yet. Please try again in a moment."
        )
        return

    # ── Agent invocation (with Langfuse tracing if configured) ───────────────
    trace_handler = get_trace_handler(user_id)
    callbacks     = [trace_handler] if trace_handler else []

    try:
        result = await agent.ainvoke(
            {"messages": [HumanMessage(content=user_text)]},
            config={
                "configurable": {"thread_id": str(user_id)},
                "callbacks":    callbacks,
            },
        )
        reply = result["messages"][-1].content or ""
    except Exception as exc:
        reply = "Sorry, something went wrong. Please try again."
        print(f"[error] agent: {exc}")
    finally:
        # Langfuse buffers events in memory — flush so they reach the server
        # before this coroutine returns. Safe no-op if handler is None.
        if trace_handler is not None:
            try:
                trace_handler.flush()
            except Exception:
                pass

    # ── Output guardrails ─────────────────────────────────────────────────────
    reply = check_output(reply)

    # ── Format + send ─────────────────────────────────────────────────────────
    reply = _to_telegram_markdown(reply)
    try:
        await update.message.reply_text(reply, parse_mode=ParseMode.MARKDOWN)
    except Exception:
        await update.message.reply_text(reply)

    print(f"[bot → {user_name}] {reply[:80]}{'...' if len(reply) > 80 else ''}")
