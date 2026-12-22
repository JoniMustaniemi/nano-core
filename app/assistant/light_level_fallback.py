from __future__ import annotations

from typing import Any, TypedDict

# Failed light-level replies before on-screen command buttons are offered.
LIGHT_LEVEL_INVALID_BEFORE_BUTTONS = 3


class LightFollowUpAction(TypedDict):
    id: str
    label: str
    tool_id: str
    arguments: dict[str, Any]
    message: str


LIGHT_LEVEL_FALLBACK_ACTIONS: tuple[LightFollowUpAction, ...] = (
    {
        "id": "on",
        "label": "On",
        "tool_id": "turn_room_light_on",
        "arguments": {},
        "message": "Turn on the room light",
    },
    {
        "id": "off",
        "label": "Off",
        "tool_id": "turn_room_light_off",
        "arguments": {},
        "message": "Turn off the room light",
    },
    {
        "id": "warm",
        "label": "Warm",
        "tool_id": "set_room_light",
        "arguments": {"warmth": 100, "light_id": "room"},
        "message": "make the light warmer",
    },
    {
        "id": "cool",
        "label": "Cool",
        "tool_id": "set_room_light",
        "arguments": {"warmth": 0, "light_id": "room"},
        "message": "make the light cooler",
    },
    {
        "id": "increase",
        "label": "Brighter",
        "tool_id": "set_room_light",
        "arguments": {"brightness": 75, "light_id": "room"},
        "message": "make the light brighter",
    },
    {
        "id": "decrease",
        "label": "Dimmer",
        "tool_id": "set_room_light",
        "arguments": {"brightness": 25, "light_id": "room"},
        "message": "dim the light",
    },
)

LIGHT_LEVEL_FALLBACK_PROMPT = (
    "Pick a command below, or say brightness, warmth, warmer, cooler, or turn the light off."
)

LIGHT_LEVEL_THIRD_ATTEMPT_SNARK = (
    "Take three — I'll show you the buttons, since we're clearly not vibing on words."
)


def light_level_third_attempt_message() -> str:
    """Spoken and shown assistant line before fallback buttons."""
    return f"{LIGHT_LEVEL_THIRD_ATTEMPT_SNARK} {LIGHT_LEVEL_FALLBACK_PROMPT}"
