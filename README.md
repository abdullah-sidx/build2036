# 🌾 Mandi Mitra

A voice-first AI agent for small soybean farmers in Malwa, Madhya Pradesh.

A farmer speaks in Hindi — *"मैं हातोद से हूँ, 20 क्विंटल सोयाबीन है, कहाँ बेचूँ?"* — and
the agent ranks nearby mandis by **money in hand after transport cost**, compares
with MSP, optionally reads a crop photo, and answers **out loud in Hindi**.

Built for BUILD 2036 (TiE Global Summit), Frontier 06: Rise of New India.
Finale: Indore, 14 Dec 2026.

---

## What I verified, and what I corrected

The starter document was mostly right, but four things were wrong or stale. All
fixed here:

| Item in the draft | Reality (checked 30 Nov 2026) |
| --- | --- |
| `MODEL = "claude-sonnet-5-5"` | ✅ **Correct.** Sonnet 5.5, released 28 Sep 2026. The dated `claude-sonnet-4-5-20250929` retires **today**. Keep the dateless ID. |
| `"filters[state]": state` | ❌ **Wrong parameter.** data.gov.in uses `filters[state.keyword]`. `filters[state]` silently returns unfiltered data. |
| `MANDIS = {"Indore": …}` | ❌ **Names never matched.** Agmarknet returns `"Indore APMC"`, `"Mhow (Ambedkar Nagar) APMC"`, `"Sanwer APMC"`. Every row was skipped. |
| `MSP = 5328` | ⚠️ **Last season.** Kharif 2026-27 soybean (yellow) MSP is **₹5,708** (PIB/CCEA, 13 May 2026). ₹5,328 was 2025-26. |

Also confirmed with live data:

- The resource ID `9ef84268-d588-465a-a308-a864a43d0070` is correct.
- **Agmarknet publishes several rows per market per day** (different varieties:
  `"Soyabeen"`, `"Yellow"`, sometimes wildly different prices). The app keeps the
  highest modal price per market and says so, instead of averaging grades.
- The public demo key caps `limit` at 10, so the fetch queries **district by
  district** and paginates on the count the server actually returns.
- `st.audio_input` needs Streamlit ≥ 1.40; installed here is **1.67.0**. ✅
- The Claude SDK tool-use shape in the draft (`tool_use` → `tool_result` with
  matching `tool_use_id`) is still current. ✅

Live sample record (real, 30 Nov 2026):

```json
{"state": "Madhya Pradesh", "district": "Indore", "market": "Indore APMC",
 "commodity": "Soyabean", "variety": "Soyabeen", "grade": "FAQ",
 "arrival_date": "30/11/2026", "min_price": 5000, "max_price": 7900,
 "modal_price": 7635}
```

---

## Quickstart (Windows, Git Bash)

```bash
cd /c/Users/abdul/Desktop/Projects/build2036

# 1. dependencies (venv already created as .venv)
./.venv/Scripts/python.exe -m pip install -r requirements.txt

# 2. keys
cp .env.example .env        # then edit .env
#   ANTHROPIC_API_KEY=...      (agent + crop photos)
#   DATA_GOV_IN_API_KEY=...    (free: https://data.gov.in/user/register)

# 3. pull today's real prices into the cache + refresh the committed snapshot
./.venv/Scripts/python.exe scripts/fetch_prices.py --sample

# 4. warm the Whisper weights and the TTS cache BEFORE you demo
./.venv/Scripts/python.exe scripts/prefetch.py

# 5. run
./.venv/Scripts/python.exe -m streamlit run app.py
```

Open <http://localhost:8501>. Ask: *"मैं हातोद से हूँ, 20 क्विंटल सोयाबीन है, कहाँ बेचूँ?"*

PowerShell users: `py -3.11 -m venv .venv`, then `.\.venv\Scripts\python.exe` instead.

### Verify each step

| Step | Test | Expected |
| --- | --- | --- |
| deps | `./.venv/Scripts/python.exe -c "import streamlit, anthropic, faster_whisper, gtts"` | no output |
| data key | `./.venv/Scripts/python.exe scripts/fetch_prices.py` | `OK <n> rows -> data/cache/mp_soybean.json` + a price table |
| voice | `./.venv/Scripts/python.exe scripts/prefetch.py` | `Whisper ready.` then `TTS ready` |
| app | open localhost:8501, press **पूछिए** | Hindi reply + MP3 + mandi table + trace |

---

## Rehearse without the internet

This is the point of the whole fallback design.

1. Run `scripts/fetch_prices.py` and `scripts/prefetch.py` while you still have wifi.
2. Turn wifi **off**.
3. Run the app. It reads `data/cache/mp_soybean.json`, shows **"सहेजा हुआ डेटा"**
   in the sidebar, and the agent falls back to the deterministic Hindi reply.
