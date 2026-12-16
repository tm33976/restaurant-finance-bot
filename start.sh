#!/bin/sh
# One container: the website in the foreground, Telegram polling beside it.
# A host that sleeps cannot answer the bot. Keep this process running.
set -eu
if [ -n "${TELEGRAM_BOT_TOKEN:-}" ]; then
  python telegram_bot.py &
fi
exec uvicorn app:app --host 0.0.0.0 --port "${PORT:-8000}"
