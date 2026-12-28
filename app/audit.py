import json
import logging
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger("llm_gateway_audit")
if not logger.handlers:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

def log_audit_event(
    *,
    api_key: str,
    status: str,
    tier: Optional[str] = None,
    model_used: Optional[str] = None,
    pii_redacted_count: int = 0,
    blocked_rule: Optional[str] = None,
    estimated_cost_usd: float = 0.0,
    gateway_latency_ms: float = 0.0,
    total_latency_ms: float = 0.0,
) -> None:
    """
    Emits a structured JSON audit log line with NO raw prompt or PII.
    """
    event = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "api_key_id": f"{api_key[:4]}***" if len(api_key) >= 4 else "***",
        "status": status,
        "tier": tier,
        "model_used": model_used,
        "pii_redacted_count": pii_redacted_count,
        "blocked_rule": blocked_rule,
        "estimated_cost_usd": estimated_cost_usd,
        "gateway_latency_ms": round(gateway_latency_ms, 3),
        "total_latency_ms": round(total_latency_ms, 3),
    }
    logger.info(json.dumps(event))