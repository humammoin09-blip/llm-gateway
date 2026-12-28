import re
from typing import Tuple, Optional
from app.config import settings

# Keywords that usually signal a complex reasoning, coding, or design task
COMPLEX_KEYWORDS = re.compile(
    r"\b(architect|architecture|debug|refactor|compare|trade-?offs?|algorithm|optimize|analyze|sql|docker|kubernetes|system design|step[- ]by[- ]step)\b",
    re.IGNORECASE,
)

def select_model(prompt: str, force_tier: Optional[str] = None) -> Tuple[str, str]:
    """
    Decides whether to route a request to the 'fast' or 'strong' model tier.
    Returns: (tier, model_name)
    """
    if force_tier == "fast":
        return "fast", settings.fast_model
    if force_tier == "strong":
        return "strong", settings.strong_model

    # Simple complexity heuristic: long prompt OR technical/reasoning keywords -> strong tier
    word_count = len(prompt.split())
    has_code_block = "```" in prompt
    has_complex_keyword = bool(COMPLEX_KEYWORDS.search(prompt))

    if word_count > 60 or has_code_block or has_complex_keyword:
        return "strong", settings.strong_model

    return "fast", settings.fast_model