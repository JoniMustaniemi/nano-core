from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from app.common.spoken_numbers import replace_spoken_numbers
from app.home.light_catalog import (
    LightTargetAmbiguous,
    LightTargetResolved,
    resolve_light_target,
)
from app.voice.transcript_normalize import normalize_light_stt

if TYPE_CHECKING:
    from app.assistant.agent_router import RouteDecision

_ROOM_LIGHT_FIXTURE = r"(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?(?:light|lamp)s?"


_DIRECTIONAL_WARMTH_LEVEL = re.compile(
    r"\b(?:warm(?:er)?|cool(?:er)?)\b"
    r"(?:\s*(?:,|to|at|by))?"
    r"\s*"
    r"(\d{1,3})"
    r"\s*%?",
    re.IGNORECASE,
)

_WORD_WARMTH_NUMBERS = {
    "zero": 0,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
    "hundred": 100,
}

_WORD_DIRECTIONAL_WARMTH = re.compile(
    r"\b(?:warm(?:er)?|cool(?:er)?)\b"
    r"(?:\s*(?:,|to|at|by))?"
    r"\s*"
    r"(" + "|".join(sorted(_WORD_WARMTH_NUMBERS, key=len, reverse=True)) + r")"
    r"\b",
    re.IGNORECASE,
)


def _clamp_percent(value: object) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = int(value)
    elif isinstance(value, str) and value.strip().isdigit():
        number = int(value.strip())
    else:
        return None
    return max(0, min(100, number))


def parse_light_level_args(message: str) -> dict[str, int]:
    """
    Extract brightness and warmth percentages from a light level adjustment message.
    """
    lowered = replace_spoken_numbers(normalize_light_stt(message))
    args: dict[str, int] = {}

    directional_warmth = _DIRECTIONAL_WARMTH_LEVEL.search(lowered)
    if directional_warmth is not None:
        clamped = _clamp_percent(int(directional_warmth.group(1)))
        if clamped is not None:
            args["warmth"] = clamped

    if "warmth" not in args:
        word_directional = _WORD_DIRECTIONAL_WARMTH.search(lowered)
        if word_directional is not None:
            clamped = _clamp_percent(_WORD_WARMTH_NUMBERS.get(word_directional.group(1).lower()))
            if clamped is not None:
                args["warmth"] = clamped

    if "warmth" not in args:
        warmth_numeric_patterns = (
            r"\bwarmth\s+(?:to\s+)?(\d{1,3})\s*%?",
            r"\b(?:the\s+)?warm(?:th)?\s+to\s+(\d{1,3})\s*%?",
            r"\b(\d{1,3})\s*%\s*warmth\b",
            r"\bwarm(?:er)?\s+(?:to\s+)?(\d{1,3})\s*%?",
            r"\bcool(?:er)?\s+(?:to\s+)?(\d{1,3})\s*%?",
            r"\b(?:warm|cool)\s+(\d{1,3})\s*%?",
            r"\b(\d{1,3})\s*%\s*(?:warm|cool)\b",
            r"\btone\s+(?:to\s+)?(\d{1,3})\s*%?",
            r"\bwarm\s+white\s+(?:to\s+)?(\d{1,3})\s*%?",
        )
        for pattern in warmth_numeric_patterns:
            match = re.search(pattern, lowered)
            if match is not None:
                clamped = _clamp_percent(int(match.group(1)))
                if clamped is not None:
                    args["warmth"] = clamped
                break

    brightness_patterns = (
        r"\b(\d{1,3})\s*%\s*brightness\b",
        r"\bbrightness\s+(?:to\s+)?(\d{1,3})\s*%?",
        r"\bset\s+(?:the\s+)?brightness\s+to\s+(\d{1,3})\s*%?",
        r"\b(?:light|lamp)s?\s+to\s+(\d{1,3})\s*%",
        r"\blights?\s+to\s+(\d{1,3})\s*%",
        r"\bset\s+(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?(?:light|lamp)s?\s+to\s+(\d{1,3})\s*%",
    )
    for pattern in brightness_patterns:
        match = re.search(pattern, lowered)
        if match is not None:
            clamped = _clamp_percent(int(match.group(1)))
            if clamped is not None:
                args["brightness"] = clamped
            break

    if "brightness" not in args:
        if re.search(r"\bdim\s+(?:the\s+)?(?:(?:room|ceiling)\s+)?lights?\b", lowered):
            args["brightness"] = 25
        elif re.search(r"\b(?:increase|raise|brighten)\s+(?:the\s+)?brightness\b", lowered):
            args["brightness"] = 100

    if "warmth" not in args:
        lights_tone = re.search(
            r"\b(?:set|make|turn|adjust)?\s*(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?lights?\s+"
            r"(?:to\s+)?(?:a\s+)?(?:more\s+)?(warmer|warm(?:er)?|cooler|cool(?:er)?)\b",
            lowered,
        )
        if lights_tone is not None:
            args["warmth"] = 100 if lights_tone.group(1).lower().startswith("warm") else 0
        elif re.search(
            r"\b(?:warm|warmer)\s+(?:the\s+)?(?:(?:room|ceiling)\s+)?(?:light|lamp)s?\b",
            lowered,
        ):
            args["warmth"] = 100
        elif re.search(
            r"\b(?:cool|cooler)\s+(?:the\s+)?(?:(?:room|ceiling)\s+)?(?:light|lamp)s?\b",
            lowered,
        ):
            args["warmth"] = 0
        elif re.search(
            r"\bset\s+(?:the\s+)?light\s+(?:to\s+)?(?:a\s+)?(?:more\s+)?(warmer|warm(?:er)?|cooler|cool(?:er)?)\b",
            lowered,
        ):
            tone = re.search(
                r"\bset\s+(?:the\s+)?light\s+(?:to\s+)?(warmer|warm(?:er)?|cooler|cool(?:er)?)\b",
                lowered,
            )
            if tone is not None:
                args["warmth"] = 100 if tone.group(1).lower().startswith("warm") else 0
        elif re.search(
            r"\b(?:set|make)\s+(?:the\s+)?lights?\s+(?:to\s+)?(warmer|warm(?:er)?|cooler|cool(?:er)?)\b",
            lowered,
        ):
            tone = re.search(
                r"\b(?:set|make)\s+(?:the\s+)?lights?\s+(?:to\s+)?(warmer|warm(?:er)?|cooler|cool(?:er)?)\b",
                lowered,
            )
            if tone is not None:
                args["warmth"] = 100 if tone.group(1).lower().startswith("warm") else 0
        elif re.search(r"\bwarm(?:er)?\s+(?:white\s+)?(?:room\s+)?(?:light|lamp)s?\b", lowered):
            args["warmth"] = 100
        elif re.search(r"\bcool(?:er)?\s+(?:white\s+)?(?:room\s+)?(?:light|lamp)s?\b", lowered):
            args["warmth"] = 0
        elif re.search(r"^\s*(?:make it\s+)?(?:warmer|warm\s+white)\s*\.?$", lowered):
            args["warmth"] = 100
        elif re.search(r"^\s*(?:make it\s+)?(?:cooler|cool\s+white|coolness)\s*\.?$", lowered):
            args["warmth"] = 0
        elif (
            re.search(r"\bcool(?:er)?\b", lowered)
            and not _DIRECTIONAL_WARMTH_LEVEL.search(lowered)
            and not _WORD_DIRECTIONAL_WARMTH.search(lowered)
            and not re.search(rf"\b{_ROOM_LIGHT_FIXTURE}\b", lowered)
        ):
            args["warmth"] = 0
        elif re.search(r"\b(?:warmer|warmth)\b", lowered):
            if (
                not re.search(r"\bwarmth\s+\d", lowered)
                and not _DIRECTIONAL_WARMTH_LEVEL.search(lowered)
                and not _WORD_DIRECTIONAL_WARMTH.search(lowered)
            ):
                args["warmth"] = 100

    return args


