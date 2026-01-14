import hashlib
import hmac
import time
import uuid
from typing import Optional, List
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, HTTPException, Depends, Header, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc, text
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.logging_utils import setup_logging
from app.models import WebhookRequest, Message, MessageResponse, StatsResponse
from app.storage import init_db, get_db
from app.metrics import HTTP_REQUESTS_TOTAL, WEBHOOK_REQUESTS, REQUEST_LATENCY, metrics_endpoint

# Setup Logging
setup_logging(settings.LOG_LEVEL)
import logging
logger = logging.getLogger(__name__)

# Config Validation
if not settings.WEBHOOK_SECRET:
    logger.critical("WEBHOOK_SECRET is not set! Exiting.")
    # In a real app we might exit, but let's let health/ready handle it as per spec
    pass

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Initializing Database...")
    await init_db()
    yield
    # Shutdown

app = FastAPI(lifespan=lifespan)

# --- Middleware ---

@app.middleware("http")
async def metrics_and_logging_middleware(request: Request, call_next):
    start_time = time.time()
    request_id = str(uuid.uuid4())
    
    # Add request_id to scope for access in endpoints if needed
    request.state.request_id = request_id

    response = await call_next(request)
    
    process_time = (time.time() - start_time) * 1000
    
    # Record Metrics
    # Normalize path (remove query params, maybe group generic ids if needed)
    path = request.url.path
    HTTP_REQUESTS_TOTAL.labels(path=path, status=response.status_code).inc()
    REQUEST_LATENCY.observe(process_time)
    
    # Structured Log
    log_data = {
        "request_id": request_id,
        "method": request.method,
        "path": path,
        "status": response.status_code,
        "latency_ms": round(process_time, 2)
    }
    
    # For webhook specific logs, we check if they were added to request state
    if hasattr(request.state, "webhook_log_extra"):
        log_data.update(request.state.webhook_log_extra)
        
    logger.info("Request processed", extra={"props": log_data})
    
    return response

# --- Endpoints ---

@app.get("/health/live")
async def health_live():
    return {"status": "ok"}

@app.get("/health/ready")
async def health_ready(db: AsyncSession = Depends(get_db)):
    if not settings.WEBHOOK_SECRET:
         raise HTTPException(status_code=503, detail="WEBHOOK_SECRET not set")
    try:
        # Check DB connection
        await db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status_code=503, detail="Database not ready")
    return {"status": "ready"}

@app.get("/metrics")
async def get_metrics():
    return metrics_endpoint()

async def verify_signature(request: Request, x_signature: Optional[str] = Header(None)):
    if not x_signature:
        # Per requirements: Return 401, Log error
        logger.error("Missing X-Signature header")
        raise HTTPException(status_code=401, detail="invalid signature")
    
    body_bytes = await request.body()
    
    computed_sig = hmac.new(
        key=settings.WEBHOOK_SECRET.encode(),
        msg=body_bytes,
        digestmod=hashlib.sha256
    ).hexdigest()
    
    if not hmac.compare_digest(computed_sig, x_signature):
        logger.error(f"Invalid signature. Expected: {computed_sig}, Got: {x_signature}")
        raise HTTPException(status_code=401, detail="invalid signature")
    return True

@app.post("/webhook")
async def webhook(
    request: Request,
    payload: WebhookRequest, # Pydantic validation 422
    db: AsyncSession = Depends(get_db),
    authorized: bool = Depends(verify_signature)
):
    # Initialize log extras
    request.state.webhook_log_extra = {
        "message_id": payload.message_id,
        "dup": False,
        "result": "unknown"
    }

    # Check for existing message
    stmt = select(Message).where(Message.message_id == payload.message_id)
    existing = await db.scalar(stmt)
    
    if existing:
        WEBHOOK_REQUESTS.labels(result="duplicate").inc()
        request.state.webhook_log_extra["dup"] = True
        request.state.webhook_log_extra["result"] = "duplicate"
        return {"status": "ok"}

    # Insert new message
    new_msg = Message(
        message_id=payload.message_id,
        from_msisdn=payload.from_,
        to_msisdn=payload.to,
        ts=payload.ts.replace(tzinfo=None), # SQLite naive storage usually easiest, or ensure UTC
        text=payload.text
    )
    db.add(new_msg)
    try:
        await db.commit()
        WEBHOOK_REQUESTS.labels(result="created").inc()
        request.state.webhook_log_extra["result"] = "created"
        return {"status": "ok"}
    except IntegrityError:
        # Race condition handled
        await db.rollback()
        WEBHOOK_REQUESTS.labels(result="duplicate").inc()
        request.state.webhook_log_extra["dup"] = True
        request.state.webhook_log_extra["result"] = "duplicate"
        return {"status": "ok"}
    except Exception as e:
        await db.rollback()
        logger.error(f"Error inserting message: {e}")
        raise HTTPException(status_code=500, detail="Internal Server Error")


