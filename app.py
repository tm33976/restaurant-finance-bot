"""Chat for Namma Oota finance. Numbers are computed when the question arrives."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from namma.books import load_books
from namma.check import tieout
from namma.engine import answer, get_answer
from namma.export import to_docx, to_pdf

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
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/healthz")
def healthz():
    """Fast check for the host. The tie-out lives at /api/health."""
    return {"ok": True}


@app.get("/api/health")
def health():
    checks = tieout()
    failed = [check.name for check in checks if not check.ok]
    return {"ok": not failed, "checks": len(checks), "failed": failed}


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
