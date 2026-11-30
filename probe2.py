"""Throwaway probe: paginate all MP soybean records. Deleted after use."""
import json
import urllib.parse
import urllib.request

RESOURCE = "9ef84268-d588-465a-a308-a864a43d0070"
KEY = "579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b"


def call(offset):
    params = {
        "api-key": KEY,
        "format": "json",
        "limit": 100,
        "offset": offset,
        "filters[state.keyword]": "Madhya Pradesh",
        "filters[commodity]": "Soyabean",
    }
    url = f"https://api.data.gov.in/resource/{RESOURCE}?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


rows, offset = [], 0
while offset < 400:
    d = call(offset)
    recs = d.get("records", [])
    rows.extend(recs)
    if not recs:
        break
    offset += len(recs)
print("collected", len(rows), "of total", d.get("total"))

best = {}
for r in rows:
    k = r["market"]
    if k not in best or r["arrival_date"] > best[k]["arrival_date"]:
        best[k] = r

print(f"\n{len(best)} distinct markets:\n")
for m in sorted(best):
    r = best[m]
    print(f"  {m:38s} {r['district']:15s} modal={r['modal_price']:6} {r['arrival_date']}")

print("\n--- does any market name contain Indore/Mhow/Sanwer/Dewas/Ujjain/Dhar? ---")
for m in sorted(best):
    if any(t.lower() in m.lower() for t in ["indore", "mhow", "sanwer", "dewas", "ujjain", "dhar", "hatod", "depalpur"]):
        print(" ", m, "|", best[m]["district"], "|", best[m]["modal_price"])

print("\n--- record count per market (all dates) ---")
from collections import Counter
for m, c in Counter(r["market"] for r in rows).most_common(12):
    print(f"  {m:38s} {c}")

print("\n--- raw sample of one Indore-area row if present ---")
for r in rows:
    if "indore" in r["market"].lower():
        print(json.dumps(r, ensure_ascii=False, indent=2))
        break
