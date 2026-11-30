# Mandi Mitra — architecture

Voice-first price agent for soybean farmers in Malwa. One agent loop, four tools,
two channels, three layers of price-data fallback.

## Request flow

```mermaid
flowchart LR
    subgraph farmer["Farmer"]
        V["🎤 Hindi voice note"]
        T["⌨️ Typed question"]
        P["📷 Crop photo"]
    end

    subgraph channels["Channels"]
        ST["Streamlit web app<br/>(demo screen)"]
        WA["WhatsApp via Twilio<br/>(FastAPI webhook)"]
    end

    subgraph speech["Speech layer — voice.py"]
        STT["faster-whisper<br/>Hindi STT"]
        TTS["gTTS<br/>Hindi TTS + disk cache"]
    end

    subgraph brain["Agent — agent.py"]
        CL["Claude Sonnet 5.5<br/>tool-use loop"]
        FB["Deterministic fallback<br/>(same tool, template reply)"]
    end

    subgraph tools["Tools — mandi.py"]
        RM["rank_mandis()"]
        DIST["Haversine × 1.3<br/>road km"]
        NET["net = modal − (km × ₹/qtl/km)"]
        MSP["MSP gate check<br/>₹5,708 (KMS 2026-27)"]
    end

    subgraph data["Price data — 3 fallbacks"]
        LIVE["data.gov.in Agmarknet<br/>resource 9ef84268…"]
        CACHE["data/cache/mp_soybean.json<br/>last good pull"]
        SNAP["data/sample_prices.json<br/>committed real snapshot"]
    end

    V --> ST --> STT --> CL
    T --> ST --> CL
    P --> ST --> CL
    V --> WA --> STT
    P --> WA --> CL

    CL -->|tool_use| RM
    CL -.->|API/key/network down| FB --> RM
    RM --> DIST --> NET --> MSP
    RM --> LIVE
    LIVE -.->|429 / WAF / timeout| CACHE
    CACHE -.->|missing| SNAP

    CL -->|Hindi text| TTS
    FB -->|Hindi text| TTS
    TTS --> ST
    TTS --> WA
    ST --> V
    WA --> V
```

## Why it is shaped like this

| Decision | Reason |
| --- | --- |
| No app, voice in / voice out | Field research on agritech adoption: farmers avoid installing apps, avoid long text, and already use WhatsApp. |
| Net-earning ranking, not raw price | A mandi ₹200/q higher but 80 km further can be the worse trade. The farmer's real question is "what do I take home". |
| Provenance on every answer | Prices are never shown without the data date and whether it is live, cached or a snapshot. A wrong number destroys trust faster than no number. |
| Deterministic fallback path | The agent is the feature, but it must not be the single point of failure on stage. Same tool, same numbers, no LLM. |
| Tool boundary at `rank_mandis` | The model never touches the price API, never computes a number itself. Everything quantitative is deterministic and inspectable. |
| No pesticide doses | Vision gives a likely problem and a confidence; spraying advice goes to the KVK. This is a safety constraint, not a limitation. |

## Data contract

`rank_mandis()` returns, among other fields:

```json
{
  "village": "Hatod", "village_hi": "हातोद", "quantity_qtl": 20.0,
  "ranked": [{"mandi": "Gautampura", "mandi_hi": "गौतमपुरा", "modal_price": 8000,
              "distance_km": 30, "transport_per_qtl": 30, "net_per_qtl": 7970,
              "total_net_rs": 159396, "arrival_date_hi": "30 नवंबर 2026"}],
  "msp": 5708, "best_below_msp": false, "extra_vs_worst_rs": 18646,
  "data": {"kind": "live", "label_hi": "Agmarknet लाइव — 2026-11-30", "is_sample": false}
}
```

The `data.kind` field (`live` → `cache` → `sample`) drives both the UI badge and
the agent's instruction to say "यह डेमो डेटा है" when the number is not live.
