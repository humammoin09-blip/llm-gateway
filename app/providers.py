import litellm
from typing import Tuple
from app.config import settings

# Fallback ONLY to Groq if the caller uses default server settings
GROQ_FALLBACK_MODELS = [f"groq/{settings.strong_model}"]

# Approximate cost per 1K tokens used if LiteLLM doesn't have pricing for a custom model
APPROX_COST_PER_1K_TOKENS = {
    settings.fast_model: 0.00005,
    settings.strong_model: 0.00059,
}


def format_litellm_model(provider: str | None, model: str) -> str:
    """
    Formats the model string for LiteLLM as '<provider>/<model>'.
    Defaults to 'groq/' when no provider is supplied.
    """
    prov = (provider or "groq").strip().lower()
    if model.startswith(f"{prov}/"):
        return model
    return f"{prov}/{model}"


async def call_llm(
    prompt: str,
    model: str,
    provider: str | None = None,
    api_key: str | None = None,
) -> Tuple[str, float]:
    """
    Sends the cleaned prompt to any LiteLLM-supported provider.
    - Defaults to Groq using .env GROQ_API_KEY when provider/api_key are omitted.
    - Routes to any provider/model (openai, anthropic, gemini, groq, etc.) when provided.
    Returns (response_text, estimated_cost_usd).
    """
    prov = (provider or "groq").strip().lower()
    key_to_use = api_key or (settings.groq_api_key if prov == "groq" else None)

    if not key_to_use:
        raise ValueError(
            f"Missing API key for provider '{prov}'. Pass X-Provider-Key or set GROQ_API_KEY in .env."
        )

    litellm_model = format_litellm_model(prov, model)

    resp = await litellm.acompletion(
        model=litellm_model,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
        api_key=key_to_use,
        fallbacks=GROQ_FALLBACK_MODELS if (prov == "groq" and not api_key) else None,
        drop_params=True,
    )

    reply = resp.choices[0].message.content or ""

    try:
        cost = float(litellm.completion_cost(completion_response=resp))
    except Exception:
        # Fallback rough estimate if LiteLLM doesn't know this model's pricing
        usage = getattr(resp, "usage", None)
        total_tokens = getattr(usage, "total_tokens", 0) if usage else 0
        rate = APPROX_COST_PER_1K_TOKENS.get(model, 0.0002)
        cost = (total_tokens / 1000.0) * rate

    return reply, round(cost, 6)


# Backwards-compatible alias so existing imports don't break
call_groq = call_llm