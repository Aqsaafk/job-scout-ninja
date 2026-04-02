import asyncio
import sys
import os
from dotenv import load_dotenv
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    filters,
)
from telegram.error import TelegramError
from bot.handlers import (
    cmd_start,
    cmd_help,
    cmd_jobs,
    cmd_search,
    handle_message,
    MISTRAL_MODEL,
)

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "")


async def test_connection(app: Application):
    try:
        me = await app.bot.get_me()
        print(f"[ok] Telegram connected: @{me.username}")
    except TelegramError as e:
        print(f"[error] Invalid bot token: {e}")
        sys.exit(1)

    print(f"[ok] Mistral model: {MISTRAL_MODEL}")
    print("[ready] Bot is running. Send it a message on Telegram!\n")


async def main():
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start",  cmd_start))
    app.add_handler(CommandHandler("help",   cmd_help))
    app.add_handler(CommandHandler("jobs",   cmd_jobs))
    app.add_handler(CommandHandler("search", cmd_search))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    await app.initialize()
    await test_connection(app)
    await app.start()
    await app.updater.start_polling(drop_pending_updates=True)

    print("Press Ctrl+C to stop.")
    try:
        await asyncio.Event().wait()
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        await app.updater.stop()
        await app.stop()
        await app.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