4. You still get: a mandi name, a rupee figure, the MSP comparison and audio
   (cached MP3s).

The UI never claims live data it does not have. The sidebar badge and the spoken
answer both say which of the three sources was used.

### The three price sources

```
live data.gov.in  →  data/cache/mp_soybean.json  →  data/sample_prices.json
   (10 s timeout)      (last good pull)              (real snapshot, committed)
```

`data/sample_prices.json` holds **real** prices captured by
`scripts/fetch_prices.py --sample`, not invented numbers — it is labelled a
snapshot, `is_sample: true`, and the agent is instructed to say "यह डेमो डेटा है".

---

## WhatsApp (Twilio sandbox)

```bash
./.venv/Scripts/python.exe -m uvicorn whatsapp_bot.server:app --host 127.0.0.1 --port 8000
```

1. Join the Twilio WhatsApp sandbox from your phone.
2. Expose the server: `cloudflared tunnel --url http://127.0.0.1:8000`
   (or `ngrok http 8000`).
3. Put the tunnel URL in `.env` as `PUBLIC_BASE_URL` (no trailing slash) and
   restart — Twilio must be able to fetch the MP3 we send back.
4. Set the sandbox "When a message comes in" webhook to `<PUBLIC_BASE_URL>/webhook`, method `POST`.
5. Fill `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM`.

Then send a voice note, a photo, or text to the sandbox number. You get a text
reply plus a follow-up voice message.

Test the webhook without Twilio (signature check is skipped when no auth token is set):

```bash
curl -s -X POST http://127.0.0.1:8000/webhook \
  -d "From=whatsapp:+919999999999" \
  --data-urlencode "Body=हातोद 20 क्विंटल सोयाबीन कहाँ बेचूँ"
```

---

## Files

| File | Job |
| --- | --- |
| `config.py` | Every fact and assumption: MSP + source, real Agmarknet market names, village coordinates, cost model. |
| `mandi.py` | Price layer: live → cache → snapshot, market/village matching, net-earning ranking. |
| `agent.py` | Claude tool-use loop, plus the deterministic Hindi fallback. |
| `voice.py` | faster-whisper in, gTTS out, both best-effort. |
| `app.py` | Streamlit demo screen. |
| `whatsapp_bot/server.py` | Twilio WhatsApp webhook (FastAPI). |
| `scripts/fetch_prices.py` | Real-price pull → cache (+ `--sample`). |
| `scripts/prefetch.py` | Pre-download model weights, warm TTS. |
| `ARCHITECTURE.md` | Mermaid diagram for the submission. |

---

## Assumptions you must verify before quoting numbers

These are marked `TODO(verify)` in `config.py`:

- **Transport rate** — `₹1.0` per quintal per km is an assumption. A tractor-trolley
  carrying ~50 quintals costs roughly ₹25–40/km (≈ ₹0.5–0.8/qtl/km). Measure it.
- **Road-distance factor** — `1.3` × straight line. Check against a route planner.
- **Market coordinates** — town-centre approximations, ±2 km. Confirm the mandi gate.
- **Village list** — only 9 villages. Add the ones you actually visit.
- **Hindi transliterations** — have a native speaker check `HI_NAMES` in `config.py`.
- **MSP** — ₹5,708 for KMS 2026-27. Re-check the PIB release if the season changes.
- **Markets without coordinates** (`Haatpipliya`, `Loharda`, `Rajgarh`) are
  excluded from ranking and listed in `skipped_no_coordinates` rather than guessed.

## Safety rules baked into the agent

- No pesticide names, doses or spray schedules, ever. The agent names a likely
  problem with a confidence level and sends the farmer to the KVK.
- No invented prices, MSP values, distances or scheme rules.
- Replies are trimmed to **4 sentences** in code (`trim_sentences`), not just asked
  for in the prompt, because the text is read aloud.
- Every price carries its date and source into both the UI and the spoken answer.

## Known limitations

- Whisper is fed sentence-level clean speech in testing; real field audio (wind,
  dialect, background noise) will be harder. Rehearse with a real recording.
- Crop-photo diagnosis is a general vision model, not a trained pathology model.
  It is presented as a hint, not a diagnosis.
- gTTS needs internet; if it fails the app degrades to text and says so.
- The `click` version is pinned `<8.2` because gTTS 2.5.4 declares that ceiling
  while `huggingface-hub` wants `>=8.4.2`. Both import and run fine; the pin only
  satisfies gTTS, and hf-hub's click usage is CLI-only.