def parse_set_room_light_args(message: str) -> dict[str, int]:
    """Alias for parse_light_level_args (backward compatible)."""
    return parse_light_level_args(message)


def is_set_room_light_request(message: str) -> bool:
    """
    Return whether the user wants to dim or change white tone on a controllable light.
    """
    lowered = " ".join(message.lower().split())
    level_args = parse_light_level_args(message)
    if level_args:
        return True

    if not re.search(rf"\b{_ROOM_LIGHT_FIXTURE}\b", lowered):
        return False
    control_patterns = (
        rf"\b(?:set|satellite)\s+{_ROOM_LIGHT_FIXTURE}\b",
        r"\b(?:dim|brighten)\s+(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?(?:light|lamp)s?\b",
        r"\b(?:room\s+)?(?:light|lamp)\s+(?:to\s+)?\d+\s*%",
        r"\b\d+\s*%\s*brightness\b",
        r"\b(?:warm|cool)(?:er)?\s+(?:white\s+)?(?:room\s+)?(?:light|lamp)s?\b",
        r"\b(?:warmth|brightness)\b",
    )
    return any(re.search(pattern, lowered) for pattern in control_patterns)


def plan_set_room_light_route(message: str) -> RouteDecision:
    """
    Build a route decision for a set-light request (tool run or disambiguation prompt).
    """
    from app.assistant.agent_router import RouteDecision

    args: dict[str, Any] = dict(parse_light_level_args(message))
    target = resolve_light_target(message)
    if isinstance(target, LightTargetResolved):
        args["light_id"] = target.light_id
        return RouteDecision(
            mode="tool",
            tool_name="set_room_light",
            tool_args=args,
        )
    if isinstance(target, LightTargetAmbiguous):
        return RouteDecision(mode="interaction", interaction="light_target")
    return RouteDecision(mode="interaction", interaction="light_target")
