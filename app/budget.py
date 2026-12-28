import time
from collections import defaultdict, deque
from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader
from app.config import settings

# Reads "X-API-Key" from request headers (and adds an Authorize button to Swagger UI!)
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

# Simple in-memory rate limit: 10 requests per 60 seconds per API key
MAX_REQUESTS_PER_WINDOW = 10
WINDOW_SECONDS = 60
_request_timestamps: dict[str, deque[float]] = defaultdict(deque)

def get_valid_keys() -> set[str]:
    return {k.strip() for k in settings.gateway_api_keys.split(",") if k.strip()}

def verify_api_key_and_rate_limit(api_key: str = Security(api_key_header)) -> str:
    """
    Validates X-API-Key and enforces a per-key sliding-window rate limit.
    Returns the validated API key for audit logging / cost attribution.
    """
    if not api_key or api_key not in get_valid_keys():
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key header")

    now = time.time()
    timestamps = _request_timestamps[api_key]

    # Remove timestamps older than the 60-second window
    while timestamps and now - timestamps[0] > WINDOW_SECONDS:
        timestamps.popleft()

    if len(timestamps) >= MAX_REQUESTS_PER_WINDOW:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded ({MAX_REQUESTS_PER_WINDOW} requests per {WINDOW_SECONDS}s)",
        )

    timestamps.append(now)
    return api_key