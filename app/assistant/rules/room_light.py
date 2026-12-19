from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from app.home.light_catalog import (
    LightTargetAmbiguous,
    LightTargetResolved,
    resolve_light_target,
)

if TYPE_CHECKING:
    from app.assistant.agent_router import RouteDecision

_ROOM_LIGHT_FIXTURE = r"(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?(?:light|lamp)s?"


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
    lowered = " ".join(message.lower().split())
    args: dict[str, int] = {}

    warmth_numeric_patterns = (
        r"\bwarmth\s+(?:to\s+)?(\d{1,3})\s*%?",
        r"\b(\d{1,3})\s*%\s*warmth\b",
        r"\bwarm(?:er)?\s+(?:to\s+)?(\d{1,3})\s*%?",
        r"\bcool(?:er)?\s+(?:to\s+)?(\d{1,3})\s*%?",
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
        r"\b(?:light|lamp)\s+to\s+(\d{1,3})\s*%",
        r"\bset\s+(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?(?:light|lamp)s?\s+to\s+(\d{1,3})\s*%",
    )
    for pattern in brightness_patterns:
        match = re.search(pattern, lowered)
        if match is not None:
            clamped = _clamp_percent(int(match.group(1)))
            if clamped is not None:
                args["brightness"] = clamped
            break

    if "warmth" not in args:
        if re.search(r"\bwarm(?:er)?\s+(?:white\s+)?(?:room\s+)?(?:light|lamp)s?\b", lowered):
            args["warmth"] = 100
        elif re.search(r"\bcool(?:er)?\s+(?:white\s+)?(?:room\s+)?(?:light|lamp)s?\b", lowered):
            args["warmth"] = 0
        elif re.search(r"^\s*(?:make it\s+)?(?:warmer|warm\s+white)\s*\.?$", lowered):
            args["warmth"] = 100
        elif re.search(r"^\s*(?:make it\s+)?(?:cooler|cool\s+white|coolness)\s*\.?$", lowered):
            args["warmth"] = 0
        elif re.search(r"\bcooler\b", lowered) and not re.search(
            rf"\b{_ROOM_LIGHT_FIXTURE}\b", lowered
        ):
            args["warmth"] = 0
        elif re.search(r"\b(?:warmer|warmth)\b", lowered) and not re.search(
            rf"\b{_ROOM_LIGHT_FIXTURE}\b", lowered
        ):
            if not re.search(r"\bwarmth\s+\d", lowered):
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
