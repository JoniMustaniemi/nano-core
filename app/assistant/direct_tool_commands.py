from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

from app.assistant.rules.intents import (
    is_set_room_light_request,
    is_turn_room_light_off_request,
    is_turn_room_light_on_request,
)
from app.tools.registry import list_ui_tool_commands

ROOM_LIGHT_FAST_PATH_TOOLS = frozenset(
    {
        "turn_room_light_on",
        "turn_room_light_off",
        "set_room_light",
    }
)


@dataclass(frozen=True, slots=True)
class DirectToolInvocation:
    tool_name: str
    args: dict[str, Any]


def _normalize_command_message(message: str) -> str:
    return " ".join(message.strip().split()).casefold()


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


def _normalize_tool_arguments(raw: dict[str, Any] | None) -> dict[str, Any]:
    if not raw:
        return {}
    args: dict[str, Any] = {}
    brightness = _clamp_percent(raw.get("brightness"))
    warmth = _clamp_percent(raw.get("warmth"))
    if brightness is not None:
        args["brightness"] = brightness
    if warmth is not None:
        args["warmth"] = warmth
    return args


def parse_set_room_light_args(message: str) -> dict[str, int]:
    """
    Extract brightness and warmth percentages from a room-light adjustment message.

    Args:
        message: User message text.

    Returns:
        Tool args with any recognized brightness or warmth keys.
    """
    lowered = " ".join(message.lower().split())
    args: dict[str, int] = {}

    warmth_match = re.search(r"\bwarmth\s+(\d{1,3})\s*%?", lowered)
    if warmth_match is not None:
        clamped = _clamp_percent(int(warmth_match.group(1)))
        if clamped is not None:
            args["warmth"] = clamped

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

    return args


def _match_ui_tool_message(message: str) -> DirectToolInvocation | None:
    normalized = _normalize_command_message(message)
    if not normalized:
        return None
    for tool in list_ui_tool_commands():
        if tool.name not in ROOM_LIGHT_FAST_PATH_TOOLS:
            continue
        ui_message = (tool.ui_message or "").strip()
        if not ui_message:
            continue
        if _normalize_command_message(ui_message) != normalized:
            continue
        if tool.name == "set_room_light":
            return DirectToolInvocation(tool.name, parse_set_room_light_args(message))
        return DirectToolInvocation(tool.name, {})
    return None


def _match_phrase_intent(message: str) -> DirectToolInvocation | None:
    if is_turn_room_light_on_request(message):
        return DirectToolInvocation("turn_room_light_on", {})
    if is_turn_room_light_off_request(message):
        return DirectToolInvocation("turn_room_light_off", {})
    if is_set_room_light_request(message):
        return DirectToolInvocation("set_room_light", parse_set_room_light_args(message))
    return None


def resolve_direct_tool(
    *,
    message: str,
    source: Literal["command"] | None = None,
    tool_id: str | None = None,
    arguments: dict[str, Any] | None = None,
) -> DirectToolInvocation | None:
    """
    Resolve a room-light quick command without the LLM planner.

    Priority:
    1. source=command with allowlisted tool_id
    2. Exact registry ui_message match (Home quick commands)
    3. Phrase intent matchers (voice / paraphrase)
    """
    if source == "command" and tool_id in ROOM_LIGHT_FAST_PATH_TOOLS:
        return DirectToolInvocation(tool_id, _normalize_tool_arguments(arguments))

    ui_match = _match_ui_tool_message(message)
    if ui_match is not None:
        return ui_match

    return _match_phrase_intent(message)
