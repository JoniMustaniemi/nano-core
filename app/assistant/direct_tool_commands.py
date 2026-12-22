from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from app.assistant.light_level_fallback import resolve_light_level_fallback_tool
from app.assistant.rules.intents import (
    is_set_room_light_request,
    is_turn_room_light_off_request,
    is_turn_room_light_on_request,
)
from app.assistant.rules.room_light import plan_set_room_light_route
from app.home.light_catalog import LightTargetResolved, resolve_light_target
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
    light_id = raw.get("light_id")
    if isinstance(light_id, str) and light_id.strip():
        args["light_id"] = light_id.strip()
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
            invocation = _set_light_invocation(message)
            return invocation
        return DirectToolInvocation(tool.name, {})
    return None


def _set_light_invocation(message: str) -> DirectToolInvocation | None:
    route = plan_set_room_light_route(message)
    if route.mode == "tool":
        return DirectToolInvocation("set_room_light", route.tool_args or {})
    return None


def _match_phrase_intent(message: str) -> DirectToolInvocation | None:
    if is_turn_room_light_on_request(message):
        return DirectToolInvocation("turn_room_light_on", {})
    if is_turn_room_light_off_request(message):
        return DirectToolInvocation("turn_room_light_off", {})
    if is_set_room_light_request(message):
        return _set_light_invocation(message)
    return None


def _invocation_from_light_level_fallback(message: str) -> DirectToolInvocation | None:
    """Round-three chip phrases → tool invocation (single source: light_level_fallback)."""
    fallback = resolve_light_level_fallback_tool(message)
    if fallback is None:
        return None
    tool_name, args = fallback
    if tool_name not in ROOM_LIGHT_FAST_PATH_TOOLS:
        return None
    normalized_args = _normalize_tool_arguments(args)
    if tool_name == "set_room_light" and "light_id" not in normalized_args:
        normalized_args.setdefault("light_id", "room")
    return DirectToolInvocation(tool_name, normalized_args)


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
    1. Round-three fallback chip phrases (authoritative tool_id + args)
    2. source=command with allowlisted tool_id (non-fallback quick commands)
    3. Exact registry ui_message match (Home quick commands)
    4. Phrase intent matchers (voice / paraphrase)
    """
    fallback_invocation = _invocation_from_light_level_fallback(message)
    if fallback_invocation is not None:
        return fallback_invocation

    if source == "command" and tool_id in ROOM_LIGHT_FAST_PATH_TOOLS:
        args = _normalize_tool_arguments(arguments)
        if tool_id == "set_room_light" and "light_id" not in args:
            target = resolve_light_target(message)
            if isinstance(target, LightTargetResolved):
                args["light_id"] = target.light_id
        return DirectToolInvocation(tool_id, args)

    ui_match = _match_ui_tool_message(message)
    if ui_match is not None:
        return ui_match

    return _match_phrase_intent(message)
