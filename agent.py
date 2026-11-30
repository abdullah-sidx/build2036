"""The agent: a Claude tool-use loop over the mandi price tools.

Two paths, on purpose:
  * "claude"  - the real agent, which also handles crop photos and free-form
                Hindi.
  * "offline" - a deterministic Hindi reply built straight from the same tool
                output. If the network, the API key or the model is down on
                stage, the farmer still hears a correct rupee figure.

Both paths leave the same `trace` so the judges can see what the agent did.
"""

from __future__ import annotations

import base64
import json
import re
from typing import Any

import config
import mandi

SYSTEM_PROMPT = """You are Mandi Mitra, a voice assistant for small soybean farmers in Malwa, Madhya Pradesh.

HOW YOU SPEAK
- Your reply is read aloud by a text-to-speech engine. Write simple spoken Hindi in Devanagari, at most 4 short sentences.
- No lists, no markdown, no headings, no English words unless there is no Hindi word for it.
- Lead with the number the farmer asked for: the best mandi and the rupees in hand.

WHAT YOU MUST DO
- Always call the rank_mandis tool for any price question. Never state a price that did not come from the tool.
- Quote prices as rupees per quintal (रुपये प्रति क्विंटल) and totals as rupees.
- State the date of the price data, and the transport cost assumption you used.
- If the tool reports that the data is sample or demo data, say साफ़ शब्दों में "यह डेमो डेटा है".
- Compare with MSP when the tool returns it: say clearly whether the price is above or below MSP, and by how much.
- If the tool cannot recognise the village, ask one short question naming one or two villages you do support.
- Use the Hindi names the tool returns (village_hi, mandi_hi) when you speak, and the dates as arrival_date_hi.

CROP PHOTOS
- Name the most likely problem and your confidence (कम / मध्यम / ज़्यादा).
- Say that a photo cannot replace an expert: advise confirming with the local Krishi Vigyan Kendra (KVK) before spraying.
- NEVER give pesticide names, doses or spray schedules. Tell them to follow the product label or ask the KVK.

WHAT YOU MUST NOT DO
- Do not invent prices, MSP values, distances, scheme rules or deadlines.
- Do not promise a guaranteed sale price.
"""

TOOLS = [
    {
        "name": "rank_mandis",
        "description": (
            "Rank nearby mandis by NET earning per quintal after transport cost, "
            "using the latest Agmarknet modal prices, and compare with MSP."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "village": {
                    "type": "string",
                    "description": "Village or town the farmer is selling from, as said by the farmer.",
                },
                "quantity_qtl": {"type": "number", "description": "Quantity in quintals."},
                "commodity": {"type": "string", "description": "Crop name, default Soyabean."},
                "transport_rs_per_qtl_km": {
                    "type": "number",
                    "description": "Transport cost in rupees per quintal per km. Omit to use the default.",
                },
            },
            "required": ["village", "quantity_qtl"],
        },
    }
]

_client: Any = None


def _get_client():
    """Build the Anthropic client once, with a hard timeout for stage use."""
    global _client
    if _client is None:
        from anthropic import Anthropic

        _client = Anthropic(api_key=config.ANTHROPIC_API_KEY, timeout=config.CLAUDE_TIMEOUT_SECONDS)
    return _client


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def trim_sentences(text: str, limit: int = 4) -> str:
    """Keep at most `limit` sentences, because the reply is spoken aloud."""
    text = (text or "").strip()
    if not text:
        return text
    parts = re.split(r"(?<=[।.!?])\s+", text)
    kept = [p for p in parts if p.strip()]
    return " ".join(kept[:limit]).strip() if kept else text


def _rupees(value: float | int | None) -> str:
    return f"₹{round(value):,}" if value is not None else "—"


def offline_parse(text: str) -> tuple[str | None, float]:
    """Pull a village and a quantity out of a Hindi sentence without an LLM."""
    village = mandi.resolve_village(text or "")
    match = re.search(r"(\d+(?:\.\d+)?)\s*(?:क्विंटल|कुंतल|क्विंटल|quintal|qtl|किलो|kg)", text or "", re.I)
    if not match:
        match = re.search(r"(\d+(?:\.\d+)?)", text or "")
    quantity = float(match.group(1)) if match else 0.0
    return village, quantity


