"""Telegram front door. Same engine as the website.

Set TELEGRAM_BOT_TOKEN. Voice notes are transcribed when GROQ_API_KEY or
OPENAI_API_KEY is set. Without a key, the bot asks for text. The website mic
and call buttons transcribe in the browser and need no key.
"""

from __future__ import annotations

import os
from pathlib import Path

import httpx
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from namma.engine import answer
from namma.export import to_pdf

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Namma Oota books, Sep–Nov 2026. Ask in plain language.\n\n"
        "Try: How much did Zomato pay us in October, and does it match our sales?"
    )


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(update, update.message.text)


async def on_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    voice = update.message.voice or update.message.audio
    file = await voice.get_file()
    path = Path("exports") / f"voice-{voice.file_unique_id}.ogg"
    path.parent.mkdir(exist_ok=True)
    await file.download_to_drive(str(path))
    text = transcribe(path)
    if not text:
        await update.message.reply_text(
            "I got the voice note, but this machine has no transcription key. "
            "Type the question, or use the website mic — the browser transcribes on your device."
        )
        return
    await reply(update, text)


async def reply(update: Update, text: str):
    session = str(update.effective_chat.id)
    result = answer(text, session)
    body = result.text
    if len(body) > 3800:
        body = result.headline + "\n\nThe full table is in the PDF."
    await update.message.reply_text(body)
    pdf = to_pdf(result)
    with pdf.open("rb") as handle:
        await update.message.reply_document(document=handle, filename=pdf.name)


def transcribe(path: Path) -> str | None:
    groq = os.environ.get("GROQ_API_KEY")
    openai = os.environ.get("OPENAI_API_KEY")
    if groq:
        url, key, model = "https://api.groq.com/openai/v1/audio/transcriptions", groq, "whisper-large-v3"
    elif openai:
        url, key, model = "https://api.openai.com/v1/audio/transcriptions", openai, "whisper-1"
    else:
        return None
    with path.open("rb") as handle:
        response = httpx.post(
            url,
            headers={"Authorization": f"Bearer {key}"},
            files={"file": (path.name, handle, "audio/ogg")},
            data={"model": model},
            timeout=60,
        )
    response.raise_for_status()
    return response.json().get("text", "").strip()


def main():
    if not TOKEN:
        raise SystemExit("Set TELEGRAM_BOT_TOKEN from @BotFather, then run python telegram_bot.py")
    application = Application.builder().token(TOKEN).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    application.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, on_voice))
    application.run_polling()


if __name__ == "__main__":
    main()
