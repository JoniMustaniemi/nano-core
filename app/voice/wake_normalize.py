from __future__ import annotations

import re

_WAKE_GREETINGS = ("hey", "hay", "hi")
_WAKE_NAME_ALIASES = (
    "nano",
    "nanno",
    "nana",
    "nanna",
    "neno",
    "nono",
    r"nah\s+no",
    r"na\s+no",
    r"no\s+no",
    r"na\s+nah",
    r"nay\s+no",
)
_WAKE_GREETING_PATTERN = "|".join(_WAKE_GREETINGS)
_WAKE_NAME_PATTERN = "|".join(_WAKE_NAME_ALIASES)
_WAKE_WORD_RE = re.compile(
    rf"\b(?:{_WAKE_GREETING_PATTERN})\s*,?\s*(?:{_WAKE_NAME_PATTERN})\b",
    re.IGNORECASE,
)
_WAKE_NAME_ONLY_RE = re.compile(rf"^(?:{_WAKE_NAME_PATTERN})$", re.IGNORECASE)
_WAKE_NAME_PREFIX_RE = re.compile(rf"^(?:{_WAKE_NAME_PATTERN})\b", re.IGNORECASE)


def normalize_wake_transcript(text: str) -> str:
    """Mirror browser normalizeWakeTranscriptText for Pi-side wake fallback."""
    normalized = " ".join(str(text or "").strip().lower().split())
    if not normalized:
        return ""
    normalized = re.sub(r"[,.!?;:]+", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    normalized = re.sub(
        r"\b(?:he|the)\s+(?:no|nano|nana|nanno|nanna)\b",
        "hey nano",
        normalized,
    )
    normalized = re.sub(r"\b(?:hey|hay|hi|he)\s+no\b", "hey nano", normalized)
    normalized = re.sub(
        r"\b(hey|hay|hi)\s*(nano|nanno|nana|nanna)\b",
        "hey nano",
        normalized,
    )
    normalized = re.sub(
        r"\b(hey|hay|hi)(nano|nanno|nana|nanna)\b",
        r"hey \2",
        normalized,
    )
    return re.sub(r"\s+", " ", normalized).strip()


def detect_wake_phrase(text: str) -> bool:
    """Return whether normalized text contains a wake phrase (fallback validation)."""
    normalized = normalize_wake_transcript(text)
    if not normalized:
        return False
    if _WAKE_WORD_RE.search(normalized):
        return True
    if _WAKE_NAME_ONLY_RE.match(normalized):
        return True
    return bool(_WAKE_NAME_PREFIX_RE.match(normalized))
