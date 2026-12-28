import re
from typing import Tuple

# Compiled regex patterns for speed (runs in microseconds)
PII_PATTERNS = {
    "EMAIL": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    "PHONE": re.compile(r"\b(?:\+?\d{1,3}[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}|\d{10})\b"),
    "CREDIT_CARD": re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}\b"),
    "API_KEY": re.compile(r"\b(?:sk-|gsk_|AIza)[A-Za-z0-9_-]{16,}\b"),
}

def redact_pii(text: str) -> Tuple[str, int]:
    """
    Scans text for common PII/secrets and replaces them with placeholders.
    Returns: (cleaned_text, total_redacted_count)
    """
    cleaned_text = text
    total_redacted = 0

    for label, pattern in PII_PATTERNS.items():
        cleaned_text, count = pattern.subn(f"[REDACTED_{label}]", cleaned_text)
        total_redacted += count

    return cleaned_text, total_redacted