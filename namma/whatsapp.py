"""WhatsApp Cloud API webhook. Replies only when Meta tokens are set."""

from __future__ import annotations

import os

import httpx

from namma.engine import answer
from namma.env import load_env

load_env()


def verify_token() -> str:
    return os.environ.get("WHATSAPP_VERIFY_TOKEN", "").strip()


def configured() -> bool:
    return bool(os.environ.get("WHATSAPP_TOKEN") and os.environ.get("WHATSAPP_PHONE_ID"))


def handle_verify(mode: str | None, token: str | None, challenge: str | None) -> str | None:
    if mode == "subscribe" and token and token == verify_token() and challenge:
        return challenge
    return None


def _send(to: str, text: str) -> None:
    phone_id = os.environ.get("WHATSAPP_PHONE_ID", "").strip()
    token = os.environ.get("WHATSAPP_TOKEN", "").strip()
    if not phone_id or not token:
        return
    httpx.post(
        f"https://graph.facebook.com/v21.0/{phone_id}/messages",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": text[:3500]},
        },
        timeout=20,
    )


def handle_incoming(payload: dict) -> dict:
    """Answer text questions. Voice notes need the same download path Meta uses for media."""
    replies = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for message in value.get("messages") or []:
                sender = message.get("from")
                kind = message.get("type")
                text = ""
                if kind == "text":
                    text = (message.get("text") or {}).get("body") or ""
                elif kind in {"audio", "voice"}:
                    text = ""
                if not sender:
                    continue
                if not text:
                    body = "Send a typed question for now. Voice notes on WhatsApp need the media download token."
                    if configured():
                        _send(sender, body)
                    replies.append({"to": sender, "text": body})
                    continue
                result = answer(text, f"wa-{sender}")
                body = result.text
                if configured():
                    _send(sender, body)
                replies.append({"to": sender, "text": body, "id": result.id})
    return {"ok": True, "replies": replies}
