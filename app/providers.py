import httpx
from typing import Tuple
from app.config import settings

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

# Rough approximate cost per 1M tokens (input + output blended estimate for portfolio tracking)
APPROX_COST_PER_1K_TOKENS = {
    settings.fast_model: 0.00005,
    settings.strong_model: 0.00059,
}

async def call_groq(prompt: str, model: str) -> Tuple[str, float]:
    """
    Sends the cleaned prompt to Groq and returns (response_text, estimated_cost_usd).
    """
    if not settings.groq_api_key:
        raise ValueError("GROQ_API_KEY is missing in .env")

    headers = {
        "Authorization": f"Bearer {settings.groq_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
    }

    async with httpx.AsyncClient(timeout=20.0) as client:
        res = await client.post(GROQ_API_URL, headers=headers, json=payload)
        res.raise_for_status()
        data = res.json()

    reply = data["choices"][0]["message"]["content"]
    total_tokens = data.get("usage", {}).get("total_tokens", 0)
    rate = APPROX_COST_PER_1K_TOKENS.get(model, 0.0001)
    estimated_cost = (total_tokens / 1000) * rate

    return reply, round(estimated_cost, 6)