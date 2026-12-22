from __future__ import annotations

import random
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

LIGHT_LEVEL_THIRD_ATTEMPT_SNARK_POOL: tuple[str, ...] = (
    "This is take three, so I'll show you the buttons since we're clearly not vibing on words.",
    "That's strike three, so let's tap instead of guessing what I heard.",
    "Okay, words and I are taking a break. Here come the buttons.",
    "I'm clearly overthinking your lighting poetry, so buttons it is.",
    "Your light commands are creative, and my ears are humble, so here's Plan B.",
    "Three swings and no match, so I'll stop pretending I'm a mind reader.",
    "Let's call it a draw. You keep the vibe, and I'll bring the buttons.",
    "I tried my best with English, and now I'm switching to buttons.",
    "Apparently we're speaking different dialects of light, so tap one below.",
    "My translator for mood lighting just quit. Buttons incoming.",
    "Three mystery answers in a row, and I'd be frustrated too, so let's make this easy.",
    "I'll own that one. My listening and your phrasing aren't syncing yet.",
    "You're patient and I'm stubborn, so let's let the buttons do the talking.",
    "No shame in round three. I'll meet you halfway with actual buttons.",
    "I keep hearing ambition and not brightness, so here's the cheat sheet.",
    "Let's skip the verbal tennis match and go straight to the good part.",
    "Third time's the charm, but not for guessing, so pick a button instead.",
    "I'm not mad, just mildly confused, and buttons will fix us right up.",
    "We gave words a fair shot. Now I'll be quiet and point at the buttons.",
    "Your lighting intent is art and my STT is science, so buttons bridge the gap.",
)

# First pool line; kept for UI fallbacks that mirror a default snark tone.
LIGHT_LEVEL_THIRD_ATTEMPT_SNARK = LIGHT_LEVEL_THIRD_ATTEMPT_SNARK_POOL[0]


def pick_light_level_third_attempt_snark() -> str:
    """Return one short third-attempt quip, rotating randomly across the pool."""
    return random.choice(LIGHT_LEVEL_THIRD_ATTEMPT_SNARK_POOL)


def light_level_third_attempt_message() -> str:
    """Short third-attempt quip before on-screen fallback buttons (snark only; no voice-option list)."""
    return pick_light_level_third_attempt_snark()


def _normalize_fallback_message(message: str) -> str:
    return " ".join(message.strip().split()).casefold()


def resolve_light_level_fallback_tool(message: str) -> tuple[str, dict[str, Any]] | None:
    """Map an exact round-three button phrase to tool_id and arguments."""
    normalized = _normalize_fallback_message(message)
    if not normalized:
        return None
    for action in LIGHT_LEVEL_FALLBACK_ACTIONS:
        if _normalize_fallback_message(action["message"]) == normalized:
            return action["tool_id"], dict(action["arguments"])
    return None
