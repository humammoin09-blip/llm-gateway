import time
import httpx
from fastapi import FastAPI, HTTPException, Depends, Header
from app.schemas import ChatRequest, ChatResponse, GatewayMeta
from app.guardrails.pii import redact_pii
from app.guardrails.injection import check_prompt_injection
from app.router import select_model
from app.providers import call_llm
from app.budget import verify_api_key_and_rate_limit
from app.audit import log_audit_event
from app.guardrails.semantic import check_semantic_injection
from fastapi.responses import FileResponse

app = FastAPI(title="LLM Guardrail & Routing Gateway", version="1.1.0")

@app.get("/health")
async def health():
    return {"status": "ok"}
@app.get("/", include_in_schema=False)
def playground():
    return FileResponse("app/static/index.html")

@app.post("/v1/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    api_key: str = Depends(verify_api_key_and_rate_limit),
    x_provider_key: str | None = Header(default=None, alias="X-Provider-Key"),
):
    start_time = time.perf_counter()

    # Step 1: Scrub PII
    safe_prompt, redacted_count = redact_pii(request.prompt)

    # Step 2: Block prompt injection attempts
    is_blocked, rule_name = check_prompt_injection(safe_prompt)
    if is_blocked:
        gateway_ms = (time.perf_counter() - start_time) * 1000
        log_audit_event(
            api_key=api_key,
            status="blocked_injection",
            pii_redacted_count=redacted_count,
            blocked_rule=rule_name,
            gateway_latency_ms=gateway_ms,
            total_latency_ms=gateway_ms,
        )
        raise HTTPException(
            status_code=400,
            detail=f"Request blocked by injection guardrail (rule: {rule_name})",
        )
        
        # Step 2.5: Layer-2 Semantic Guardrail
    is_sem_blocked, sem_rule = await check_semantic_injection(
        safe_prompt, api_key=x_provider_key
    )
    if is_sem_blocked:
        gateway_ms = (time.perf_counter() - start_time) * 1000
        log_audit_event(
            api_key=api_key,
            status="blocked_semantic_injection",
            pii_redacted_count=redacted_count,
            blocked_rule=sem_rule,
            gateway_latency_ms=gateway_ms,
            total_latency_ms=gateway_ms,
        )
        raise HTTPException(
            status_code=400,
            detail=f"Request blocked by Layer-2 semantic guardrail ({sem_rule}).",
        )


    # Step 3: Route to fast or strong model
    if request.provider and request.model:
        tier = "custom"
        model_name = request.model
    else:
        tier, model_name = select_model(safe_prompt, force_tier=request.force_tier)

    # Measure gateway overhead BEFORE calling the external LLM
    gateway_ms = (time.perf_counter() - start_time) * 1000

    # Step 4: Call provider
    try:
        llm_reply, estimated_cost = await call_llm(
            safe_prompt,
            model_name,
            provider=request.provider,
            api_key=x_provider_key,
        )
    except httpx.TimeoutException:
        total_ms = (time.perf_counter() - start_time) * 1000
        log_audit_event(
            api_key=api_key,
            status="provider_timeout",
            tier=tier,
            model_used=model_name,
            pii_redacted_count=redacted_count,
            gateway_latency_ms=gateway_ms,
            total_latency_ms=total_ms,
        )
        raise HTTPException(status_code=504, detail="Upstream LLM provider timed out")
    except httpx.HTTPStatusError as e:
        total_ms = (time.perf_counter() - start_time) * 1000
        log_audit_event(
            api_key=api_key,
            status=f"provider_error_{e.response.status_code}",
            tier=tier,
            model_used=model_name,
            pii_redacted_count=redacted_count,
            gateway_latency_ms=gateway_ms,
            total_latency_ms=total_ms,
        )
        raise HTTPException(status_code=502, detail=f"Provider error: {e.response.status_code}")
    except ValueError as e:
        raise HTTPException(status_code=500, detail=str(e))

    total_ms = (time.perf_counter() - start_time) * 1000

    # Step 5: Emit structured audit log (zero raw PII)
    log_audit_event(
        api_key=api_key,
        status="success",
        tier=tier,
        model_used=model_name,
        pii_redacted_count=redacted_count,
        estimated_cost_usd=estimated_cost,
        gateway_latency_ms=gateway_ms,
        total_latency_ms=total_ms,
    )

    return ChatResponse(
        response=llm_reply,
        meta=GatewayMeta(
            model_used=model_name,
            tier=tier,
            pii_redacted_count=redacted_count,
            estimated_cost_usd=estimated_cost,
            gateway_latency_ms=round(gateway_ms, 3),
            total_latency_ms=round(total_ms, 3),
        ),
    )