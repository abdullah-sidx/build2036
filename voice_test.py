"""Throwaway voice round-trip test. Deleted before handover."""
import config
import voice

sentence = "मैं हातोद से हूँ, बीस क्विंटल सोयाबीन है, कहाँ बेचूँ?"
print("model:", config.WHISPER_MODEL)

spoken = voice.speak(sentence)
print("tts:", "ok" if spoken["audio"] else f"FAILED {spoken['error']}",
      f"({len(spoken['audio'] or b'')} bytes)")

if spoken["audio"]:
    heard = voice.transcribe(spoken["audio"], "roundtrip.mp3")
    print("stt:", heard["text"] or f"FAILED {heard['error']}")
