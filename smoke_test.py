"""Throwaway smoke test. Deleted before handover."""
import json

import agent
import config
import mandi

print("== market matching ==")
for name in ["Indore APMC", "Mhow (Ambedkar Nagar) APMC", "Dewas APMC", "Unhel APMC", "Somewhere APMC"]:
    print(f"  {name:30s} -> {mandi.match_market(name)}")

print("\n== village resolution ==")
for name in ["हातोद", "Hatod", "हाटोद", "hatod se hoon", "Depalpur", "कहीं नहीं"]:
    print(f"  {name:16s} -> {mandi.resolve_village(name)}")

print("\n== offline parse ==")
q = "मैं हातोद से हूँ, 20 क्विंटल सोयाबीन है, कहाँ बेचूँ?"
print("  ", agent.offline_parse(q))

print("\n== rank from snapshot (force sample path) ==")
sample = json.loads(config.SAMPLE_FILE.read_text(encoding="utf-8"))
bundle = {"provenance": mandi._provenance(sample, "sample"), "rows": sample["rows"], "notes": []}
result = mandi.rank_mandis("Hatod", 20, prices=bundle)
print("  village:", result["village"], "| compared:", result["mandis_compared"])
print("  skipped:", result["skipped_no_coordinates"])
print("  msp:", result["msp"], "| best_below_msp:", result["best_below_msp"])
for row in result["ranked"]:
    print(f"    {row['mandi']:28s} modal={row['modal_price']:5d} d={row['distance_km']:4d}km "
          f"tr={row['transport_per_qtl']:4d} net={row['net_per_qtl']:5d} total={row['total_net_rs']:7d}")

print("\n== offline reply ==")
reply = agent.offline_reply(result, 20)
print("  ", reply)
print("  sentences:", len([s for s in reply.split("।") if s.strip()]))

print("\n== unknown village ==")
bad = mandi.rank_mandis("Atlantis", 20, prices=bundle)
print("  error:", bad.get("error"))
print("  reply:", agent.offline_reply(bad, 20))

print("\n== agent.answer without API key (offline path) ==")
out = agent.answer(q, prices=bundle)
print("  mode:", out["mode"], "| error:", out["error"])
print("  reply:", out["reply"])
print("  trace tools:", [t["tool"] for t in out["trace"]])
