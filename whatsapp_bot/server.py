"""WhatsApp interface (Twilio sandbox) for Mandi Mitra.

    uvicorn whatsapp_bot.server:app --host 127.0.0.1 --port 8000

Twilio needs a public HTTPS URL, so run a tunnel and point the sandbox webhook
at <public-url>/webhook:

    cloudflared tunnel --url http://127.0.0.1:8000
    # or: ngrok http 8000

Then set PUBLIC_BASE_URL to that URL in .env and restart, so Twilio can fetch
the MP3 we send back.

Flow: voice note or photo -> download from Twilio -> transcribe / pass to the
agent -> reply with text (TwiML) -> follow-up message with the spoken MP3.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import sys
import uuid
import xml.sax.saxutils as sax
from pathlib import Path

import requests
from fastapi import FastAPI, Request, Response
from fastapi.staticfiles import StaticFiles

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import agent  # noqa: E402
import config  # noqa: E402
import voice  # noqa: E402

app = FastAPI(title="Mandi Mitra WhatsApp")
config.AUDIO_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/audio", StaticFiles(directory=str(config.AUDIO_DIR)), name="audio")

HELP = (
    "नमस्ते! मैं मंडी मित्र हूँ। अपना गाँव और क्विंटल बताइए, जैसे: "
    "हातोद 20 क्विंटल सोयाबीन। आवाज़ में भी भेज सकते हैं, या फसल की फोटो।"
)
TWILIO_API = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"


def _signature_ok(request: Request, form: dict) -> bool:
    """Validate Twilio's signature when an auth token is configured."""
    if not config.TWILIO_AUTH_TOKEN:
        return True  # local testing without Twilio credentials
    url = f"{config.PUBLIC_BASE_URL}/webhook" if config.PUBLIC_BASE_URL else str(request.url)
    payload = url + "".join(key + str(form[key]) for key in sorted(form))
    digest = hmac.new(
        config.TWILIO_AUTH_TOKEN.encode("utf-8"), payload.encode("utf-8"), hashlib.sha1
    ).digest()
    expected = base64.b64encode(digest).decode("ascii")
    return hmac.compare_digest(expected, request.headers.get("X-Twilio-Signature", ""))


def _download(media_url: str) -> tuple[bytes | None, str | None]:
    if not (config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN):
        return None, "Twilio credentials missing, cannot download media"
    try:
        resp = requests.get(
            media_url,
            auth=(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN),
            timeout=20,
        )
        resp.raise_for_status()
        return resp.content, None
    except Exception as exc:  # noqa: BLE001
        return None, f"{type(exc).__name__}: {exc}"


def _twiml(message: str) -> Response:
    body = sax.escape(message)
    xml = f'<?xml version="1.0" encoding="UTF-8"?><Response><Message>{body}</Message></Response>'
    return Response(content=xml, media_type="application/xml")


def _send_audio(to: str, mp3_path: Path) -> str | None:
    """Second message carrying the spoken reply. Needs a public media URL."""
    if not config.PUBLIC_BASE_URL:
        return "PUBLIC_BASE_URL not set, skipping audio message"
    if not (config.TWILIO_ACCOUNT_SID and config.TWILIO_AUTH_TOKEN and config.TWILIO_WHATSAPP_FROM):
        return "Twilio credentials incomplete, skipping audio message"
    try:
        resp = requests.post(
            TWILIO_API.format(sid=config.TWILIO_ACCOUNT_SID),
            auth=(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN),
            data={
                "From": config.TWILIO_WHATSAPP_FROM,
                "To": to,
                "MediaUrl": f"{config.PUBLIC_BASE_URL}/audio/{mp3_path.name}",
            },
            timeout=20,
        )
        resp.raise_for_status()
        return None
    except Exception as exc:  # noqa: BLE001
        return f"{type(exc).__name__}: {exc}"


@app.get("/health")
def health() -> dict:
    return {
        "ok": True,
        "model": config.ANTHROPIC_MODEL,
        "claude_key": bool(config.ANTHROPIC_API_KEY),
        "data_gov_key": bool(config.DATA_GOV_KEY),
        "public_base_url": config.PUBLIC_BASE_URL or None,
    }


@app.post("/webhook")
async def webhook(request: Request) -> Response:
    form = dict(await request.form())
    if not _signature_ok(request, form):
        return Response(content="invalid signature", status_code=403)

    sender = form.get("From", "")
    text = (form.get("Body") or "").strip()
    media_count = int(form.get("NumMedia") or 0)
    media_type = form.get("MediaContentType0", "")

    image_bytes = None
    if media_count:
        blob, error = _download(form.get("MediaUrl0", ""))
        if blob is None:
            return _twiml(f"फ़ाइल नहीं मिली। दोबारा भेजिए। ({error})")
        if media_type.startswith("image/"):
            image_bytes = blob
            if not text:
                text = "इस फसल की फोटो में क्या समस्या है? छोटा जवाब दीजिए।"
        elif media_type.startswith("audio/") or "ogg" in media_type:
            stt = voice.transcribe(blob, "voice.ogg")
            if not stt["text"]:
                return _twiml("आवाज़ समझ नहीं आई। कृपया लिखकर भेजिए।")
            text = stt["text"]
        else:
            return _twiml("मैं आवाज़ और फोटो समझता हूँ, यह फ़ाइल नहीं।")

    greeting = text.strip(" ।.!").lower()
    if not text or greeting in {"नमस्ते", "नमस्कार", "हाय", "हैलो", "hi", "hello", "start", "help"}:
        return _twiml(HELP)

    outcome = agent.answer(text, image_bytes)

    # WhatsApp text limit is generous, but keep it readable and spoken-length.
    reply = outcome["reply"]
    spoken = voice.speak(reply)
    audio_note = None
    if spoken["audio"]:
        name = f"{uuid.uuid4().hex}.mp3"
        path = config.AUDIO_DIR / name
        path.write_bytes(spoken["audio"])
        audio_note = _send_audio(sender, path)
    else:
        audio_note = spoken["error"]

    if audio_note:
        print(f"[warn] audio reply skipped: {audio_note}", flush=True)
    return _twiml(reply)
