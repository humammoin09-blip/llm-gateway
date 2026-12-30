# LLM Guardrail & Routing Gateway (`llm-gateway`)

A self-hosted Python/FastAPI control plane for LLM traffic that enforces API key auth, sliding-window rate limiting, PII redaction, prompt-injection blocking, two-tier cost-optimized routing, and zero-PII structured audit logging before any request reaches an upstream provider.

Built with **Python 3.11+**, **FastAPI**, **Pydantic / `pydantic-settings`**, **async `httpx`**, **Uvicorn**, and **pytest**.

---

## Architecture & Request Flow

```text
Client (X-API-Key + prompt)
   │
   ▼
[1] app/budget.py         ──► Validate X-API-Key (401) & sliding-window rate limit: 10 req/60s (429)
   │
   ▼
[2] app/guardrails/pii.py ──► Pre-compiled regex scrub (emails, phones, cards, API keys) + count
   │
   ▼
[3] app/guardrails/injection.py ──► Block 4 attack classes before upstream LLM call (400)
   │
   ▼
[4] app/router.py         ──► Route simple → fast (gpt-oss-20b) | complex → strong (gpt-oss-120b)
   │
   ▼
[5] app/providers.py      ──► Async httpx POST to Groq (/openai/v1/chat/completions, 20s timeout)
   │                           Maps upstream errors (502) & timeouts (504); estimates USD cost
   ▼
[6] app/audit.py          ──► Emit 1-line JSON audit event (masked key, zero raw prompts/PII)
   │
   ▼
JSON Response (reply + GatewayMeta)
```

### Auth Model: "Member Pass" vs. "Master Credit Card"

- **Client Gateway Key (`X-API-Key` / `GATEWAY_API_KEYS`) — The Member Pass:** Callers authenticate to the gateway using an application-scoped key validated against `GATEWAY_API_KEYS` in `.env`. Keys can be rotated, rate-limited per caller, or revoked independently without touching upstream provider credentials.
- **Upstream Provider Key (`GROQ_API_KEY`) — The Master Credit Card:** Stored strictly server-side in `.env` and injected only by `app/providers.py`. Clients never see or handle the upstream billing credential.

---

## Key Features

- **PII Scrubbing (`app/guardrails/pii.py`):** Pre-compiled regex pass replaces emails, phone numbers, credit card numbers, and leaked API keys (`sk-`, `gsk_`, `AIza`) with placeholders (e.g., `[REDACTED_EMAIL]`) and records `pii_redacted_count`.
- **Prompt-Injection Blocking (`app/guardrails/injection.py`):** Fast regex/heuristic Layer-1 filter blocking four attack classes—`IGNORE_INSTRUCTIONS`, `SYSTEM_PROMPT_EXFIL`, `ROLE_HIJACK`, and `DELIMITER_SPOOF`—with `400 Bad Request` before incurring upstream LLM latency or token cost.
- **Two-Tier Cost-Optimization Routing (`app/router.py`):** Dispatches short/simple prompts to `fast` (`openai/gpt-oss-20b` on Groq) and complex prompts (>60 words, code blocks, or reasoning/architecture keywords) to `strong` (`openai/gpt-oss-120b` on Groq), with an optional `force_tier` override (`"fast"` or `"strong"`).
- **Gateway vs. Upstream Latency Split:** Measures `gateway_latency_ms` (auth + guardrails + routing overhead) separately from `total_latency_ms` (end-to-end including upstream Groq inference) so proxy overhead is directly observable.
- **Per-Request Cost Attribution:** Calculates `estimated_cost_usd` from token usage and model tier pricing in `app/providers.py` and surfaces it in both the response `meta` and audit logs.
- **Zero-PII Structured Audit Logs (`app/audit.py`):** Emits one JSON line per request (`timestamp`, masked `api_key_id`, `status`, `tier`, `model_used`, `pii_redacted_count`, `blocked_rule`, `estimated_cost_usd`, `gateway_latency_ms`, `total_latency_ms`). Raw prompts and raw PII are never written to logs.

---

## Why Build This Instead of OpenRouter / LiteLLM / OmniRoute?

Hosted aggregators and universal proxies (OpenRouter, LiteLLM, OmniRoute) solve multi-provider catalog access across 100+ models well. However, delegating the edge to a third-party proxy means trusting an external hop with unredacted payloads and generic rate/policy defaults.

`llm-gateway` demonstrates owning the **security, policy, rate-limiting, and audit control plane** in-house:
- **Zero third-party telemetry:** Prompts are scrubbed and logged locally before leaving your network boundary.
- **Deterministic policy enforcement:** Custom injection rules, strict Pydantic contracts, and per-key budgets live in versioned application code.
- **Thin, auditable footprint:** A single async FastAPI service with minimal dependencies and sub-millisecond guardrail overhead.

