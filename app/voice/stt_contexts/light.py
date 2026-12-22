from __future__ import annotations

import re

from app.voice.stt_contexts.registry import SttContext, register_stt_context

WARMTH_PARAM_VARIANTS = (
    r"worm|worth|womp|womth|wharmth|walmth|warmt|wharm|worf|wath|wwarmth|wouldn'?t"
)

_PRIORITY_BRIGHTNESS = re.compile(r"\bbrightness\b", re.IGNORECASE)
_PRIORITY_WARMTH = re.compile(
    rf"\bwarmth\b|"
    rf"\d{{1,3}}\s*%\s*(?:{WARMTH_PARAM_VARIANTS})\b|"
    r"\bwarm\s+th\b",
    re.IGNORECASE,
)
_PRIORITY_LIGHT = re.compile(r"\b(?:lighting|lights?|lamps?)\b", re.IGNORECASE)
_PRIORITY_TONE = re.compile(
    r"\b(?:"
    r"warmer|cooler|coolness|dim(?:mer)?|brighter|tone|"
    r"warmmers?|wormers?|walmarts?|warners?|watermels?|"
    r"farmers?|formers?|burma|baltimore|larimer|coalers?|coulers?"
    r")\b",
    re.IGNORECASE,
)

_ORPHAN_WARMTH_LEVEL = re.compile(
    rf"\b(?:{WARMTH_PARAM_VARIANTS})\s+(?:to\s+)?\d{{1,3}}\b",
    re.IGNORECASE,
)
_ORPHAN_WARMTH_SET_TO = re.compile(
    rf"\bset\s+(?:the\s+)?(?:{WARMTH_PARAM_VARIANTS})\s+to\s+\d{{1,3}}\b",
    re.IGNORECASE,
)
_ORPHAN_WARMTH_SPLIT = re.compile(r"\bwarm\s+th\s+(?:to\s+)?\d{1,3}\b", re.IGNORECASE)
_ORPHAN_DIRECTIONAL_LEVEL = re.compile(
    r"\b(?:"
    r"wal\s*marts?|warmmers?|wormers?|warners?|watermels?|"
    r"farmers?|formers?|burma|baltimore|larimer|coalers?|coulers?"
    r")\s+(?:to\s+)?\d{1,3}\b",
    re.IGNORECASE,
)

_DIRECTIONAL_STT_FIXES: tuple[tuple[re.Pattern[str], str], ...] = (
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

_WARMTH_PARAM_STT_FIXES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\b(?:wwarmth|womth|wharmth|walmth|warmt|wouldn'?t)\b"), "warmth"),
    (re.compile(r"\bwarm\s+th\b"), "warmth"),
    (
        re.compile(
            rf"\bset\s+(?:the\s+)?(?:{WARMTH_PARAM_VARIANTS})\s+to\s+(\d{{1,3}})\s*%?",
            re.IGNORECASE,
        ),
        r"set the warmth to \1",
    ),
    (
        re.compile(
            rf"\bbrightness\s+(?:{WARMTH_PARAM_VARIANTS})\s+(?:to\s+)?(\d{{1,3}})\s*%?",
            re.IGNORECASE,
        ),
        r"brightness warmth \1",
    ),
    (
        re.compile(
            rf"\b(?:{WARMTH_PARAM_VARIANTS})\s+(?:to\s+)?(\d{{1,3}})\s*%?",
            re.IGNORECASE,
        ),
        r"warmth \1",
    ),
    (
        re.compile(
            rf"\b(\d{{1,3}})\s*%\s*(?:{WARMTH_PARAM_VARIANTS})\b",
            re.IGNORECASE,
        ),
        r"\1% warmth",
    ),
)

_LIGHT_LEVEL_TAIL = (
    r"(?P<tail>(?:\s+(?:warmer|cooler|cool|warm|bright(?:er)?|dim(?:mer)?|darker|brighten))+)?"
)

_LIGHT_PHRASE_STT_FIXES: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            r"\blights?\s+warm\b(?!\s*(?:er|white))",
            re.IGNORECASE,
        ),
        "light warmer",
    ),
)

