"""Telegram channel for Namma Oota.

Voice is the default: a question is answered in a short note and spoken back.
Type, send a voice note, or use /call. /brief sends this week's numbers.
"""

from __future__ import annotations

import os
from pathlib import Path

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from namma.brief import brief_answer
from namma.engine import ANSWERS, answer
from namma.env import load_env
from namma.export import to_pdf
from namma.voice import synthesize, transcribe

load_env()
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
VOICE_DIR = Path("exports") / "voice"


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Namma Oota books, September to November 2026.\n\n"
        "Send a voice note, or type. I answer in one short note and speak it back.\n"
        "/brief for this week's numbers. /call if you want a running conversation.\n"
        "Try: What is UPI sales percentage for dine-in in October?"
    )
    await _speak(update, "Ask me a finance question. I will answer out loud.")


async def brief(update: Update, context: ContextTypes.DEFAULT_TYPE):
    result = brief_answer()
    result.id = result.id or __import__("uuid").uuid4().hex[:10]
    ANSWERS[result.id] = result
    await update.message.reply_text(result.text)
    await _speak(update, result.headline)
    pdf = to_pdf(result)
    with pdf.open("rb") as handle:
        await update.message.reply_document(document=handle, filename=pdf.name)


async def call(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["call"] = True
    await update.message.reply_text(
        "On a call. Send a voice note and I'll answer out loud. /hangup when you're done."
    )


async def hangup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["call"] = False
    await update.message.reply_text("Call ended. Send a voice note whenever you want the books again.")


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(update, update.message.text, speak=True)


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
    await update.message.reply_text(f"Heard: {heard}")
    await reply(update, heard, speak=True)


async def reply(update: Update, text: str, speak: bool):
    session = f"tg-{update.effective_chat.id}"
    result = answer(text, session)
    await update.message.reply_text(result.text)
    if speak:
        await _speak(update, result.headline)
    pdf = to_pdf(result)
    with pdf.open("rb") as handle:
        await update.message.reply_document(document=handle, filename=pdf.name)


async def _speak(update: Update, spoken: str):
    ogg = synthesize(spoken, VOICE_DIR / f"out-{update.message.message_id}.ogg")
    if ogg is None:
        return
    with ogg.open("rb") as handle:
        if ogg.suffix == ".ogg":
            await update.message.reply_voice(voice=handle)
        else:
            await update.message.reply_audio(audio=handle)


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
    application.add_handler(CommandHandler("brief", brief))
    application.add_handler(CommandHandler("call", call))
    application.add_handler(CommandHandler("hangup", hangup))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    application.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, on_voice))
    application.run_polling()


if __name__ == "__main__":
    main()
