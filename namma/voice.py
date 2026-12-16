"""Voice notes in, a spoken answer out. No transcription key required.

Telegram sends Opus in an ogg file. ffmpeg turns that into wav, Google's
public recogniser turns it into text, and edge-tts speaks the answer back
as an Opus voice message.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
VOICE_DIR = ROOT / "exports" / "voice"
FFMPEG = "ffmpeg"


def transcribe(path: Path) -> str | None:
    groq = os.environ.get("GROQ_API_KEY")
    openai = os.environ.get("OPENAI_API_KEY")
    if groq or openai:
        heard = _cloud_transcribe(path, groq, openai)
        if heard:
            return heard
    return _local_transcribe(path)


def synthesize(text: str, dest: Path) -> Path | None:
    """Write an Opus voice file. Returns None if speech synthesis fails."""
    spoken = _speakable(text)
    if not spoken:
        return None
    dest.parent.mkdir(parents=True, exist_ok=True)
    mp3 = dest.with_suffix(".mp3")
    try:
        import asyncio
        from concurrent.futures import ThreadPoolExecutor

        import edge_tts

        async def _save():
            communicate = edge_tts.Communicate(spoken, "en-IN-NeerjaNeural")
            await communicate.save(str(mp3))

        # The Telegram bot already has an event loop, so synthesis runs on a thread.
        with ThreadPoolExecutor(max_workers=1) as pool:
            pool.submit(lambda: asyncio.run(_save())).result(timeout=60)
    except Exception:
        return None
    if not mp3.exists() or mp3.stat().st_size < 100:
        return None
    ogg = dest if dest.suffix.lower() == ".ogg" else dest.with_suffix(".ogg")
    if _ffmpeg(mp3, ogg, ["-c:a", "libopus", "-b:a", "32k", "-ac", "1"]):
        return ogg
    return mp3


def _local_transcribe(path: Path) -> str | None:
    wav = path.with_suffix(".wav")
    if not _ffmpeg(path, wav, ["-ac", "1", "-ar", "16000"]):
        return None
    try:
        import speech_recognition as sr

        recogniser = sr.Recognizer()
        with sr.AudioFile(str(wav)) as source:
            audio = recogniser.record(source)
        return recogniser.recognize_google(audio, language="en-IN").strip()
    except Exception:
        return None


def _cloud_transcribe(path: Path, groq: str | None, openai: str | None) -> str | None:
    if groq:
        url, key, model = "https://api.groq.com/openai/v1/audio/transcriptions", groq, "whisper-large-v3"
    else:
        url, key, model = "https://api.openai.com/v1/audio/transcriptions", openai, "whisper-1"
    try:
        with path.open("rb") as handle:
            response = httpx.post(
                url,
                headers={"Authorization": f"Bearer {key}"},
                files={"file": (path.name, handle, "audio/ogg")},
                data={"model": model},
                timeout=60,
            )
        response.raise_for_status()
        return (response.json().get("text") or "").strip() or None
    except Exception:
        return None


def _ffmpeg(src: Path, dest: Path, extra: list[str]) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            [FFMPEG, "-y", "-i", str(src), *extra, str(dest)],
            check=True,
            capture_output=True,
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False
    return dest.exists() and dest.stat().st_size > 0


def _speakable(text: str) -> str:
    cleaned = " ".join(text.replace("₹", "rupees ").replace("|", " ").split())
    if len(cleaned) > 700:
        cleaned = cleaned[:700].rsplit(" ", 1)[0]
    return cleaned
