"""Mandi price layer: live Agmarknet -> local cache -> committed snapshot.

The farmer-facing rule this file enforces: never show a price without saying
where it came from and which day it belongs to. Every result carries a
`provenance` block that the UI and the agent both surface.
"""

from __future__ import annotations

import json
import math
import time
from datetime import datetime, timedelta, timezone
from difflib import get_close_matches
from pathlib import Path
from typing import Any

import requests

import config


# --------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------
IST = timezone(timedelta(hours=5, minutes=30))


def _iso_now() -> str:
    return datetime.now(IST).isoformat(timespec="seconds")


def _norm(text: str) -> str:
    return "".join(ch for ch in (text or "").lower() if ch.isalnum())


def parse_arrival_date(value: str) -> str:
    """Agmarknet gives DD/MM/YYYY; return it unchanged if unparseable."""
    try:
        return datetime.strptime(value.strip(), "%d/%m/%Y").strftime("%Y-%m-%d")
    except (ValueError, AttributeError):
        return value


def road_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Great-circle distance scaled up to approximate road distance."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(
        (lon2 - lon1) / 2
    ) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h)) * config.ROAD_DISTANCE_FACTOR


def _to_float(value: Any) -> float | None:
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------------
# live fetch
# --------------------------------------------------------------------------
class FetchError(RuntimeError):
    pass


def _get(url: str, params: dict, timeout: float) -> dict:
    last: Exception | None = None
    for attempt in range(config.AGMARKNET_RETRIES):
        try:
            resp = requests.get(
                url,
                params=params,
                timeout=timeout,
                headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
            )
            if resp.status_code == 429:
                raise FetchError("data.gov.in rate limit (HTTP 429)")
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:  # noqa: BLE001 - we deliberately degrade
            last = exc
            if attempt + 1 < config.AGMARKNET_RETRIES:
                time.sleep(1.0 + attempt)
    raise FetchError(str(last))


def fetch_live(
    commodity: str = config.COMMODITY,
    state: str = config.STATE,
    districts: list[str] | None = None,
    max_rows: int = 1000,
) -> list[dict]:
    """Pull today's prices. Raises FetchError if nothing useful came back.

    We query district by district: the public demo key caps `limit` at 10, so a
    single state-wide query would silently truncate. Per-district queries return
    that district's whole day in one call.
    """
    if not config.DATA_GOV_KEY:
        raise FetchError("DATA_GOV_IN_API_KEY is not set")

    rows: list[dict] = []
    errors: list[str] = []
    for district in districts or [None]:
        params = {
            "api-key": config.DATA_GOV_KEY,
            "format": "json",
            "limit": 1000,
            "filters[state.keyword]": state,
            "filters[commodity]": commodity,
        }
        if district:
            params["filters[district]"] = district
        try:
            payload = _get(config.AGMARKNET_URL, params, config.AGMARKNET_TIMEOUT_SECONDS)
        except FetchError as exc:
            errors.append(f"{district or state}: {exc}")
            continue

        records = payload.get("records") or []
        # A real key honours limit=1000; a clamped key caps the page. Page on
        # the count the server actually returned, never on what we asked for.
        offset = len(records)
        while records and offset < min(_to_float(payload.get("total")) or 0, max_rows) and offset:
            try:
                payload = _get(
                    config.AGMARKNET_URL,
                    {**params, "offset": offset},
                    config.AGMARKNET_TIMEOUT_SECONDS,
                )
            except FetchError as exc:
                errors.append(f"{district or state} offset {offset}: {exc}")
                break
            page = payload.get("records") or []
            if not page:
                break
            records.extend(page)
            offset += len(page)
        rows.extend(records)

    if not rows:
        raise FetchError("; ".join(errors) or "no records returned")

    cleaned = []
    for record in rows:
        modal = _to_float(record.get("modal_price"))
        market = (record.get("market") or "").strip()
        if modal is None or modal <= 0 or not market:
            continue
        cleaned.append(
            {
                "market": market,
                "district": (record.get("district") or "").strip(),
                "commodity": record.get("commodity"),
                "variety": (record.get("variety") or "").strip(),
                "min_price": _to_float(record.get("min_price")),
                "max_price": _to_float(record.get("max_price")),
                "modal_price": modal,
                "arrival_date": parse_arrival_date(record.get("arrival_date") or ""),
            }
        )
    if not cleaned:
        raise FetchError("records came back but none had a usable modal_price")
    return cleaned


