from __future__ import annotations

from typing import Any

from app.home.light_catalog import get_light_fixture
from app.integrations.awox_bridge import (
    AwoxBridgeDisabledError,
    AwoxBridgeError,
    set_brightness,
    set_white,
    turn_off,
    turn_on,
)
from app.tools.base import ToolSpec
from app.tools.registry import register_tool

_LIGHT_ON_KEYWORDS = ("turn on the room light", "turn on the light", "lights on", "light on")
_LIGHT_OFF_KEYWORDS = ("turn off the room light", "turn off the light", "lights off", "light off")
_LIGHT_SET_KEYWORDS = (
    "set the room light",
    "room light brightness",
    "dim the light",
    "warm white",
    "cool white",
)


def _clamp_percent(value: object, *, default: int | None = None) -> int | None:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return default
    if isinstance(value, (int, float)):
        number = int(value)
    elif isinstance(value, str) and value.strip().isdigit():
        number = int(value.strip())
    else:
        return default
    return max(0, min(100, number))


def _handle_bridge_error(exc: Exception) -> str:
    if isinstance(exc, AwoxBridgeDisabledError):
        return str(exc)
    if isinstance(exc, AwoxBridgeError):
        return str(exc)
    return "Something went wrong while controlling the room light."


def _turn_room_light_on(args: dict[str, Any]) -> str:
    del args
    try:
        turn_on()
    except (AwoxBridgeDisabledError, AwoxBridgeError) as exc:
        return _handle_bridge_error(exc)
    return "The room light is on."


def _turn_room_light_off(args: dict[str, Any]) -> str:
    del args
    try:
        turn_off()
    except (AwoxBridgeDisabledError, AwoxBridgeError) as exc:
        return _handle_bridge_error(exc)
    return "The room light is off."


def _set_room_light(args: dict[str, Any]) -> str:
    light_id = args.get("light_id")
    if isinstance(light_id, str):
        light_id = light_id.strip() or "room"
    else:
        light_id = "room"

    fixture = get_light_fixture(light_id)
    if fixture is None:
        return f"I do not have a configured light named {light_id!r}."
    if light_id != "room":
        return (
            f"{fixture.label.capitalize()} is registered but not wired to the bridge yet. "
            "Only the room light can be controlled for now."
        )

    brightness = _clamp_percent(args.get("brightness"))
    warmth = _clamp_percent(args.get("warmth"))

    if brightness is None and warmth is None:
        return (
            "Tell me how to adjust the light: brightness (0–100), warmth (0–cool, 100–warm), "
            "or both."
        )

    try:
        if warmth is not None:
            level = brightness if brightness is not None else 100
            set_white(temperature_percent=warmth, brightness_percent=level)
        elif brightness is not None:
            set_brightness(brightness)
    except (AwoxBridgeDisabledError, AwoxBridgeError) as exc:
        return _handle_bridge_error(exc)

    parts: list[str] = []
    if brightness is not None:
        parts.append(f"brightness {brightness}%")
    if warmth is not None:
        parts.append(f"warmth {warmth}%")
    return f"Adjusted the {fixture.label} ({', '.join(parts)})."


register_tool(
    ToolSpec(
        name="turn_room_light_on",
        description="turn the room ceiling light on.",
        args_schema={},
        handler=_turn_room_light_on,
        announcement="Turning on the room light.",
        keywords=_LIGHT_ON_KEYWORDS,
        ui_label="Light on",
        ui_message="Turn on the room light",
        ui_category="Home",
        ui_description="Turn the BLE room light on via the local bridge.",
    )
)

register_tool(
    ToolSpec(
        name="turn_room_light_off",
        description="turn the room ceiling light off.",
        args_schema={},
        handler=_turn_room_light_off,
        announcement="Turning off the room light.",
        keywords=_LIGHT_OFF_KEYWORDS,
        ui_label="Light off",
        ui_message="Turn off the room light",
        ui_category="Home",
        ui_description="Turn the BLE room light off via the local bridge.",
    )
)

register_tool(
    ToolSpec(
        name="set_room_light",
        description=(
            "set room light brightness (0–100) and/or warm-white tone (0–cool, 100–warm)."
        ),
        args_schema={
            "brightness": "optional integer 0–100",
            "warmth": "optional integer 0–100 color temperature",
            "light_id": "optional fixture id from the light catalog (defaults to room)",
        },
        handler=_set_room_light,
        announcement="Adjusting the room light.",
        keywords=_LIGHT_SET_KEYWORDS,
        ui_label="Dim light",
        ui_message="Set the room light to 50% brightness",
        ui_category="Home",
        ui_description="Change brightness or warm/cool white on the room light.",
    )
)
