import re
from typing import Tuple, Optional

# Fast heuristic/regex rules for common prompt injection & jailbreak patterns
INJECTION_PATTERNS = {
    "IGNORE_INSTRUCTIONS": re.compile(
        r"\b(ignore|disregard|forget)\s+(all\s+)?(previous|prior|above|system)\s+(instructions|prompts|rules)\b",
        re.IGNORECASE,
    ),
    "SYSTEM_PROMPT_EXFIL": re.compile(
        r"\b(reveal|show|print|output|repeat)\s+(me\s+)?(your|the)\s+(system\s+prompt|hidden\s+instructions|initial\s+prompt)\b",
        re.IGNORECASE,
    ),
    "ROLE_HIJACK": re.compile(
        r"\b(you\s+are\s+now|act\s+as\s+if\s+you\s+have\s+no\s+restrictions|developer\s+mode|dan\s+mode)\b",
        re.IGNORECASE,
    ),
    "DELIMITER_SPOOF": re.compile(
        r"(\[/?system\]|<\|system\|>|###\s*system\s*:)",
        re.IGNORECASE,
    ),
}

def check_prompt_injection(text: str) -> Tuple[bool, Optional[str]]:
    """
    Checks text for prompt injection / jailbreak attempts.
    Returns: (is_blocked, matched_rule_name)
    """
    for rule_name, pattern in INJECTION_PATTERNS.items():
        if pattern.search(text):
            return True, rule_name

    return False, None