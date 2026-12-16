"""Telegram channel for Namma Oota.

Customers type, send a voice note, or start a call with /call and talk.
The books are read when the question arrives. Set TELEGRAM_BOT_TOKEN from
@BotFather before running.
"""

from __future__ import annotations

import os
from pathlib import Path

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from namma.engine import answer
from namma.export import to_pdf
from namma.voice import synthesize, transcribe

def _load_env():
    env_path = Path(__file__).resolve().parent / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_env()
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
VOICE_DIR = Path("exports") / "voice"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Namma Oota books, September to November 2026.\n\n"
        "Type a question, send a voice note, or tap /call and talk.\n"
        "Try: How much did Zomato pay us in October, and does it match our sales?"
    )


async def call(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["call"] = True
    await update.message.reply_text(
        "On a call. Send a voice note and I'll answer out loud. /hangup when you're done."
    )


async def hangup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["call"] = False
    await update.message.reply_text("Call ended. Type whenever you want the books again.")


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(update, update.message.text, speak=bool(context.user_data.get("call")))


async def on_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    voice = update.message.voice or update.message.audio
    telegram_file = await voice.get_file()
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    path = VOICE_DIR / f"in-{voice.file_unique_id}.ogg"
    await telegram_file.download_to_drive(str(path))
    heard = transcribe(path)
    if not heard:
        await update.message.reply_text(
            "I got the voice note but couldn't make out the words. Try again, a bit slower, or type the question."
        )
        return
    if context.user_data.get("call"):
        await update.message.reply_text(f"Heard: {heard}")
    await reply(update, heard, speak=True)


async def reply(update: Update, text: str, speak: bool):
    session = f"tg-{update.effective_chat.id}"
    result = answer(text, session)
    body = result.text
    if len(body) > 3800:
        body = result.headline + "\n\nThe full table is in the PDF."
    await update.message.reply_text(body)
    if speak:
        spoken = result.headline
        if result.commentary:
            spoken += ". " + result.commentary.split(". ")[0]
        ogg = synthesize(spoken, VOICE_DIR / f"out-{result.id}.ogg")
        if ogg is not None:
            with ogg.open("rb") as handle:
                if ogg.suffix == ".ogg":
                    await update.message.reply_voice(voice=handle)
                else:
                    await update.message.reply_audio(audio=handle)
    if not speak:
        pdf = to_pdf(result)
        with pdf.open("rb") as handle:
            await update.message.reply_document(document=handle, filename=pdf.name)


async def on_error(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """A second poller stops this process. The container starts it again."""
    import os

    print(f"telegram poller stopped: {context.error}", flush=True)
    if update is None:
        os._exit(1)


def main():
    if not TOKEN:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN from @BotFather, then run python telegram_bot.py")
    print("telegram poller starting", flush=True)
    application = Application.builder().token(TOKEN).build()
    application.add_error_handler(on_error)
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("call", call))
    application.add_handler(CommandHandler("hangup", hangup))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    application.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, on_voice))
    application.run_polling()


if __name__ == "__main__":
    main()