# --------------------------------------------------------------------------
# cache + snapshot
# --------------------------------------------------------------------------
def write_cache(rows: list[dict], state: str = config.STATE, commodity: str = config.COMMODITY) -> Path:
    """Save a fetch to disk. `arrival_date` is the newest day in the rows."""
    config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    dates = sorted({r["arrival_date"] for r in rows if r.get("arrival_date")})
    payload = {
        "commodity": commodity,
        "state": state,
        "source": "data.gov.in Agmarknet (live)",
        "arrival_date": dates[-1] if dates else "",
        "fetched_at": _iso_now(),
        "record_count": len(rows),
        "rows": rows,
    }
    config.CACHE_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return config.CACHE_FILE


def _read_json(path: Path) -> dict | None:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None
    return None


def _provenance(payload: dict, kind: str) -> dict:
    source = payload.get("source", kind)
    if kind == "cache":
        label = f"सहेजा हुआ डेटा — {payload.get('arrival_date')} (कैश)"
        is_live, is_sample = False, False
    elif kind == "sample":
        label = f"नमूना स्नैपशॉट — {payload.get('arrival_date')} (डेमो डेटा)"
        is_live, is_sample = False, True
    else:
        label = f"Agmarknet लाइव — {payload.get('arrival_date')}"
        is_live, is_sample = True, False
    return {
        "kind": kind,
        "source": source,
        "label_hi": label,
        "arrival_date": payload.get("arrival_date", ""),
        "fetched_at": payload.get("fetched_at", ""),
        "is_live": is_live,
        "is_sample": is_sample,
        "record_count": len(payload.get("rows") or []),
    }


# A demo reruns the app on every widget click. Reuse one fetch for a couple of
# minutes so we neither hammer data.gov.in (HTTP 429) nor make the judge wait
# through the same timeout twice.
_PRICE_TTL_SECONDS = 120
_price_memo: dict[str, Any] = {}


def get_prices(districts: list[str] | None = None, force: bool = False) -> dict:
    """Live -> cache -> snapshot. Returns {provenance, rows} and never raises."""
    districts = districts or config.DISTRICTS
    memo_key = ",".join(districts)
    if not force and memo_key in _price_memo:
        stamped, bundle = _price_memo[memo_key]
        if time.time() - stamped < _PRICE_TTL_SECONDS:
            return bundle

    bundle = _get_prices_uncached(districts)
    _price_memo[memo_key] = (time.time(), bundle)
    return bundle


def _get_prices_uncached(districts: list[str]) -> dict:
    notes: list[str] = []

    try:
        rows = fetch_live(districts=districts)
        write_cache(rows)  # keep the cache warm for the stage
        payload = {"source": "data.gov.in Agmarknet (live)", "arrival_date": max(
            (r["arrival_date"] for r in rows), default=""
        ), "rows": rows, "fetched_at": _iso_now()}
        return {"provenance": _provenance(payload, "live"), "rows": rows, "notes": notes}
    except FetchError as exc:
        notes.append(f"live fetch failed: {exc}")

    cached = _read_json(config.CACHE_FILE)
    if cached and cached.get("rows"):
        rows = [r for r in cached["rows"] if r.get("district") in districts] or cached["rows"]
        return {"provenance": _provenance(cached, "cache"), "rows": rows, "notes": notes}

    notes.append("no cache on disk, using committed snapshot")
    sample = _read_json(config.SAMPLE_FILE)
    if sample and sample.get("rows"):
        rows = [r for r in sample["rows"] if r.get("district") in districts] or sample["rows"]
        return {"provenance": _provenance(sample, "sample"), "rows": rows, "notes": notes}

    return {
        "provenance": {
            **_provenance({}, "sample"),
            "label_hi": "कोई डेटा उपलब्ध नहीं",
        },
        "rows": [],
        "notes": notes + ["no sample snapshot either"],
    }


# --------------------------------------------------------------------------
# market + village matching
# --------------------------------------------------------------------------
def _build_market_lookup() -> dict[str, str]:
    lookup: dict[str, str] = {}
    for name in config.MANDIS:
        lookup[_norm(name)] = name
        lookup[_norm(name.replace("APMC", ""))] = name
    # Agmarknet sometimes renames a market between pulls.
    for alias, name in {
        "mhow": "Mhow (Ambedkar Nagar) APMC",
        "ambedkarnagar": "Mhow (Ambedkar Nagar) APMC",
        "indore": "Indore APMC",
        "ujjain": "Ujjain APMC",
        "dewas": "Dewas APMC",
        "dhar": "Dhar APMC",
        "sanwer": "Sanwer APMC",
    }.items():
        lookup.setdefault(alias, name)
    return lookup


_MARKET_LOOKUP = _build_market_lookup()


def match_market(agmarknet_name: str) -> str | None:
    key = _norm(agmarknet_name)
    if key in _MARKET_LOOKUP:
        return _MARKET_LOOKUP[key]
    stripped = _norm(agmarknet_name.replace("APMC", ""))
    if stripped in _MARKET_LOOKUP:
        return _MARKET_LOOKUP[stripped]
    close = get_close_matches(stripped, list(_MARKET_LOOKUP), n=1, cutoff=0.86)
    return _MARKET_LOOKUP[close[0]] if close else None


