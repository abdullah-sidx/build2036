"""Throwaway probe: per-district mandi names with 429 backoff. Deleted after use."""
import json, time, urllib.parse, urllib.request

RESOURCE = "9ef84268-d588-465a-a308-a864a43d0070"
KEY = "579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b"


def call(district, retries=4):
    params = {
        "api-key": KEY, "format": "json", "limit": 50,
        "filters[state.keyword]": "Madhya Pradesh",
        "filters[commodity]": "Soyabean",
        "filters[district]": district,
    }
    url = f"https://api.data.gov.in/resource/{RESOURCE}?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    for i in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 429 and i < retries - 1:
                time.sleep(10 * (i + 1))
                continue
            raise
    return {}


for d in ["Indore", "Dewas", "Ujjain", "Dhar"]:
    print(f"=== district={d} ===")
    try:
        data = call(d)
        recs = data.get("records", [])
        print("total:", data.get("total"), "returned:", len(recs))
        for r in recs:
            print(f"   market={r['market']!r:32} variety={r['variety']:12} modal={r['modal_price']:6} {r['arrival_date']}")
    except Exception as e:
        print("  FAILED:", type(e).__name__, e)
    time.sleep(6)
