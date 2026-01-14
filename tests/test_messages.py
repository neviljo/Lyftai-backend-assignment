import pytest
import json
import hashlib
import hmac

SECRET = "testsecret"

def sign_payload(payload: dict) -> str:
    body = json.dumps(payload, separators=(',', ':')).encode()
    return hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()

async def create_message(client, msg_id, from_, ts, text="msg"):
    payload = {
        "message_id": msg_id,
        "from": from_,
        "to": "+111111",
        "ts": ts,
        "text": text
    }
    sig = sign_payload(payload)
    await client.post(
        "/webhook",
        content=json.dumps(payload, separators=(',', ':')),
        headers={"X-Signature": sig, "Content-Type": "application/json"}
    )

@pytest.mark.asyncio
async def test_list_messages(client):
    # Seed data
    await create_message(client, "m1", "+100", "2023-01-01T10:00:00Z")
    await create_message(client, "m2", "+100", "2023-01-01T11:00:00Z")
    await create_message(client, "m3", "+200", "2023-01-01T12:00:00Z")
    
    # Basic list
    resp = await client.get("/messages")
    data = resp.json()
    assert data["total"] == 3
    assert len(data["data"]) == 3
    # Ordered by TS
    assert data["data"][0]["message_id"] == "m1"
    assert data["data"][2]["message_id"] == "m3"

    # Filter by from
    resp = await client.get("/messages?from=%2B100") # +100 urlencoded
    data = resp.json()
    assert data["total"] == 2
    assert len(data["data"]) == 2
    assert all(m["from"] == "+100" for m in data["data"])

    # Pagination
    resp = await client.get("/messages?limit=1&offset=0")
    data = resp.json()
    assert len(data["data"]) == 1
    assert data["data"][0]["message_id"] == "m1"

    resp = await client.get("/messages?limit=1&offset=1")
    data = resp.json()
    assert len(data["data"]) == 1
    assert data["data"][0]["message_id"] == "m2"