def resolve_village(name: str) -> str | None:
    """Map a spoken village name (Hindi or English) onto a known village."""
    if not name:
        return None
    raw = name.strip()
    key = _norm(raw)
    for village, info in config.VILLAGES.items():
        if key == _norm(village):
            return village
        if any(key == _norm(alias) for alias in info.get("aliases", [])):
            return village
    # "मैं हातोद से हूँ" style input: look for a known name inside the string.
    for village, info in config.VILLAGES.items():
        for candidate in [village, *info.get("aliases", [])]:
            if _norm(candidate) and _norm(candidate) in key:
                return village
    close = get_close_matches(key, [_norm(v) for v in config.VILLAGES], n=1, cutoff=0.8)
    if close:
        for village in config.VILLAGES:
            if _norm(village) == close[0]:
                return village
    return None


def display_market(name: str) -> str:
    return name.replace(" APMC", "").strip()


# --------------------------------------------------------------------------
# ranking
# --------------------------------------------------------------------------
def aggregate(rows: list[dict]) -> list[dict]:
    """One row per market.

    Agmarknet publishes several rows per market per day (different varieties and
    grades, e.g. Ujjain reports both "Yellow" and "Soyabeen"). We keep the
    highest modal price reported at that market and label it as such, rather
    than averaging grades together.
    """
    best: dict[str, dict] = {}
    for row in rows:
        market = match_market(row.get("market", "")) or row.get("market", "")
        row = {**row, "market": market}
        if market not in best or row["modal_price"] > best[market]["modal_price"]:
            best[market] = row
    return list(best.values())


def rank_mandis(
    village: str,
    quantity_qtl: float,
    commodity: str = config.COMMODITY,
    transport_rs_per_qtl_km: float | None = None,
    prices: dict | None = None,
) -> dict:
    """Rank mandis by net earning per quintal after transport. Never raises."""
    rate = config.TRANSPORT_RS_PER_QTL_KM if transport_rs_per_qtl_km is None else float(
        transport_rs_per_qtl_km
    )
    resolved = resolve_village(village)
    if not resolved:
        return {
            "error": f"village not recognised: {village!r}",
            "known_villages": list(config.VILLAGES),
            "hint": "Ask the farmer which village or tehsil they are in.",
        }
    try:
        quantity = float(quantity_qtl)
    except (TypeError, ValueError):
        return {"error": f"quantity not a number: {quantity_qtl!r}"}
    if quantity <= 0:
        return {"error": "quantity must be greater than zero"}

    bundle = prices or get_prices()
    origin = config.VILLAGES[resolved]["coord"]

    ranked, skipped = [], []
    for row in aggregate(bundle["rows"]):
        mandi = row["market"]
        coord = config.MANDIS.get(mandi)
        if not coord:
            skipped.append(display_market(mandi))
            continue
        distance = road_km(origin, coord)
        transport = distance * rate
        net = row["modal_price"] - transport
        ranked.append(
            {
                "mandi": display_market(mandi),
                "mandi_hi": config.hi_name(mandi),
                "mandi_full": mandi,
                "variety": row.get("variety", ""),
                "modal_price": round(row["modal_price"]),
                "arrival_date": row.get("arrival_date", ""),
                "arrival_date_hi": config.hi_date(row.get("arrival_date", "")),
                "distance_km": round(distance),
                "transport_per_qtl": round(transport),
                "net_per_qtl": round(net),
                "total_net_rs": round(net * quantity),
            }
        )

    if not ranked:
        return {
            "error": "no priced mandi with known coordinates in today's data",
            "known_villages": list(config.VILLAGES),
            "data": bundle["provenance"],
        }

    ranked.sort(key=lambda item: (-item["net_per_qtl"], item["distance_km"]))
    msp = config.msp_for(commodity)
    msp_price = msp["price"] if msp else None
    best, worst = ranked[0], ranked[-1]

    return {
        "village": resolved,
        "village_hi": config.hi_name(resolved),
        "quantity_qtl": quantity,
        "commodity": commodity,
        "transport_rs_per_qtl_km": rate,
        "ranked": ranked[:5],
        "mandis_compared": len(ranked),
        "skipped_no_coordinates": sorted(set(skipped)),
        "msp": msp_price,
        "msp_meta": msp,
        "best_modal_vs_msp": (best["modal_price"] - msp_price) if msp_price else None,
        "best_below_msp": bool(msp_price and best["modal_price"] < msp_price),
        "extra_vs_worst_rs": (best["total_net_rs"] - worst["total_net_rs"]),
        "data": bundle["provenance"],
    }
