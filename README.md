# FastAPI Webhook Service

A production-ready FastAPI service for ingesting messages with HMAC validation, providing analytics, and metrics.

## Setup Used
VSCode + Agentic AI (Google Deepmind) + Manual Polish.

## How to Run

### Prerequisites
- Docker & Docker Compose
- Make (optional, for convenience)

### Commands
1. **Start the Service**:
   ```bash
   docker compose up -d --build
   # OR
   make up
   ```
   Service will be available at `http://localhost:8000`.

2. **Check Health**:
   ```bash
   curl http://localhost:8000/health/live
   curl http://localhost:8000/health/ready
   ```

3. **Run Tests**:
   ```bash
   docker compose run --rm api pytest
   # OR
   make test
   ```

4. **Shutdown**:
   ```bash
   docker compose down -v
   # OR
   make down
   ```

## Endpoints

### `POST /webhook`
Ingests messages.
- **Headers**:
    - `Content-Type: application/json`
    - `X-Signature`: HMAC-SHA256 hex digest of the raw request body.
- **Body**:
    ```json
    {
        "message_id": "m1",
        "from": "+1234567890",
        "to": "+0987654321",
        "ts": "2023-01-01T12:00:00Z",
        "text": "Hello"
    }
    ```

### `GET /messages`
List messages.
- **Query Params**: `limit`, `offset`, `from`, `since`, `q`.

### `GET /stats`
Get analytics (counts, top senders).

### `GET /metrics`
Prometheus metrics.

## Design Decisions

### HMAC Verification
Implemented using Python's `hmac` and `hashlib` libraries.
- The `X-Signature` header is compared against `hmac.new(secret, body_bytes, sha256).hexdigest()`.
- `hmac.compare_digest` is used to prevent timing attacks.
- Validation happens in a dependency `verify_signature` before the request is processed, ensuring invalid requests are rejected early (401).

### Pagination
- **Strategy**: Limit/Offset.
- **Contract**:
    - `limit`: defaults to 50, capped at 100.
    - `offset`: defaults to 0.
    - `total`: returned in response represents the total count matching the generic filters (ignoring limit/offset).
- **Ordering**: Deterministic `ORDER BY ts ASC, message_id ASC`.

### Stats & Analytics
- Implemented using SQL aggregation for efficiency on "reasonable for a few thousand rows".
- Metrics:
    - **Total Messages**: `COUNT(*)`
    - **Senders**: `COUNT(DISTINCT from_msisdn)`
    - **Top Senders**: `GROUP BY from_msisdn ORDER BY count DESC`
- Timestamps are calculated using `MIN(ts)` and `MAX(ts)`.

### Metrics (Prometheus)
Uses `prometheus-client`.
- `http_requests_total`: Counter by path/status.
- `webhook_requests_total`: Counter by result (created, duplicate, invalid_sig).
- `request_latency_ms`: Histogram.
 Exposed at `/metrics`.

### Logging
Structured JSON logging is implemented via a custom `logging.Formatter` to ensure every log line is valid JSON, including standard fields (`ts`, `level`, `request_id`, `latency`).
