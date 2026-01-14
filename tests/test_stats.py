import pytest
import json
import hashlib
import hmac

SECRET = "testsecret"

def sign_payload(payload: dict) -> str:
    body = json.dumps(payload, separators=(',', ':')).encode()
    return hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()

async def create_message(client, msg_id, from_, ts):
    payload = {
        "message_id": msg_id,
        "from": from_,
        "to": "+111111",
        "ts": ts,
        "text": "stats"
    }
    sig = sign_payload(payload)
    await client.post(
        "/webhook",
        content=json.dumps(payload, separators=(',', ':')),
        headers={"X-Signature": sig, "Content-Type": "application/json"}
    )

@pytest.mark.asyncio
async def test_stats(client):
    # Seed
    await create_message(client, "m1", "+A", "2023-01-01T10:00:00Z")
    await create_message(client, "m2", "+A", "2023-01-01T11:00:00Z")
    await create_message(client, "m3", "+B", "2023-01-01T09:00:00Z")
    
    resp = await client.get("/stats")
    stats = resp.json()
    
    assert stats["total_messages"] == 3
    assert stats["senders_count"] == 2 # A and B
    
    model_counts = {item["from"]: item["count"] for item in stats["messages_per_sender"]}
    assert model_counts["+A"] == 2
    assert model_counts["+B"] == 1
    
    # Check max/min
    # Note: responses come back as ISO strings usually or dependent on model
    # Our DB model stores as naive datetime, test fixture uses memory sqlite.
    # The response logic in main.py returns what DB returns.
    # If storage is string-based ISO (common in simple sqlite) or datetime.
    # Let's check generic correctness
    assert stats["first_message_ts"].startswith("2023-01-01T09:00:00")
    assert stats["last_message_ts"].startswith("2023-01-01T11:00:00")