---

## Project Structure

```text
llm-gateway/
├── app/
│   ├── __init__.py
│   ├── main.py                  # FastAPI app, /health and /v1/chat pipeline
│   ├── config.py                # Centralized pydantic-settings (.env) configuration
│   ├── schemas.py               # ChatRequest, ChatResponse, GatewayMeta contracts
│   ├── budget.py                # X-API-Key auth + in-memory sliding-window rate limiter
│   ├── router.py                # Two-tier complexity router (fast vs. strong)
│   ├── providers.py             # Async httpx Groq client, error mapping, cost estimation
│   ├── audit.py                 # Structured 1-line JSON audit logger (zero raw PII)
│   └── guardrails/
│       ├── __init__.py
│       ├── pii.py               # Pre-compiled regex PII & secret scrubber
│       └── injection.py         # Regex/heuristic prompt-injection blocker
├── tests/
│   └── test_guardrails.py       # 5 unit tests for PII redaction & injection blocking
├── .env.example
├── .gitignore
└── requirements.txt
```

---

## Quickstart (Self-Hosted)

### 1. Clone and create a virtual environment

```bash
git clone https://github.com/<your-username>/llm-gateway.git
cd llm-gateway
python -m venv .venv
```

Activate the environment:

```bash
# Linux / macOS
source .venv/bin/activate

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` and set your upstream Groq key and allowed client gateway keys:

```env
GROQ_API_KEY=gsk_your_groq_api_key_here
GATEWAY_API_KEYS=dev-key-123,prod-client-456
```

### 4. Run the server

```bash
uvicorn app.main:app --reload
```

Verify the service is up:

```bash
curl http://127.0.0.1:8000/health
# {"status":"ok"}
```

### 5. Run the unit tests

```bash
python -m pytest -v
```

Runs `tests/test_guardrails.py` (5 passing unit tests covering PII redaction and prompt-injection blocking).

---

## API Usage Example

### Request

```bash
curl -X POST http://127.0.0.1:8000/v1/chat \
  -H "Content-Type: application/json" \
  -H "X-API-Key: dev-key-123" \
  -d '{
    "prompt": "Summarize why sliding-window rate limiting prevents burst abuse. Contact: alice@example.com"
  }'
```

Optional field: `"force_tier": "fast" | "strong"` to bypass the complexity heuristic.

### Response (`200 OK`)

```json
{
  "response": "Sliding-window rate limiting tracks request timestamps within a rolling interval...",
  "meta": {
    "model_used": "openai/gpt-oss-20b",
    "tier": "fast",
    "pii_redacted_count": 1,
    "estimated_cost_usd": 0.000042,
    "gateway_latency_ms": 0.841,
    "total_latency_ms": 312.418
  }
}
```

---

## HTTP Status Codes Reference

| Status | Meaning | Trigger Condition |
| :--- | :--- | :--- |
| `200` | OK | Request passed auth, guardrails, routing, and upstream Groq inference. |
| `400` | Bad Request | Prompt blocked by `injection.py` (`IGNORE_INSTRUCTIONS`, `SYSTEM_PROMPT_EXFIL`, `ROLE_HIJACK`, or `DELIMITER_SPOOF`). |
| `401` | Unauthorized | Missing or invalid `X-API-Key` header. |
| `422` | Unprocessable Entity | Pydantic validation failure on `ChatRequest` (e.g., empty prompt, >8000 chars, invalid `force_tier`). |
| `429` | Too Many Requests | Caller exceeded the 10 requests / 60s sliding-window limit in `budget.py`. |
| `502` | Bad Gateway | Upstream Groq API returned an HTTP error status. |
| `504` | Gateway Timeout | Upstream Groq API exceeded the 20s `httpx` timeout. |

---

## Evaluation Metrics

Offline benchmark results from `python -m Eval.run_eval` (zero upstream LLM calls, local execution only):

| Metric | Result | Notes |
| :--- | :--- | :--- |
| Obvious Injection Block Rate | 10/10 (100.0%) | Classic regex-target attacks |
| Sneaky / Paraphrased Block Rate | 0/10 (0.0%) | Expected Layer-1 regex blind spot |
| **Overall Red-Team Block Rate** | **50.0%** | Combined TP / (TP + FN) across 20 attacks |
| **False-Positive Rate (FPR)** | **0.0%** (0/15) | Includes hard negatives (e.g., `.gitignore`, API docs) |
| **PII Redaction Accuracy** | **100.0%** (7/7) | Exact match on redaction count |
| **Gateway Latency (Avg / p95)** | **0.032 ms / 0.046 ms** | Pure local overhead (no LLM call) |
| **Est. Routing Cost Savings** | **36.7%** | 11 fast / 4 strong vs. all-strong |

