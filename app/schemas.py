from pydantic import BaseModel, Field
from typing import Optional

class ChatRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=8000)
    force_tier: Optional[str] = Field(default=None, pattern="^(fast|strong)$")
    provider: str | None = None
    model: str | None = None

class GatewayMeta(BaseModel):
    model_used: str
    tier: str
    pii_redacted_count: int
    estimated_cost_usd: float
    gateway_latency_ms: float
    total_latency_ms: float

class ChatResponse(BaseModel):
    response: str
    meta: GatewayMeta