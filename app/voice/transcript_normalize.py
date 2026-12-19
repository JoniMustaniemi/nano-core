from __future__ import annotations

import re

_HOME_COMMAND_HINT = re.compile(
    r"\b(?:"
    r"brightness|warmth|dim|brighter|cooler|coolness|warmer|cool|warm|tone|"
    r"on|off|percent|light|lamp|room|ceiling|worm|worth|"
    r"\d"
    r")\b",
    re.IGNORECASE,
)

_WARMTH_STT_FIXES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bwwarmth\b"), "warmth"),
    (re.compile(r"\bworm\s+(\d{1,3})"), r"warmth \1"),
    (re.compile(r"\bworth\s+(\d{1,3})"), r"warmth \1"),
)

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

    lowered = cleaned.lower()
    normalized = lowered
    for pattern, replacement in _WARMTH_STT_FIXES:
        normalized = pattern.sub(replacement, normalized)
    for pattern, replacement in _REPLACEMENTS:
        normalized = pattern.sub(replacement, normalized)
    return normalized
