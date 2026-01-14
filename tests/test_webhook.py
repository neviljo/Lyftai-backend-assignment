import hmac
import hashlib
import json
import pytest

SECRET = "testsecret"

def sign_payload(payload: dict) -> str:
    body = json.dumps(payload, separators=(',', ':')).encode()
    return hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()

@pytest.mark.asyncio
async def test_webhook_missing_signature(client):
    payload = {
        "message_id": "m1",
        "from": "+1234567890",
        "to": "+0987654321",
        "ts": "2023-01-01T12:00:00Z",
        "text": "Hello"
    }
    response = await client.post("/webhook", json=payload)
    assert response.status_code == 401
    assert response.json() == {"detail": "invalid signature"}

@pytest.mark.asyncio
async def test_webhook_invalid_signature(client):
    payload = {"message_id": "m1", "from": "+1", "to": "+2", "ts": "2023-01-01T00:00:00Z"}
    response = await client.post(
        "/webhook", 
        json=payload, 
        headers={"X-Signature": "deadbeef"}
    )
    assert response.status_code == 401

@pytest.mark.asyncio
async def test_webhook_success(client):
    payload = {
        "message_id": "m1",
        "from": "+1234567890",
        "to": "+0987654321",
        "ts": "2023-01-01T12:00:00Z",
        "text": "Hello World"
    }
    sig = sign_payload(payload)
    response = await client.post(
        "/webhook", 
        content=json.dumps(payload, separators=(',', ':')), # Ensure validation matches raw body
        headers={"X-Signature": sig, "Content-Type": "application/json"}
    )
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}

@pytest.mark.asyncio
async def test_webhook_idempotency(client):
    payload = {
        "message_id": "m1",
        "from": "+1234567890",
        "to": "+0987654321",
        "ts": "2023-01-01T12:00:00Z",
        "text": "Once"
    }
    sig = sign_payload(payload)
    headers = {"X-Signature": sig, "Content-Type": "application/json"}
    content = json.dumps(payload, separators=(',', ':'))

    # First call
    resp1 = await client.post("/webhook", content=content, headers=headers)
    assert resp1.status_code == 200
    
    # Second call
    resp2 = await client.post("/webhook", content=content, headers=headers)
    assert resp2.status_code == 200

@pytest.mark.asyncio
async def test_webhook_invalid_payload(client):
    # Missing 'to'
    payload = {"message_id": "m1", "from": "+123", "ts": "2023-01-01T00:00:00Z"}
    sig = sign_payload(payload)
    response = await client.post(
        "/webhook",
        content=json.dumps(payload, separators=(',', ':')),
        headers={"X-Signature": sig, "Content-Type": "application/json"}
    )
    assert response.status_code == 422
