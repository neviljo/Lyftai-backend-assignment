from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response

# Define Metrics
# http_requests_total{path="/webhook",status="200"}
HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["path", "status"]
)

# webhook_requests_total{result="created"}
WEBHOOK_REQUESTS = Counter(
    "webhook_requests_total",
    "Webhook processing outcomes",
    ["result"]
)

# request_latency_ms
REQUEST_LATENCY = Histogram(
    "request_latency_ms",
    "Request latency in milliseconds",
    buckets=[100, 500, float("inf")]
)

def metrics_endpoint():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
