from __future__ import annotations

from typing import Any

from app.llm.schemas import RoomLightUiState

_STATE: dict[str, bool | int | None] = {
    "on": None,
    "brightness": None,
    "warmth": None,
}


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


def record_room_light_tool_success(tool_name: str, args: dict[str, Any] | None) -> RoomLightUiState:
    """
    Update in-memory room-light UI state after a successful tool run.

    Returns a patch containing only fields the client should apply for this operation.
    """
    tool_args = args or {}
    patch: dict[str, bool | int] = {}

    if tool_name == "turn_room_light_on":
        _STATE["on"] = True
        patch["on"] = True
    elif tool_name == "turn_room_light_off":
        _STATE["on"] = False
        patch["on"] = False
    elif tool_name == "set_room_light":
        _STATE["on"] = True
        patch["on"] = True
        brightness = _clamp_percent(tool_args.get("brightness"))
        warmth = _clamp_percent(tool_args.get("warmth"))
        if brightness is not None:
            _STATE["brightness"] = brightness
            patch["brightness"] = brightness
        if warmth is not None:
            _STATE["warmth"] = warmth
            patch["warmth"] = warmth
    else:
        return RoomLightUiState()

    return RoomLightUiState(**patch)