VOICE_COMMAND_REPLACEMENTS: tuple[tuple[re.Pattern[str], str], ...] = (
    (
        re.compile(
            rf"\bsatellite\s+(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?light\b{_LIGHT_LEVEL_TAIL}",
            re.IGNORECASE,
        ),
        r"set the room light\g<tail>",
    ),
    (
        re.compile(
            rf"\bsatellite\s+(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?lamp\b{_LIGHT_LEVEL_TAIL}",
            re.IGNORECASE,
        ),
        r"set the room lamp\g<tail>",
    ),
    (re.compile(r"\bset\s+lite\b"), "set light"),
    (re.compile(r"\bsat\s+light\b"), "set light"),
    (
        re.compile(
            r"\bsatellite\b(?!\s+(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?(?:light|lamp)\b)",
            re.IGNORECASE,
        ),
        "set light",
    ),
)


def _apply_fixes(text: str, fixes: tuple[tuple[re.Pattern[str], str], ...]) -> str:
    for pattern, replacement in fixes:
        text = pattern.sub(replacement, text)
    return text


def _apply_brightness_tier(text: str) -> str:
    return _apply_fixes(text, _WARMTH_PARAM_STT_FIXES)


def _apply_warmth_tier(text: str) -> str:
    return _apply_fixes(text, _WARMTH_PARAM_STT_FIXES)


def _apply_light_fixture_tier(text: str) -> str:
    return _apply_fixes(
        text,
        _DIRECTIONAL_STT_FIXES + _WARMTH_PARAM_STT_FIXES + _LIGHT_PHRASE_STT_FIXES,
    )


def _apply_tone_tier(text: str) -> str:
    return _apply_fixes(text, _DIRECTIONAL_STT_FIXES)


def apply_light_context_broad(text: str) -> str:
    return _apply_fixes(
        text,
        _DIRECTIONAL_STT_FIXES + _WARMTH_PARAM_STT_FIXES + _LIGHT_PHRASE_STT_FIXES,
    )


def light_context_matches_broad(prepared_lower: str) -> bool:
    if _PRIORITY_LIGHT.search(prepared_lower):
        return True
    if _ORPHAN_WARMTH_LEVEL.search(prepared_lower):
        return True
    if _ORPHAN_WARMTH_SET_TO.search(prepared_lower):
        return True
    if _ORPHAN_WARMTH_SPLIT.search(prepared_lower):
        return True
    if _ORPHAN_DIRECTIONAL_LEVEL.search(prepared_lower):
        return True
    if re.search(r"\b(?:room|ceiling)\b", prepared_lower) and _PRIORITY_LIGHT.search(
        prepared_lower
    ):
        return True
    if re.search(r"\b(?:satellite|set\s+lite|sat\s+light)\b", prepared_lower):
        return True
    if re.search(r"\b(?:turn|lights?)\s+(?:on|off)\b", prepared_lower):
        return True
    if re.search(r"\blights?\s+(?:on|off)\b", prepared_lower):
        return True
    if re.search(
        r"\b(?:talk|chat|discuss|speak|think)\s+about\s+"
        r"(?:lighting|(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?(?:lights?|lamps?))\b",
        prepared_lower,
    ):
        return True
    if re.search(
        r"\b(?:let'?s|lets|can we|could we)\s+(?:adjust|change|alter|discuss|talk about)\s+"
        r"(?:lighting|(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?(?:lights?|lamps?))\b",
        prepared_lower,
    ):
        return True
    return False


def utterance_has_light_domain_context(message: str) -> bool:
    """Whether the light STT context applies to this utterance."""
    from app.voice.stt_contexts.registry import utterance_matches_context

    return utterance_matches_context(message, "light")


def apply_light_voice_replacements(text: str) -> str:
    normalized = text
    for pattern, replacement in VOICE_COMMAND_REPLACEMENTS:
        normalized = pattern.sub(replacement, normalized)
    return normalized


LIGHT_CONTEXT = SttContext(
    name="light",
    priority_tiers=(
        (_PRIORITY_BRIGHTNESS, _apply_brightness_tier),
        (_PRIORITY_WARMTH, _apply_warmth_tier),
        (_PRIORITY_LIGHT, _apply_light_fixture_tier),
        (_PRIORITY_TONE, _apply_tone_tier),
    ),
    matches_broad=light_context_matches_broad,
    apply_broad=apply_light_context_broad,
)


def register_light_context() -> None:
    register_stt_context(LIGHT_CONTEXT)
