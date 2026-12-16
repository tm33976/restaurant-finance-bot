#!/bin/sh
# One container: the website in the foreground, Telegram polling beside it.
# If polling stops (a second listener, a restart), start it again.
set -eu
if [ -n "${TELEGRAM_BOT_TOKEN:-}" ]; then
  ( while true; do python telegram_bot.py || true; sleep 5; done ) &
fi
exec uvicorn app:app --host 0.0.0.0 --port "${PORT:-8000}"
