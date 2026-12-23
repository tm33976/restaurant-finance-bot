"""Chat for Namma Oota finance. Numbers are computed when the question arrives."""

from __future__ import annotations

import os
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from namma.books import load_books
from namma.brief import brief_answer
from namma.check import tieout
from namma.dashboard import dashboard
from namma.db import database_url
from namma.engine import answer, get_answer
from namma.env import load_env
from namma.export import to_docx, to_pdf
from namma.voice import transcribe
from namma.whatsapp import handle_incoming, handle_verify

load_env()

ROOT = Path(__file__).resolve().parent
app = FastAPI(title="Namma Oota")
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


class Ask(BaseModel):
    message: str
    session_id: str = "web"


@app.on_event("startup")
def _warm():
    load_books()


@app.get("/")
def index():
    return FileResponse(
        ROOT / "static" / "index.html",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/healthz")
def healthz():
    """Fast check for the host. The tie-out lives at /api/health."""
    return {"ok": True}


@app.get("/api/health")
def health():
    checks = tieout()
    failed = [check.name for check in checks if not check.ok]
    source = "supabase" if database_url() else "workbook"
    return {"ok": not failed, "checks": len(checks), "failed": failed, "source": source}


@app.get("/api/dashboard")
def founder_dashboard():
    return dashboard()


@app.get("/api/brief")
def brief():
    result = brief_answer()
    result.id = uuid.uuid4().hex[:10]
    from namma.engine import ANSWERS

    ANSWERS[result.id] = result
    return result.to_dict()


@app.post("/api/listen")
async def listen(audio: UploadFile = File(...), session_id: str = Form("web")):
    raw = await audio.read()
    if len(raw) < 400:
        raise HTTPException(422, "Didn't hear anything. Try again.")
    suffix = Path(audio.filename or "audio.webm").suffix.lower()
    if suffix not in {".webm", ".ogg", ".wav", ".mp3", ".m4a", ".mp4"}:
        suffix = ".webm"
    dest = ROOT / "exports" / "voice" / f"web-{uuid.uuid4().hex}{suffix}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    heard = transcribe(dest)
    if not heard:
        raise HTTPException(422, "Couldn't make out the words. Try again, a bit slower.")
    result = answer(heard, session_id or "web")
    payload = result.to_dict()
    payload["heard"] = heard
    return payload


@app.post("/api/ask")
def ask(body: Ask):
    text = body.message.strip()
    if not text:
        raise HTTPException(400, "Ask a question.")
    try:
        result = answer(text, body.session_id or "web")
    except Exception as exc:
        raise HTTPException(500, f"Could not compute that: {exc}") from exc
    return result.to_dict()


@app.get("/webhook/whatsapp")
def whatsapp_verify(
    hub_mode: str | None = Query(None, alias="hub.mode"),
    hub_verify_token: str | None = Query(None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(None, alias="hub.challenge"),
):
    challenge = handle_verify(hub_mode, hub_verify_token, hub_challenge)
    if challenge is None:
        raise HTTPException(403, "WhatsApp verify token did not match.")
    return PlainTextResponse(challenge)


@app.post("/webhook/whatsapp")
def whatsapp_incoming(payload: dict):
    return handle_incoming(payload)


@app.get("/api/answers/{answer_id}.pdf")
def pdf(answer_id: str):
    result = get_answer(answer_id)
    if result is None:
        raise HTTPException(404, "Answer expired. Ask again.")
    return FileResponse(to_pdf(result), media_type="application/pdf", filename=f"namma-oota-{answer_id}.pdf")


@app.get("/api/answers/{answer_id}.docx")
def docx(answer_id: str):
    result = get_answer(answer_id)
    if result is None:
        raise HTTPException(404, "Answer expired. Ask again.")
    return FileResponse(
        to_docx(result),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=f"namma-oota-{answer_id}.docx",
    )


if __name__ == "__main__":
    import uvicorn

    # 0.0.0.0 so a hosted reviewer can open the site. Locally it is still http://127.0.0.1:8000.
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", "8000")))