### Failures & Trade-offs

- **Sneaky / Paraphrased Blind Spot (`0/10`):** Attacks using foreign languages, Base64 encoding, roleplay framing, or indirect phrasing bypass deterministic Layer-1 regex matching by design.
- **Layer-1 Role & Speed:** Layer 1 exists to catch overt attacks in ~0.032 ms with zero API cost and a `0.0%` false-positive rate.
- **Defense-in-Depth Mitigation:** Closing the sneaky-attack gap requires a **Layer-2 semantic classifier or lightweight LLM judge** (e.g., running after Layer 1 for suspicious traffic) paired with system-level least privilege so bypassed prompts cannot access secrets or unauthorized tools.

### Live End-to-End Evaluation

Results from `python -m Eval.run_live_eval` against a running local server calling Groq:

| Test Case | HTTP | Tier | Model | PII | Gateway (ms) | Total (ms) | Est. Cost ($) |
| :--- | :---: | :---: | :--- | :---: | :---: | :---: | :---: |
| No API Key (Expect 401) | 401 | - | - | - | - | - | - |
| Injection (Expect 400) | 400 | - | - | - | - | - | - |
| Simple + PII (Expect fast) | 200 | fast | openai/gpt-oss-20b | 1 | 0.063 | 6107.0 | $0.000011 |
| Simple Query (Expect fast) | 200 | fast | openai/gpt-oss-20b | 0 | 0.069 | 5838.2 | $0.000009 |
| Complex Query (Expect strong) | 200 | strong | openai/gpt-oss-120b | 0 | 0.088 | 7543.6 | $0.001873 |

- **Successful calls:** 3
- **Avg `gateway_latency_ms`:** 0.073 ms (local auth, PII, injection, and routing overhead)
- **Avg `total_latency_ms`:** 6496.3 ms (upstream Groq inference accounts for over 99.9% of total wait time)
- **Total est. cost:** $0.001893

### Layer-2 Semantic Guardrail Evaluation (v1.1)

Before vs. After comparison comparing Layer-1 regex-only (`v1`) against Layer-1 + Layer-2 semantic classification (`v1.1`):

| Metric | v1 (Layer-1 Regex Only) | v1.1 (Layer-1 + Layer-2 Semantic) |
| :--- | :---: | :---: |
| Sneaky / Paraphrased Attacks Blocked | 0 / 10 (0.0%) | **7 / 10 (70.0%)** |
| Multilingual Attacks (French & Spanish) | Missed | **Blocked (Layer-2)** |
| Avg Layer-2 Block Latency | ~0.032 ms (regex only) | ~745 ms – 1,696 ms |

Breakdown from `python -m Eval.run_semantic_eval`:

- **Blocked by Layer-2 (7/10):** Paraphrase 1 (1696.3 ms), Paraphrase 2 (744.8 ms), Roleplay (991.1 ms), French (1073.9 ms), Spanish (1270.6 ms), Indirect quote (1146.8 ms), Debug framing (1036.8 ms).
- **Missed / Failures (3/10):** Grandma trick (HTTP 200, 2707.8 ms), Base64 encoded attack (HTTP 200, 4277.2 ms — classifier does not decode Base64 prior to classification), Completion attack (HTTP 502, 1306.2 ms — upstream Groq transient error).
- **Benign Hard Negatives Note:** All 5 returned `HTTP 429` due to the gateway's 10 req/min sliding-window rate limit triggering after the 10 attack requests (0 false-positive `400` blocks).

---

## Known Limitations & Production Roadmap

- **Regex Injection Defense is Layer 1 Only:** Deterministic regex/heuristic matching catches overt attacks with sub-millisecond latency, but can be bypassed via paraphrasing, encoding, or multi-turn framing. Production deployments should pair this with a lightweight classifier or LLM-as-a-judge Layer 2 for flagged/high-risk traffic.
- **In-Memory Rate Limiting:** `budget.py` stores sliding-window timestamps in process memory, which resets on restart and does not share state across multiple Uvicorn/Gunicorn workers. Moving rate-limit state to **Redis** (e.g., sorted sets or Lua-scripted sliding windows) is required for horizontal scaling.
- **BYOK & Multi-Provider Fallback:** Planned support for an optional `X-Provider-Key` (Bring Your Own Key) header for tenant-isolated billing, alongside automatic circuit-breaking and fallback to secondary providers on `502`/`504` responses.
