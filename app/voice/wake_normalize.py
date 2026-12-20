from __future__ import annotations

import re

_WAKE_GREETINGS = ("hey", "hay", "hi", "eh")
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
    r"know\s+no",
    r"no\s+know",
    r"nuh\s+no",
)
_WAKE_GREETING_PATTERN = "|".join(_WAKE_GREETINGS)
_WAKE_NAME_PATTERN = "|".join(_WAKE_NAME_ALIASES)
_WAKE_WORD_RE = re.compile(
    rf"\b(?:{_WAKE_GREETING_PATTERN})\s*,?\s*(?:{_WAKE_NAME_PATTERN})\b",
    re.IGNORECASE,
)
_WAKE_NAME_ONLY_RE = re.compile(rf"^(?:{_WAKE_NAME_PATTERN})$", re.IGNORECASE)
_WAKE_NAME_PREFIX_RE = re.compile(rf"^(?:{_WAKE_NAME_PATTERN})\b", re.IGNORECASE)

_WAKE_COMMAND_HINT = re.compile(
    r"\b(light|lamp|room|turn|timer|brightness|warmth|dim|brighter|cooler|percent|stopwatch|weather|on|off)\b",
    re.IGNORECASE,
)

_WAKE_PHONETIC_EXACT: dict[str, str] = {
    "i dunno": "hey nano",
    "i dun no": "hey nano",
    "i donno": "hey nano",
    "i done no": "hey nano",
    "a dunno": "hey nano",
    "i don't know": "hey nano",
    "i dont know": "hey nano",
    "i know": "hey nano",
    "i no": "hey nano",
    "i now": "hey nano",
    "a know": "hey nano",
    "he know": "hey nano",
    "hi know": "hey nano",
    "you know": "hey nano",
    "no no": "hey nano",
    "no know": "hey nano",
    "know know": "hey nano",
    "know no": "hey nano",
    "na no": "hey nano",
    "nah no": "hey nano",
    "nay no": "hey nano",
    "nono": "hey nano",
    "a nano": "hey nano",
    "eh nano": "hey nano",
    "hay nano": "hey nano",
    "anno": "hey nano",
    "eight nano": "hey nano",
    "ate nano": "hey nano",
    "a nana": "hey nano",
    "hey nino": "hey nano",
    "hey neno": "hey nano",
    "hey nono": "hey nano",
    "hey no no": "hey nano",
    "hey nana": "hey nano",
    "hate nano": "hey nano",
}


def _apply_wake_phonetic_exact(normalized: str) -> str | None:
    if normalized in _WAKE_PHONETIC_EXACT:
        return _WAKE_PHONETIC_EXACT[normalized]
    if re.fullmatch(r"hey\s+no\s+no", normalized):
        return "hey nano"
    if re.fullmatch(r"(?:hey|hay|hi|he|eh|a|ate|eight)\s+nano", normalized):
        return "hey nano"
    if re.fullmatch(r"(?:i|a|hi|he|eh)\s+(?:know|no|now|dunno|donno|dun\s+no)", normalized):
        return "hey nano"
    return None


def _map_wake_phonetic_suffixes(normalized: str) -> str | None:
    words = normalized.split()
    if not words:
        return None
    max_suffix = min(5, len(words))
    for size in range(max_suffix, 0, -1):
        suffix = " ".join(words[-size:])
        if len(suffix.split()) > 5 or _WAKE_COMMAND_HINT.search(suffix):
            continue
        mapped = _apply_wake_phonetic_exact(suffix)
        if mapped:
            return mapped
    return None


def normalize_wake_only_utterance(text: str, *, armed: bool = False) -> str:
    if armed:
        return " ".join(str(text or "").strip().split())
    normalized = " ".join(str(text or "").strip().lower().split())
    if not normalized:
        return ""
    normalized = re.sub(r"[,.!?;:]+", " ", normalized)
    normalized = re.sub(r"[\u2018\u2019]", "'", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    if len(normalized.split()) > 5 or _WAKE_COMMAND_HINT.search(normalized):
        return _map_wake_phonetic_suffixes(normalized) or normalized
    mapped = _apply_wake_phonetic_exact(normalized)
    if mapped:
        return mapped
    return _map_wake_phonetic_suffixes(normalized) or normalized


def normalize_wake_transcript(text: str) -> str:
    """Mirror browser normalizeWakeTranscriptText for Pi-side wake fallback."""
    normalized = normalize_wake_only_utterance(text)
    if not normalized:
        return ""
    normalized = re.sub(r"[,.!?;:]+", " ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    normalized = re.sub(
        r"\b(?:he|the)\s+(?:no|nano|nana|nanno|nanna)\b",
        "hey nano",
        normalized,
    )
    normalized = re.sub(r"\b(?:hey|hay|hi|he|eh)\s+no\b", "hey nano", normalized)
    normalized = re.sub(r"\b(?:hey|hay|hi)\s+no\s+no\b", "hey nano", normalized)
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


def normalize_short_transcript_for_wake(text: str) -> str:
    """Apply wake normalization only for short STT lines (Android wake clips)."""
    stripped = " ".join(str(text or "").split())
    if not stripped or len(stripped.split()) > 5 or _WAKE_COMMAND_HINT.search(stripped):
        return stripped
    return normalize_wake_transcript(stripped)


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
