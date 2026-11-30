"""Voice in, voice out: faster-whisper for Hindi speech-to-text, gTTS for speech.

Both are best-effort. Neither is allowed to take the UI down: every function
returns a note explaining what happened instead of raising.

First run downloads the Whisper weights (~500 MB for "small"). Run
`python scripts/prefetch.py` before the demo so the stage never waits for it.
"""

from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path

import config

_model = None
_model_name: str | None = None
_model_error: str | None = None
# If the weights for the configured model cannot be fetched (bad wifi at the
# venue is the realistic failure), step down instead of failing the demo.
# Quality drops, so the UI discloses which model actually answered.
_FALLBACK_CHAIN = ("small", "base", "tiny")


def _candidates() -> list[str]:
    chain = [config.WHISPER_MODEL] + [m for m in _FALLBACK_CHAIN if m != config.WHISPER_MODEL]
    seen, ordered = set(), []
    for name in chain:
        if name not in seen:
            seen.add(name)
            ordered.append(name)
    return ordered


def _get_model():
    """Load Whisper lazily, once, stepping down the chain on failure."""
    global _model, _model_name, _model_error
    if _model is not None or _model_error is not None:
        return _model
    try:
        from faster_whisper import WhisperModel
    except Exception as exc:  # noqa: BLE001 - package missing
        _model_error = f"faster-whisper unavailable: {type(exc).__name__}: {exc}"
        return None

    errors = []
    for name in _candidates():
        try:
            _model = WhisperModel(
                name,
                device=config.WHISPER_DEVICE,
                compute_type=config.WHISPER_COMPUTE_TYPE,
            )
            _model_name = name
            return _model
        except Exception as exc:  # noqa: BLE001 - download failed, no AVX, no disk
            errors.append(f"{name}: {type(exc).__name__}")
    _model_error = "all Whisper models failed (" + ", ".join(errors) + "); type the question instead"
    return None


def active_model() -> str | None:
    return _model_name


def transcribe(audio_bytes: bytes, filename_hint: str = "audio.wav") -> dict:
    """Speech -> Hindi text. Returns {text, error}."""
    if not audio_bytes:
        return {"text": None, "error": "no audio"}

    model = _get_model()
    if model is None:
        return {
            "text": None,
            "model": None,
            "error": _model_error or "Whisper model unavailable; type the question instead.",
        }

    suffix = Path(filename_hint).suffix or ".wav"
    path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as handle:
            handle.write(audio_bytes)
            path = handle.name
        segments, _info = model.transcribe(
            str(path),
            language="hi",
            beam_size=1,
            vad_filter=True,
            # Without a Hindi prompt, Whisper sometimes answers in romanised
            # Latin script ("hatod se hoon"), which reads badly and breaks
            # village matching. This biases it to Devanagari.
            initial_prompt="यह हिंदी में किसान का सवाल है।",
            condition_on_previous_text=False,
        )
        text = " ".join(segment.text.strip() for segment in segments).strip()
        if not text:
            return {"text": None, "model": _model_name, "error": "speech was empty or too quiet"}
        return {"text": text, "model": _model_name, "error": None}
    except Exception as exc:  # noqa: BLE001
        return {"text": None, "model": _model_name, "error": f"{type(exc).__name__}: {exc}"}
    finally:
        if path:
            Path(path).unlink(missing_ok=True)


def speak(text: str) -> dict:
    """Hindi text -> MP3 bytes. Cached on disk so a repeated line is instant."""
    if not text or not text.strip():
        return {"audio": None, "error": "nothing to speak"}

    config.AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    cached = config.AUDIO_DIR / f"{digest}.mp3"
    if cached.exists():
        return {"audio": cached.read_bytes(), "error": None, "cached": True}

    try:
        from gtts import gTTS

        tts = gTTS(text=text, lang=config.TTS_LANG, timeout=config.TTS_TIMEOUT_SECONDS)
        tts.save(str(cached))
        return {"audio": cached.read_bytes(), "error": None, "cached": False}
    except Exception as exc:  # noqa: BLE001 - gTTS needs network
        return {"audio": None, "error": f"{type(exc).__name__}: {exc}"}
