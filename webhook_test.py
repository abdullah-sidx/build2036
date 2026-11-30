"""Throwaway webhook test with a simulated Twilio POST. Deleted before handover."""
from fastapi.testclient import TestClient

from whatsapp_bot.server import app

client = TestClient(app)

print("health:", client.get("/health").json())

r = client.post(
    "/webhook",
    data={"From": "whatsapp:+919999999999", "Body": "मैं हातोद से हूँ, 20 क्विंटल सोयाबीन है"},
    headers={"Content-Type": "application/x-www-form-urlencoded"},
)
print("status:", r.status_code)
print("content-type:", r.headers.get("content-type"))
print("body:", r.text[:400])

r2 = client.post("/webhook", data={"From": "whatsapp:+919999999999", "Body": ""})
print("\nempty body status:", r2.status_code)
print("body:", r2.text[:200])

r3 = client.post(
    "/webhook",
    data={"From": "whatsapp:+919999999999", "Body": "नमस्ते"},
)
print("\ngreeting status:", r3.status_code)
print("body:", r3.text[:300])
