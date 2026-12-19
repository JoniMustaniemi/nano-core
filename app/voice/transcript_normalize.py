from __future__ import annotations

import re

_HOME_COMMAND_HINT = re.compile(
    r"\b(?:"
    r"brightness|warmth|dim|brighter|cooler|coolness|warmer|cool|warm|tone|"
    r"on|off|percent|light|lamp|room|ceiling|worm|worth|walmarts?|warmmer|wormer|warners?|watermels?|"
    r"farmers?|formers?|burma|baltimore|larimer|coalers?|coulers?|"
    r"\d{1,3}"
    r")\b",
    re.IGNORECASE,
)

_WARMTH_STT_FIXES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bwwarmth\b"), "warmth"),
    (re.compile(r"\bworm\s+(\d{1,3})"), r"warmth \1"),
    (re.compile(r"\bworth\s+(\d{1,3})"), r"warmth \1"),
    (re.compile(r"\bwalmarts?\b"), "warmer"),
    (re.compile(r"\bwal\s*marts?\b"), "warmer"),
    (re.compile(r"\bwarmmers?\b"), "warmer"),
    (re.compile(r"\bwormers?\b"), "warmer"),
    (re.compile(r"\bwar\s+mers?\b"), "warmer"),
    (re.compile(r"\bwarm\s+ers?\b"), "warmer"),
    (re.compile(r"\bwarners?\b"), "warmer"),
    (re.compile(r"\bwatermels?\b"), "warmer"),
    (re.compile(r"\bfarmers?\b"), "warmer"),
    (re.compile(r"\bformers?\b"), "warmer"),
    (re.compile(r"\bburma\b"), "warmer"),
    (re.compile(r"\bbaltimore\b"), "warmer"),
    (re.compile(r"\blarimer\b"), "warmer"),
    (re.compile(r"\bcoalers?\b"), "cooler"),
    (re.compile(r"\bcoulers?\b"), "cooler"),
    (re.compile(r"\bcool\s+ers?\b"), "cooler"),
)


def apply_warmth_direction_stt_fixes(text: str) -> str:
    """Rewrite common mis-hearings of warmer/cooler/warmth levels."""
    lowered = " ".join(text.lower().split())
    if not lowered:
        return lowered
    for pattern, replacement in _WARMTH_STT_FIXES:
        lowered = pattern.sub(replacement, lowered)
    return lowered


_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(r"\bsatellite\s+(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?light\b"),
        "set the room light",
    ),
    (
        re.compile(r"\bsatellite\s+(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?lamp\b"),
        "set the room lamp",
    ),
    (re.compile(r"\bset\s+lite\b"), "set light"),
    (re.compile(r"\bsat\s+light\b"), "set light"),
    (re.compile(r"\bsatellite\b"), "set light"),
)


def _looks_like_home_light_command(message: str) -> bool:
    """Return whether STT text plausibly targets lights (avoids 'satellites in space')."""
    lowered = " ".join(message.lower().split())
    if not lowered:
        return False
    if _HOME_COMMAND_HINT.search(lowered):
        return True
    if re.search(r"\b(?:turn|lights?)\s+(?:on|off)\b", lowered):
        return True
    if re.search(r"\blights?\s+(?:on|off)\b", lowered):
        return True
    return False


def normalize_voice_command(transcript: str) -> str:
    """
    Apply domain-specific fixes for common Vosk mis-hearings on light commands.

    Only runs when the utterance looks like a home/light command.
    """
    cleaned = " ".join(transcript.split())
    if not cleaned:
        return cleaned
    if not _looks_like_home_light_command(cleaned):
        return cleaned

    normalized = apply_warmth_direction_stt_fixes(cleaned)
    for pattern, replacement in _REPLACEMENTS:
        normalized = pattern.sub(replacement, normalized)
    return normalized
