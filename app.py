"""Mandi Mitra - Streamlit demo UI.

Run:  streamlit run app.py
"""

from __future__ import annotations

from collections.abc import Callable
import inspect

import pandas as pd
import streamlit as st

import agent
import config
import mandi
import voice

st.set_page_config(page_title="Mandi Mitra", page_icon="🌾", layout="centered")

DEMO_QUESTION = "मैं हातोद से हूँ, 20 क्विंटल सोयाबीन है, कहाँ बेचूँ?"


def _stretch_width(widget: Callable[..., object]) -> dict[str, str | bool]:
    width = inspect.signature(widget).parameters.get("width")
    if width and isinstance(width.default, str):
        return {"width": "stretch"}
    return {"use_container_width": True}


@st.cache_data(ttl=120, show_spinner=False)
def load_prices() -> dict:
    return mandi.get_prices()


st.title("🌾 मंडी मित्र")
st.caption("बोलिए या फोटो भेजिए — सही मंडी, सही दाम, ट्रांसपोर्ट का खर्चा जोड़कर")

# --- sidebar ---------------------------------------------------------------
with st.sidebar:
    st.subheader("सेटिंग")
    rate = st.slider(
        "ट्रांसपोर्ट खर्च (₹ प्रति क्विंटल प्रति किमी)",
        min_value=0.0,
        max_value=3.0,
        value=float(config.TRANSPORT_RS_PER_QTL_KM),
        step=0.1,
        help="यह एक अनुमान है। असली दर ट्रांसपोर्टर से पुष्टि करें।",
    )
    st.divider()
    st.subheader("डेटा स्रोत")
    prices = load_prices()
    prov = prices["provenance"]
    if prov["is_sample"]:
        st.warning(prov["label_hi"])
    elif prov["is_live"]:
        st.success(prov["label_hi"])
    else:
        st.info(prov["label_hi"])
    st.caption(
        f"{prov['record_count']} रिकॉर्ड · {prov.get('fetched_at', '') or '—'}"
    )
    if prov["is_live"]:
        st.caption("Agmarknet: data.gov.in (Ministry of Agriculture)")
    if prices["notes"]:
        with st.expander("fetch notes"):
            for note in prices["notes"]:
                st.write(f"- {note}")

# --- input -----------------------------------------------------------------
if hasattr(st, "audio_input"):
    audio = st.audio_input("🎤 बोलकर पूछिए")
else:  # very old Streamlit
    audio = None
    st.warning("इस Streamlit में माइक्रोफ़ोन सपोर्ट नहीं है। नीचे टाइप कीजिए।")

typed = st.text_input("या यहाँ लिखिए", value=DEMO_QUESTION)
photo = st.file_uploader("📷 फसल की फोटो (वैकल्पिक)", type=["jpg", "jpeg", "png"])

if st.button("पूछिए", type="primary", **_stretch_width(st.button)):
    question = (typed or "").strip()
    stt_note = None

    if audio is not None:
        with st.spinner("सुन रहे हैं…"):
            result = voice.transcribe(audio.getvalue(), getattr(audio, "name", "audio.wav"))
        if result["text"]:
            question = result["text"]
            st.info(f"आपने कहा: {question}")
            if result.get("model") and result["model"] != config.WHISPER_MODEL:
                st.caption(
                    f"⚠️ '{config.WHISPER_MODEL}' लोड नहीं हुआ, '{result['model']}' से सुना गया — "
                    f"सटीकता कम है।"
                )
        else:
            stt_note = result["error"]
            st.warning(f"आवाज़ समझ नहीं आई ({stt_note}). नीचे लिखा सवाल इस्तेमाल किया जा रहा है।")

    if not question:
        st.error("कृपया सवाल लिखिए या बोलिए।")
        st.stop()

    image_bytes, media_type = None, "image/jpeg"
    if photo is not None:
        image_bytes = photo.getvalue()
        media_type = "image/png" if photo.name.lower().endswith(".png") else "image/jpeg"

    with st.spinner("मंडी भाव और एजेंट देख रहे हैं…"):
        outcome = agent.answer(question, image_bytes, media_type, prices=prices)

    st.success(outcome["reply"])

    spoken = voice.speak(outcome["reply"])
    if spoken["audio"]:
        st.audio(spoken["audio"], format="audio/mp3")
    else:
        st.caption(f"🔇 आवाज़ नहीं बनी ({spoken['error']}). ऊपर का टेक्स्ट पढ़िए।")

    if outcome["mode"] == "offline":
        st.caption(f"ℹ️ Agent fallback path used: {outcome['error']}")

    # --- evidence for the judges -------------------------------------------
    price_result = outcome.get("price_result")
    if price_result and not price_result.get("error"):
        st.subheader("मंडी तुलना — ट्रांसपोर्ट के बाद")
        frame = pd.DataFrame(price_result["ranked"])[
            ["mandi", "modal_price", "distance_km", "transport_per_qtl", "net_per_qtl", "total_net_rs"]
        ]
        frame.columns = ["मंडी", "भाव ₹/क्विंटल", "दूरी किमी", "ट्रांसपोर्ट ₹", "हाथ में ₹/क्विंटल", "कुल ₹"]
        st.dataframe(frame, hide_index=True, **_stretch_width(st.dataframe))
        msp_text = (
            f"MSP ₹{price_result['msp']:,}/क्विंटल ({price_result['msp_meta']['season']})"
            if price_result.get("msp")
            else "MSP उपलब्ध नहीं"
        )
        st.caption(
            f"{msp_text} · {price_result['data']['label_hi']} · "
            f"{price_result['mandis_compared']} मंडी तुलना · "
            f"ट्रांसपोर्ट ₹{price_result['transport_rs_per_qtl_km']}/क्विंटल/किमी (अनुमान)"
        )

    with st.expander("🧠 Agent reasoning trace"):
        st.json(outcome["trace"])
        st.caption(f"mode: {outcome['mode']} · model: {config.ANTHROPIC_MODEL}")
