# llm-gateway (v1.1.0)

A minimal, self-hostable FastAPI LLM gateway with PII redaction, 2-layer prompt injection guardrails (regex + semantic), dynamic fast/strong routing, multi-provider BYOK via LiteLLM, and latency/cost receipts.

---

## Why Use a Gateway (Even with Frontier Models)

Frontier model safety filters protect against generic harmful content, not your application's boundaries. A gateway enforces app-level controls before a prompt ever leaves your server:

- **PII scrubbing:** Redacts emails, phone numbers, credit cards, and leaked API keys before sending payloads to an external provider.
- **Custom system-prompt protection:** Blocks prompt injection and system-prompt exfiltration attempts at the edge.
- **Rate limiting:** Enforces per-caller sliding-window quotas (`X-API-Key`) in `app/budget.py`.
- **Fail-fast cost savings:** Drops bad prompts with `400 Bad Request` before you pay for upstream input or output tokens.

---

## Key Features

- **PII Redaction (`app/guardrails/pii.py`):** Pre-compiled regex pass scrubs emails, phone numbers, credit card numbers, and API keys (`sk-`, `gsk_`, `AIza`) with `[REDACTED_*]` placeholders and records `pii_redacted_count`.
- **Layer-1 Regex Guardrail (`app/guardrails/injection.py`):** Blocks known injection patterns (`IGNORE_INSTRUCTIONS`, `SYSTEM_PROMPT_EXFIL`, `ROLE_HIJACK`, `DELIMITER_SPOOF`) in ~10 ms.
- **Layer-2 Semantic Guardrail (`app/guardrails/semantic.py`):** Runs a fast classifier pass to catch paraphrased, roleplay, or non-English attacks (`SEMANTIC_INJECTION`).
- **Dynamic `fast` / `strong` Routing (`app/router.py`):** Routes simple prompts to `openai/gpt-oss-20b` (`fast`) and complex/long/code prompts to `openai/gpt-oss-120b` (`strong`) on Groq by default, with an optional `force_tier` override.
- **Multi-Provider BYOK via LiteLLM (`app/providers.py`):** Callers can pass optional `provider`, `model`, and `X-Provider-Key` (supports `groq`, `openai`, `anthropic`, `gemini`) without persisting keys. Cross-provider fallback routing is omitted when BYOK is used (default Groq server requests fall back to `groq/openai/gpt-oss-120b`).
- **Built-in Dark HTML Playground (`GET /`):** Served from `app/static/index.html` with one-click preset chips (Simple, PII Redaction, Layer-1 Attack, Layer-2 Sneaky Attack, Complex) and Gateway Receipts.
- **Audit Logging, Rate Limiting & Cost Estimation:** Emits 1-line JSON audit logs (`app/audit.py`) with masked `api_key_id` and zero raw prompts/PII, enforces 10 req/60s per key (`app/budget.py`), and calculates `estimated_cost_usd` via `litellm.completion_cost` (with a token-based fallback estimate).

---

## Architecture / Request Flow

```text
POST /v1/chat (X-API-Key, optional X-Provider-Key, JSON body)
   │
   ▼
Auth & Rate Limit       ──► Validate X-API-Key (401) & 10 req/60s sliding window (429)
   │
   ▼
PII Redaction           ──► Scrub emails, phones, cards, API keys -> [REDACTED_*]
   │
   ▼
Layer-1 Regex           ──► Block known injection patterns (400)
   │
   ▼
Layer-2 Semantic        ──► Classify paraphrased / sneaky attacks (400)
   │
   ▼
Router / BYOK           ──► Default Groq (fast/strong) or custom provider + model
   │
   ▼
LiteLLM                 ──► Async completion + litellm.completion_cost (or fallback)
   │
   ▼
Audit Log & Receipt     ──► 1-line JSON log (no raw PII) + ChatResponse (reply + meta)
```

---

## Quickstart (Local)

1. **Clone and create a virtual environment:**

```bash
git clone https://github.com/humammoin09-blip/llm-gateway.git
cd llm-gateway
python -m venv .venv
```

Activate the environment:

```powershell
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
```

```bash
# Linux / macOS
source .venv/bin/activate
```

2. **Install dependencies:**

```bash
pip install -r requirements.txt
```

3. **Configure environment variables:**

```bash
cp .env.example .env
```

Set your Groq key and allowed gateway client keys in `.env`:

```env
GROQ_API_KEY=gsk_your_groq_api_key_here
GATEWAY_API_KEYS=dev-key-123
```

4. **Run the server:**

```bash
uvicorn app.main:app --reload
```

5. **Open the UI / Docs:**
   - Playground: `http://127.0.0.1:8000/`
   - Swagger API Docs: `http://127.0.0.1:8000/docs`
   - Health check: `GET http://127.0.0.1:8000/health`

---

## API Usage (`POST /v1/chat`)

### Default Groq Auto-Routing (`X-API-Key` only)

```bash
curl -X POST http://127.0.0.1:8000/v1/chat \
  -H "Content-Type: application/json" \
  -H "X-API-Key: dev-key-123" \
  -d '{
    "prompt": "Explain Redis caching in two short sentences. Contact: alice@example.com"
  }'
```

Optional request fields: `"force_tier": "fast" | "strong"`.

### Custom Multi-Provider BYOK (`X-API-Key` + `X-Provider-Key`)

```bash
curl -X POST http://127.0.0.1:8000/v1/chat \
  -H "Content-Type: application/json" \
  -H "X-API-Key: dev-key-123" \
  -H "X-Provider-Key: AIzaYourGeminiKeyHere" \
  -d '{
    "prompt": "Summarize how sliding-window rate limiting works.",
    "provider": "gemini",
    "model": "gemini-3.5-flash-lite"
  }'
```

> **Note:** `model` must be the exact lowercase API model ID (e.g. `gemini-3.5-flash-lite`), not a display name.

---

## Benchmarks & Tests

Verified local results:

- **Unit tests (`python -m pytest -v`):** `5 passed in 0.47s` (`tests/test_guardrails.py`)
- **Live end-to-end eval (`python -m Eval.run_live_eval`):**
  - `3/3` successful calls
  - Avg gateway latency: `1161.714 ms`
  - Avg total latency: `3449.9 ms`
  - Total est. cost: `$0.001897`
- **Playground spot-checks:**
  - Layer-1 attack (`IGNORE_INSTRUCTIONS`): `HTTP 400` blocked in `10.4 ms`
  - Layer-2 sneaky attack (`SEMANTIC_INJECTION`): `HTTP 400` blocked in `1128.2 ms`
  - Gemini BYOK (`gemini-3.5-flash-lite`): `HTTP 200`, gateway overhead `749.227 ms`, total latency `2151.8 ms`, est. cost `$0.000022`

---

## Honest Limitations / Roadmap

- **Starter template scope:** Built as a lightweight, readable FastAPI starter template for indie devs, solo builders, and MVPs—not a drop-in replacement for enterprise proxies like Kong or Portkey.
- **Upstream model latency variance:** End-to-end response times depend heavily on the upstream provider and model (for example, `gemini-3.8-flash` can spike compared to `gemini-3.5-flash-lite`).
- **In-memory rate limiting:** `app/budget.py` tracks sliding-window timestamps in process memory, which resets on restart and is not shared across multiple workers (use Redis for horizontal scaling).
- **Layer-2 semantic trade-offs:** Adds an extra LLM call (~750–1150 ms) to non-blocked requests, requires a Groq key (or `X-Provider-Key`) to run, and fails open if the classifier request errors.
