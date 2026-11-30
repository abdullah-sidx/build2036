"""Pull today's real Agmarknet soybean prices for Madhya Pradesh into the cache.

    python scripts/fetch_prices.py              # cache only
    python scripts/fetch_prices.py --sample     # also refresh data/sample_prices.json
    python scripts/fetch_prices.py --all-mp     # whole state, not just our districts

Needs DATA_GOV_IN_API_KEY (free from https://data.gov.in/user/register).
Exit code is 1 if the pull failed, so you can chain it into a cron/Task Scheduler
job and keep the last good cache.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config  # noqa: E402
import mandi  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", action="store_true", help="also write the committed snapshot")
    parser.add_argument("--all-mp", action="store_true", help="pull every district in MP, not just ours")
    parser.add_argument("--state", default=config.STATE)
    parser.add_argument("--commodity", default=config.COMMODITY)
    args = parser.parse_args()

    if not config.DATA_GOV_KEY:
        print("ERROR: DATA_GOV_IN_API_KEY is not set.", file=sys.stderr)
        print("Get a free key at https://data.gov.in/user/register and put it in .env", file=sys.stderr)
        return 1

    districts = None if args.all_mp else config.DISTRICTS
    print(f"Fetching {args.commodity} in {args.state} "
          f"({'all districts' if districts is None else ', '.join(districts)}) ...")
    try:
        rows = mandi.fetch_live(commodity=args.commodity, state=args.state, districts=districts)
    except mandi.FetchError as exc:
        print(f"FETCH FAILED: {exc}", file=sys.stderr)
        print("The app will fall back to the existing cache / snapshot.", file=sys.stderr)
        return 1

    path = mandi.write_cache(rows, state=args.state, commodity=args.commodity)
    print(f"OK  {len(rows)} rows -> {path}")

    by_date = Counter(row["arrival_date"] for row in rows)
    print("dates:", dict(sorted(by_date.items())))
    print("\nper-market best modal price (what the app ranks on):")
    for row in sorted(mandi.aggregate(rows), key=lambda r: -r["modal_price"]):
        print(f"  {row['market']:30s} {row['district']:12s} "
              f"{row['modal_price']:7.0f}  {row['arrival_date']}  ({row.get('variety', '')})")

    if args.sample:
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["source"] = "Agmarknet snapshot (captured by scripts/fetch_prices.py --sample)"
        payload["note"] = (
            "Real prices captured on the fetch date. NOT live data. Used only when "
            "both the live API and the cache are unavailable."
        )
        config.SAMPLE_FILE.parent.mkdir(parents=True, exist_ok=True)
        config.SAMPLE_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\nSnapshot written -> {config.SAMPLE_FILE}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
