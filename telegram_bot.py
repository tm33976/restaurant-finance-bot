"""Telegram channel for Namma Oota.

Voice is the default: a question is answered in a short note and spoken back.
Type, send a voice note, or use /call. /brief sends this week's numbers.
"""

from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from namma.brief import brief_answer
from namma.chart import answer_chart, dashboard_chart
from namma.engine import ANSWERS, answer, get_answer
from namma.env import load_env
from namma.export import to_pdf
from namma.voice import synthesize, transcribe

load_env()
TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
VOICE_DIR = Path("exports") / "voice"
CHAT_FILE = Path("exports") / "telegram-chats.json"
IST = ZoneInfo("Asia/Kolkata")


def _load_chats() -> set[int]:
    if not CHAT_FILE.exists():
        return set()
    try:
        return {int(item) for item in json.loads(CHAT_FILE.read_text(encoding="utf-8"))}
    except (OSError, ValueError, TypeError):
        return set()


def _remember(chat_id: int | None) -> None:
    if chat_id is None:
        return
    chats = _load_chats()
    if chat_id in chats:
        return
    chats.add(chat_id)
    CHAT_FILE.parent.mkdir(parents=True, exist_ok=True)
    CHAT_FILE.write_text(json.dumps(sorted(chats)), encoding="utf-8")


def _seconds_until_morning() -> float:
    now = datetime.now(IST)
    target = now.replace(hour=9, minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


async def morning_loop(application: Application) -> None:
    while True:
        await asyncio.sleep(_seconds_until_morning())
        result = brief_answer()
        chart = dashboard_chart()
        for chat_id in _load_chats():
            try:
                await application.bot.send_message(chat_id, "This morning\n" + result.text)
                with chart.open("rb") as handle:
                    await application.bot.send_photo(chat_id, photo=handle)
            except Exception as exc:
                print(f"morning brief skipped for one chat: {exc}", flush=True)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _remember(update.effective_chat.id if update.effective_chat else None)
    await update.message.reply_text(
        "Namma Oota books, September to November 2026.\n\n"
        "Send a voice note, or type. I answer in one short note and speak it back.\n"
        "/brief for this week's numbers. /charts for the monthly and channel bars.\n"
        "/call if you want a running conversation.\n"
        "I also send this week's brief here at 9:00 in the morning.\n"
        "After an answer, tap Charts for the same figures as bars.\n"
        "Try: What is UPI sales percentage for dine-in in October?"
    )
    await _speak(update, "Ask me a finance question. I will answer out loud.")


async def brief(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _remember(update.effective_chat.id if update.effective_chat else None)
    result = brief_answer()
    result.id = result.id or __import__("uuid").uuid4().hex[:10]
    ANSWERS[result.id] = result
    await update.message.reply_text(result.text, reply_markup=_chart_keys(result))
    await _speak(update, result.headline)
    pdf = to_pdf(result)
    with pdf.open("rb") as handle:
        await update.message.reply_document(document=handle, filename=pdf.name)


async def charts(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _remember(update.effective_chat.id if update.effective_chat else None)
    path = dashboard_chart()
    with path.open("rb") as handle:
        await update.message.reply_photo(photo=handle, caption="Monthly revenue and sales by channel.")


async def call(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["call"] = True
    await update.message.reply_text(
        "On a call. Send a voice note and I'll answer out loud. /hangup when you're done."
    )


async def hangup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["call"] = False
    await update.message.reply_text("Call ended. Send a voice note whenever you want the books again.")


async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _remember(update.effective_chat.id if update.effective_chat else None)
    await reply(update, update.message.text, speak=True)


async def on_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    _remember(update.effective_chat.id if update.effective_chat else None)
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
    await update.message.reply_text(result.text, reply_markup=_chart_keys(result))
    if speak:
        await _speak(update, result.headline)
    pdf = to_pdf(result)
    with pdf.open("rb") as handle:
        await update.message.reply_document(document=handle, filename=pdf.name)


def _chart_keys(result) -> InlineKeyboardMarkup | None:
    rows = []
    if answer_chart(result):
        rows.append([InlineKeyboardButton("Charts", callback_data=f"chart:{result.id}")])
    if result.decision:
        rows.append(
            [
                InlineKeyboardButton("Pay overdue", callback_data=f"cash:{result.id}:overdue"),
                InlineKeyboardButton("Pay all open", callback_data=f"cash:{result.id}:all_open"),
            ]
        )
        rows.append([InlineKeyboardButton("Hold 3 largest", callback_data=f"cash:{result.id}:hold_largest")])
    return InlineKeyboardMarkup(rows) if rows else None


async def on_chart(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if query is None or not query.data:
        return
    await query.answer()
    kind, _, rest = query.data.partition(":")
    answer_id, _, choice_id = rest.partition(":")
    result = get_answer(answer_id)
    if result is None:
        await query.message.reply_text("That answer expired. Ask again.")
        return
    if kind == "cash" and result.decision:
        choice = next((item for item in result.decision["choices"] if item["id"] == choice_id), None)
        if choice:
            await query.message.reply_text(f"{choice['label']}. Pay {choice['pay']}. Cash left {choice['left']}.")
    path = answer_chart(result, choice_id or None)
    if path is None:
        await query.message.reply_text("This answer has no chart.")
        return
    with path.open("rb") as handle:
        await query.message.reply_photo(photo=handle)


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
    application.add_handler(CommandHandler("charts", charts))
    application.add_handler(CallbackQueryHandler(on_chart, pattern=r"^(chart|cash):"))
    application.add_handler(CommandHandler("call", call))
    application.add_handler(CommandHandler("hangup", hangup))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    application.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, on_voice))

    async def _start_morning(app: Application):
        app.create_task(morning_loop(app))

    application.post_init = _start_morning
    application.run_polling()


if __name__ == "__main__":
    main()
