"""Download the Whisper weights and warm the TTS cache before you demo.

    python scripts/prefetch.py

Run this on the demo laptop while you still have good wifi. Without it, the
first microphone press downloads ~500 MB of model weights.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
import voice  # noqa: E402


def main() -> int:
    print(f"Loading Whisper '{config.WHISPER_MODEL}' ({config.WHISPER_DEVICE}/{config.WHISPER_COMPUTE_TYPE}) ...")
    model = voice._get_model()  # noqa: SLF001 - a script, not the app
    if model is None:
        print(f"FAILED: {voice._model_error}", file=sys.stderr)
        return 1
    print("Whisper ready.")

    sample = "हातोद से इंदौर मंडी बीस किलोमीटर है, भाव सात हज़ार चार सौ रुपये प्रति क्विंटल।"
    print("Warming gTTS ...")
    spoken = voice.speak(sample)
    if spoken["audio"]:
        print(f"TTS ready ({len(spoken['audio'])} bytes cached in {config.AUDIO_DIR}).")
    else:
        print(f"TTS FAILED: {spoken['error']}", file=sys.stderr)
        print("Hindi voice needs internet for gTTS. The app still shows text if this fails.")
        return 1
    print("\nAll set. You can demo offline now.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
