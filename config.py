"""Facts and assumptions for Mandi Mitra.

Every number in this file is either (a) verified and cited, or (b) an explicitly
labelled assumption that must be validated in the field. Nothing is invented.

Verified values
---------------
MSP for Soybean (Yellow), Kharif Marketing Season 2026-27 = Rs 5708/quintal.
Source: PIB, "Cabinet approves Minimum Support Prices (MSP) for Kharif Crops for
Marketing Season 2026-27", 13 May 2026.
https://pib.gov.in/PressReleasePage.aspx?PRID=2260618
(Cross-checked against the DES statement "Minimum Support Price (Marketing
Season-wise)" as on 30.09.2026.)

Agmarknet market names below were read off live data.gov.in records on
30 Nov 2026. Agmarknet appends " APMC" to market names and records the soybean
commodity as "Soyabean", so those spellings are kept verbatim.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"
CACHE_FILE = CACHE_DIR / "mp_soybean.json"
SAMPLE_FILE = DATA_DIR / "sample_prices.json"
AUDIO_DIR = CACHE_DIR / "tts"


def _load_dotenv(path: Path = ROOT / ".env") -> None:
    """Tiny .env loader so the project needs no extra dependency."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()

# --- LLM -------------------------------------------------------------------
# Verified current model ID (Claude Sonnet 5.5, released 28 Sep 2026).
# Override with ANTHROPIC_MODEL if you want a cheaper/faster tier for rehearsal.
ANTHROPIC_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "").strip()
CLAUDE_TIMEOUT_SECONDS = float(os.getenv("CLAUDE_TIMEOUT_SECONDS", "45"))
CLAUDE_MAX_TOOL_ROUNDS = 5

# --- Agmarknet / data.gov.in ----------------------------------------------
# Resource: "Current Daily Price of Various Commodities from Various Markets
# (Mandi)", Ministry of Agriculture and Farmers Welfare.
AGMARKNET_RESOURCE = "9ef84268-d588-465a-a308-a864a43d0070"
AGMARKNET_URL = f"https://api.data.gov.in/resource/{AGMARKNET_RESOURCE}"
DATA_GOV_KEY = os.getenv("DATA_GOV_IN_API_KEY", "").strip()
AGMARKNET_TIMEOUT_SECONDS = float(os.getenv("AGMARKNET_TIMEOUT_SECONDS", "10"))
AGMARKNET_RETRIES = int(os.getenv("AGMARKNET_RETRIES", "2"))
# data.gov.in sits behind a WAF and rate-limits (HTTP 429). The live demo must
# never depend on it: the app falls back to a local cache, then to a snapshot.

COMMODITY = "Soyabean"
STATE = "Madhya Pradesh"
DISTRICTS = ["Indore", "Dewas", "Ujjain", "Dhar"]

# --- Supported prices ------------------------------------------------------
MSP = {
    "Soyabean": {
        "price": 5708,
        "crop": "Soybean (Yellow)",
        "season": "Kharif 2026-27",
        "source": "PIB / CCEA, 13 May 2026",
        "url": "https://pib.gov.in/PressReleasePage.aspx?PRID=2260618",
    }
}

# --- Geography -------------------------------------------------------------
# Agmarknet market name -> (lat, lon). Keys must match the `market` field
# exactly; `match_market()` below tolerates the " APMC" suffix and minor
# renames.
# TODO(verify): coordinates are town-centre approximations (+-2 km). Confirm
# the real mandi gate location with a field visit before quoting distances.
MANDIS: dict[str, tuple[float, float]] = {
    # Indore district
    "Indore APMC": (22.7196, 75.8577),
    "Mhow (Ambedkar Nagar) APMC": (22.5522, 75.7610),
    "Sanwer APMC": (22.9742, 75.8334),
    "Gautampura APMC": (22.9860, 75.6300),
    # Dewas district
    "Dewas APMC": (22.9676, 76.0534),
    "Bagli APMC": (22.6397, 76.3477),
    "Kannod APMC": (22.6667, 76.7333),
    "Khategaon APMC": (22.5333, 76.9167),
    "Sonkatch APMC": (22.9833, 76.3500),
    # Ujjain district
    "Ujjain APMC": (23.1765, 75.7885),
    "Nagda APMC": (23.4500, 75.4167),
    "Tarana APMC": (23.3333, 76.0333),
    "Mahidpur APMC": (23.4833, 75.6500),
    "Khachrod APMC": (23.4167, 75.5500),
    "Badnagar APMC": (23.0333, 75.2333),
    "Unhel APMC": (23.1500, 75.5500),
    # Dhar district
    "Dhar APMC": (22.5937, 75.3028),
    "Manawar APMC": (22.2333, 75.0833),
    "Badnawar APMC": (23.0167, 75.2167),
    "Dhamnod APMC": (22.2167, 75.4667),
    "Gandhwani APMC": (22.3500, 75.0167),
}