@app.get("/messages", response_model=dict)
async def list_messages(
    limit: int = 50,
    offset: int = 0,
    from_: Optional[str] = None, # 'from' is reserved in Python
    since: Optional[str] = None,
    q: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    # Fix parameter alias mapping from query
    # FastAPI handles 'from' query param if we declare it, but 'from' is keyword.
    # We can use Request argument or alias. Let's strictly follow spec.
    # Actually, proper way in FastAPI for 'from' param:
    # from_param: str = Query(None, alias="from")
    pass

# Refine GET /messages signatures to handle 'from' alias correctly
from fastapi import Query

@app.get("/messages")
async def list_messages_impl(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    from_msisdn: Optional[str] = Query(None, alias="from"),
    since: Optional[str] = None,
    q: Optional[str] = None,
    db: AsyncSession = Depends(get_db)
):
    query = select(Message)
    
    # Filters
    if from_msisdn:
        query = query.where(Message.from_msisdn == from_msisdn)
    
    if since:
        # Parse ISO string
        try:
            from datetime import datetime
            dt = datetime.fromisoformat(since.replace('Z', '+00:00'))
            # Ensure naive if db is naive or aware matching
            # Our model stores unaware (as per simple sqlite usage usually), 
            # but incoming ISO has timezone. Let's make it naive UTC.
            dt_naive = dt.replace(tzinfo=None)
            query = query.where(Message.ts >= dt_naive)
        except ValueError:
            pass # Ignore invalid date or raise 422? Spec says 'If present...'. Let's fail gracefully or ignore.
                 # Let's assume valid ISO or strict validation? 422 is better for API.
    
    if q:
        query = query.where(Message.text.ilike(f"%{q}%"))

    # Count Total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query)

    # Order & Pagination
    # Spec: deterministic ordering: ORDER BY ts ASC, message_id ASC.
    query = query.order_by(Message.ts.asc(), Message.message_id.asc())
    query = query.limit(limit).offset(offset)
    
    result = await db.execute(query)
    messages = result.scalars().all()
    
    # Map to response shape
    data = [
        MessageResponse.model_validate(
            {
                "message_id": m.message_id,
                "from": m.from_msisdn,
                "to": m.to_msisdn,
                "ts": m.ts.isoformat() + "Z", # Adding Z manually for strict output requirements if naive
                "text": m.text
            }
        ) for m in messages
    ]

    return {
        "data": data,
        "total": total or 0,
        "limit": limit,
        "offset": offset
    }

@app.get("/stats", response_model=StatsResponse)
async def get_stats(db: AsyncSession = Depends(get_db)):
    # Total messages
    total = await db.scalar(select(func.count(Message.message_id))) or 0
    
    # Senders count (distinct from)
    senders_count = await db.scalar(select(func.count(func.distinct(Message.from_msisdn)))) or 0
    
    # First/Last message ts
    ts_stats = await db.execute(select(func.min(Message.ts), func.max(Message.ts)))
    first_ts, last_ts = ts_stats.one()
    
    # Messages per sender (top 10)
    top_senders_query = (
        select(Message.from_msisdn, func.count(Message.message_id).label("count"))
        .group_by(Message.from_msisdn)
        .order_by(desc("count"))
        .limit(10)
    )
    top_senders_res = await db.execute(top_senders_query)
    messages_per_sender = [
        {"from": row.from_msisdn, "count": row.count} 
        for row in top_senders_res
    ]
    
    return {
        "total_messages": total,
        "senders_count": senders_count,
        "messages_per_sender": messages_per_sender,
        "first_message_ts": first_ts,
        "last_message_ts": last_ts
    }
