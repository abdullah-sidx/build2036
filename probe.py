"""Throwaway probe for the data.gov.in Agmarknet resource. Deleted after use."""
import json
import urllib.parse
import urllib.request

RESOURCE = "9ef84268-d588-465a-a308-a864a43d0070"
# Public demo key published in the data.gov.in swagger for this resource.
KEY = "579b464db66ec23bdd000001cdd3946e44ce4aad7209ff7b23ac571b"


def call(**filters):
    params = {"api-key": KEY, "format": "json", "limit": 100}
    params.update(filters)
    url = f"https://api.data.gov.in/resource/{RESOURCE}?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


print("=== A: filters[state.keyword] + filters[commodity] ===")
try:
    d = call(**{"filters[state.keyword]": "Madhya Pradesh", "filters[commodity]": "Soyabean"})
    print("total:", d.get("total"), "returned:", len(d.get("records", [])))
    recs = d.get("records", [])
    if recs:
        print("sample record:", json.dumps(recs[0], ensure_ascii=False, indent=2))
        print("markets:", sorted({r["market"] for r in recs}))
        print("commodities:", sorted({r["commodity"] for r in recs}))
        print("dates:", sorted({r["arrival_date"] for r in recs}))
    else:
        print("EMPTY. keys:", list(d)[:12])
except Exception as e:
    print("FAILED:", type(e).__name__, e)

print()
print("=== B: filters[commodity.keyword] ===")
try:
    d = call(**{"filters[state.keyword]": "Madhya Pradesh", "filters[commodity.keyword]": "Soyabean"})
    print("total:", d.get("total"), "returned:", len(d.get("records", [])))
except Exception as e:
    print("FAILED:", type(e).__name__, e)

print()
print("=== C: unfiltered, what does the dataset look like today ===")
try:
    d = call()
    recs = d.get("records", [])
    print("total:", d.get("total"), "returned:", len(recs))
    print("states:", sorted({r["state"] for r in recs})[:8])
    print("dates:", sorted({r["arrival_date"] for r in recs}))
except Exception as e:
    print("FAILED:", type(e).__name__, e)