def offline_reply(result: dict, quantity: float) -> str:
    """Deterministic Hindi answer straight from the tool output."""
    if result.get("error"):
        villages = ", ".join(result.get("known_villages", [])[:3])
        return f"माफ़ कीजिए, मुझे गाँव समझ नहीं आया। आप किस गाँव से हैं? {villages} जैसे गाँव में से?"

    best = result["ranked"][0]
    msp = result.get("msp")
    village = result.get("village_hi") or result["village"]
    mandi_name = best.get("mandi_hi") or best["mandi"]
    date = best.get("arrival_date_hi") or best["arrival_date"]
    sentences = [
        f"{village} से सबसे अच्छा विकल्प {mandi_name} मंडी है, "
        f"वहाँ {date} का भाव {_rupees(best['modal_price'])} प्रति क्विंटल था।",
        f"{best['distance_km']} किलोमीटर का ट्रांसपोर्ट {_rupees(best['transport_per_qtl'])} प्रति क्विंटल "
        f"हटाकर आपके हाथ में {_rupees(best['net_per_qtl'])} प्रति क्विंटल बचेंगे, "
        f"यानी {round(quantity)} क्विंटल पर करीब {_rupees(best['total_net_rs'])}।",
    ]
    if msp:
        if result.get("best_below_msp"):
            sentences.append(
                f"यह भाव एमएसपी {_rupees(msp)} से {_rupees(abs(result['best_modal_vs_msp']))} कम है, "
                f"इसलिए एमएसपी पर बेचने के विकल्प की जानकारी भी लीजिए।"
            )
        else:
            sentences.append(
                f"यह भाव एमएसपी {_rupees(msp)} से {_rupees(result['best_modal_vs_msp'])} ज़्यादा है।"
            )
    if result.get("extra_vs_worst_rs"):
        sentences.append(
            f"अगर आप सबसे कम भाव वाली मंडी में बेचते, तो इससे करीब "
            f"{_rupees(result['extra_vs_worst_rs'])} कम मिलते।"
        )
    return trim_sentences(" ".join(sentences), 4)


def _run_tool(name: str, args: dict[str, Any]) -> dict:
    if name != "rank_mandis":
        return {"error": f"unknown tool {name}"}
    kwargs = dict(args)
    if "transport_rs_per_qtl_km" not in kwargs:
        kwargs["transport_rs_per_qtl_km"] = config.TRANSPORT_RS_PER_QTL_KM
    return mandi.rank_mandis(**kwargs)


# --------------------------------------------------------------------------
# the agent
# --------------------------------------------------------------------------
def answer(
    user_text: str,
    image_bytes: bytes | None = None,
    media_type: str = "image/jpeg",
    prices: dict | None = None,
) -> dict:
    """Answer one farmer turn.

    Returns {reply, trace, mode, error, price_result} and never raises.
    """
    trace: list[dict] = []
    price_result: dict | None = None

    if not config.ANTHROPIC_API_KEY:
        return _offline(user_text, trace, prices, "ANTHROPIC_API_KEY is not set")

    content: list[dict] = []
    if image_bytes:
        content.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": media_type,
                    "data": base64.b64encode(image_bytes).decode("ascii"),
                },
            }
        )
    content.append({"type": "text", "text": user_text or "फसल की फोटो देखिए।"})

    messages: list[dict] = [{"role": "user", "content": content}]

    try:
        client = _get_client()
        for _ in range(config.CLAUDE_MAX_TOOL_ROUNDS):
            response = client.messages.create(
                model=config.ANTHROPIC_MODEL,
                max_tokens=700,
                system=SYSTEM_PROMPT,
                tools=TOOLS,
                messages=messages,
            )
            if response.stop_reason != "tool_use":
                text = "".join(b.text for b in response.content if getattr(b, "type", "") == "text")
                return {
                    "reply": trim_sentences(text) or "क्षमा करें, उत्तर नहीं बना। दोबारा पूछिए।",
                    "trace": trace,
                    "mode": "claude",
                    "error": None,
                    "price_result": price_result,
                }

            messages.append({"role": "assistant", "content": response.content})
            results = []
            for block in response.content:
                if getattr(block, "type", "") != "tool_use":
                    continue
                output = _run_tool(block.name, dict(block.input or {}))
                if block.name == "rank_mandis" and not output.get("error"):
                    price_result = output
                trace.append({"tool": block.name, "input": dict(block.input or {}), "output": output})
                results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(output, ensure_ascii=False, default=str),
                    }
                )
            if not results:
                break
            messages.append({"role": "user", "content": results})

        return _offline(user_text, trace, prices, "agent loop ended without a final answer", price_result)

    except Exception as exc:  # noqa: BLE001 - the demo must survive any API failure
        return _offline(user_text, trace, prices, f"{type(exc).__name__}: {exc}", price_result)


def _offline(
    user_text: str,
    trace: list[dict],
    prices: dict | None,
    reason: str,
    price_result: dict | None = None,
) -> dict:
    """Deterministic path: parse the sentence, call the tool, speak the numbers."""
    if price_result is None:
        village, quantity = offline_parse(user_text)
        if village and quantity > 0:
            price_result = _run_tool(
                "rank_mandis",
                {
                    "village": village,
                    "quantity_qtl": quantity,
                    "transport_rs_per_qtl_km": config.TRANSPORT_RS_PER_QTL_KM,
                },
            )
            trace.append(
                {
                    "tool": "rank_mandis",
                    "input": {"village": village, "quantity_qtl": quantity},
                    "output": price_result,
                }
            )

    if price_result:
        _, quantity = offline_parse(user_text)
        quantity = quantity or price_result.get("quantity_qtl", 0)
        reply = offline_reply(price_result, quantity)
    else:
        reply = (
            "माफ़ कीजिए, अभी भाव की जानकारी नहीं मिल पाई। "
            "कृपया गाँव का नाम और क्विंटल में मात्रा बताइए, जैसे हातोद 20 क्विंटल।"
        )
    return {
        "reply": reply,
        "trace": trace,
        "mode": "offline",
        "error": reason,
        "price_result": price_result,
    }