# Village / town a farmer might name -> (lat, lon) plus spoken aliases.
# TODO(verify): confirm with field visits; add the villages you actually visit.
VILLAGES: dict[str, dict] = {
    "Hatod": {
        "coord": (22.8000, 75.7333),
        "district": "Indore",
        "aliases": ["हातोद", "हाटोद", "hatod", "hat0d"],
    },
    "Depalpur": {
        "coord": (22.8500, 75.5500),
        "district": "Indore",
        "aliases": ["देपालपुर", "depalpur", "depalpur"],
    },
    "Betma": {
        "coord": (22.6833, 75.6167),
        "district": "Indore",
        "aliases": ["बैतमा", "betma"],
    },
    "Sanwer": {
        "coord": (22.9742, 75.8334),
        "district": "Indore",
        "aliases": ["सांवेर", "sanwer"],
    },
    "Mhow": {
        "coord": (22.5522, 75.7610),
        "district": "Indore",
        "aliases": ["महू", "mhow", "ambedkar nagar"],
    },
    "Indore": {
        "coord": (22.7196, 75.8577),
        "district": "Indore",
        "aliases": ["इंदौर", "indore"],
    },
    "Dewas": {
        "coord": (22.9676, 76.0534),
        "district": "Dewas",
        "aliases": ["देवास", "dewas"],
    },
    "Ujjain": {
        "coord": (23.1765, 75.7885),
        "district": "Ujjain",
        "aliases": ["उज्जैन", "ujjain"],
    },
    "Dhar": {
        "coord": (22.5937, 75.3028),
        "district": "Dhar",
        "aliases": ["धार", "dhar"],
    },
}

# --- Cost model ------------------------------------------------------------
# Rs per quintal per km, applied to road distance. This is an ASSUMPTION, not a
# verified tariff: a tractor-trolley carrying ~50 quintals costs roughly
# Rs 25-40/km, i.e. Rs 0.5-0.8/quintal/km. Confirm the real rate with a local
# transporter before publishing any "you will earn X more" claim.
# TODO(verify): replace with a measured rate from your field visits.
TRANSPORT_RS_PER_QTL_KM = float(os.getenv("TRANSPORT_RS_PER_QTL_KM", "1.0"))
# Straight-line distance understates real road distance; 1.3 is a standard
# detour factor for this terrain. TODO(verify) against a route planner.
ROAD_DISTANCE_FACTOR = 1.3

# --- Voice -----------------------------------------------------------------
WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small")
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "cpu")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")
TTS_LANG = "hi"
TTS_TIMEOUT_SECONDS = float(os.getenv("TTS_TIMEOUT_SECONDS", "12"))

# --- WhatsApp (Twilio) -----------------------------------------------------
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "").strip()
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "").strip()
TWILIO_WHATSAPP_FROM = os.getenv("TWILIO_WHATSAPP_FROM", "").strip()
# Public HTTPS base URL of this webhook (ngrok / cloudflared). Required for
# Twilio to fetch the MP3 we send back.
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/")


# Devanagari names, because gTTS reads "Gautampura" as English but
# "गौतमपुरा" correctly. Used for the spoken reply and the agent prompt.
# TODO(verify): have a native speaker check these transliterations.
HI_NAMES = {
    "Hatod": "हातोद",
    "Depalpur": "देपालपुर",
    "Betma": "बैतमा",
    "Sanwer": "सांवेर",
    "Mhow": "महू",
    "Indore": "इंदौर",
    "Dewas": "देवास",
    "Ujjain": "उज्जैन",
    "Dhar": "धार",
    "Indore APMC": "इंदौर",
    "Mhow (Ambedkar Nagar) APMC": "महू",
    "Sanwer APMC": "सांवेर",
    "Gautampura APMC": "गौतमपुरा",
    "Dewas APMC": "देवास",
    "Bagli APMC": "बागली",
    "Kannod APMC": "कन्नौद",
    "Khategaon APMC": "खातेगाँव",
    "Sonkatch APMC": "सोनकच्छ",
    "Ujjain APMC": "उज्जैन",
    "Nagda APMC": "नागदा",
    "Tarana APMC": "तराना",
    "Mahidpur APMC": "महिदपुर",
    "Khachrod APMC": "खचरोद",
    "Badnagar APMC": "बड़नगर",
    "Unhel APMC": "उन्हेल",
    "Dhar APMC": "धार",
    "Manawar APMC": "मनावर",
    "Badnawar APMC": "बदनावर",
    "Dhamnod APMC": "धामनोद",
    "Gandhwani APMC": "गंधवानी",
}

HI_MONTHS = [
    "जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून",
    "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर",
]


def hi_name(name: str) -> str:
    """Devanagari name when we have one, otherwise the original."""
    return HI_NAMES.get(name, name.replace(" APMC", "").strip())


def hi_date(iso_date: str) -> str:
    """'2026-11-30' -> '30 नवंबर 2026', so TTS reads a date not a code."""
    from datetime import datetime

    try:
        parsed = datetime.strptime(iso_date, "%Y-%m-%d")
    except (ValueError, TypeError):
        return iso_date or ""
    return f"{parsed.day} {HI_MONTHS[parsed.month - 1]} {parsed.year}"


def msp_for(commodity: str = COMMODITY) -> dict | None:
    """MSP record for a commodity, tolerating the Soybean/Soyabeen spelling."""
    key = "Soyabean" if commodity.strip().lower() in {"soyabean", "soybean", "soya"} else commodity
    return MSP.get(key)
