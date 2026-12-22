from __future__ import annotations

from app.assistant.direct_tool_commands import resolve_direct_tool
from app.assistant.rules.room_light import (
    is_set_room_light_request,
    parse_set_room_light_args,
)
from app.tools.registry import get_tool


def test_parse_set_room_light_args_brightness_from_ui_message() -> None:
    args = parse_set_room_light_args("Set the room light to 50% brightness")
    assert args == {"brightness": 50}


def test_parse_set_room_light_args_warmth_and_brightness() -> None:
    args = parse_set_room_light_args("Set the room light warmth 30 and brightness 70%")
    assert args["warmth"] == 30
    assert args["brightness"] == 70


def test_parse_set_room_light_args_cool_white() -> None:
    args = parse_set_room_light_args("Set the cool white room light to 40%")
    assert args["warmth"] == 0
    assert args["brightness"] == 40


def test_parse_set_room_light_args_orphan_brightness() -> None:
    args = parse_set_room_light_args("brightness 100")
    assert args == {"brightness": 100}


def test_parse_set_room_light_args_orphan_warmth() -> None:
    args = parse_set_room_light_args("warmth 50")
    assert args == {"warmth": 50}


def test_parse_set_room_light_args_orphan_cooler() -> None:
    args = parse_set_room_light_args("cooler")
    assert args == {"warmth": 0}


def test_parse_set_room_light_args_warmer_with_level() -> None:
    args = parse_set_room_light_args("warmer 20")
    assert args == {"warmth": 20}


def test_parse_set_room_light_args_warmth_spoken_digits() -> None:
    assert parse_set_room_light_args("warmth zero") == {"warmth": 0}
    assert parse_set_room_light_args("warmth five") == {"warmth": 5}
    assert parse_set_room_light_args("brightness fifty") == {"brightness": 50}


def test_parse_set_room_light_args_warmth_stt_variants() -> None:
    assert parse_set_room_light_args("wharmth 35") == {"warmth": 35}
    assert parse_set_room_light_args("womth to 40") == {"warmth": 40}
    assert parse_set_room_light_args("set the worth to 55") == {"warmth": 55}


def test_parse_set_room_light_args_cooler_with_level_variants() -> None:
    assert parse_set_room_light_args("cooler 20") == {"warmth": 20}


def test_parse_set_room_light_args_walmart_stt_as_warmer() -> None:
    assert parse_set_room_light_args("walmarts 20") == {"warmth": 20}


def test_parse_set_room_light_args_warner_watermel_stt_as_warmer() -> None:
    assert parse_set_room_light_args("warner 20") == {"warmth": 20}
    assert parse_set_room_light_args("watermel 30") == {"warmth": 30}
    assert parse_set_room_light_args("farmer 20") == {"warmth": 20}
    assert parse_set_room_light_args("Baltimore 25") == {"warmth": 25}
    assert parse_set_room_light_args("wal mart 30") == {"warmth": 30}
    assert parse_set_room_light_args("cooler, 20") == {"warmth": 20}
    assert parse_set_room_light_args("cooler at 20") == {"warmth": 20}
    assert parse_set_room_light_args("warmer at 20") == {"warmth": 20}
    assert parse_set_room_light_args("warmer twenty") == {"warmth": 20}


def test_parse_set_room_light_args_cool_with_level() -> None:
    args = parse_set_room_light_args("cool 50")
    assert args == {"warmth": 50}


def test_parse_set_room_light_args_warm_with_level() -> None:
    args = parse_set_room_light_args("warm 40")
    assert args == {"warmth": 40}


def test_parse_set_room_light_args_percent_warmth() -> None:
    args = parse_set_room_light_args("50% warmth")
    assert args == {"warmth": 50}


def test_parse_set_room_light_args_orphan_warmer_still_max() -> None:
    args = parse_set_room_light_args("warmer")
    assert args == {"warmth": 100}


def test_parse_set_room_light_args_lights_to_warmer() -> None:
    assert parse_set_room_light_args("set lights to warmer") == {"warmth": 100}


def test_parse_set_room_light_args_set_the_light_warmer() -> None:
    assert parse_set_room_light_args("set the light warmer") == {"warmth": 100}


def test_parse_light_level_follow_up_phrases() -> None:
    """Bare level replies after a light adjustment prompt (same parser as follow-up UI)."""
    assert parse_set_room_light_args("set the light warmer") == {"warmth": 100}
    assert parse_set_room_light_args("set the light to warmer") == {"warmth": 100}
    assert parse_set_room_light_args("set the brightness to 75") == {"brightness": 75}
    assert parse_set_room_light_args("set the warm to 75") == {"warmth": 75}
    assert parse_set_room_light_args("cool the light") == {"warmth": 0}
    assert parse_set_room_light_args("warm the light") == {"warmth": 100}


def test_parse_set_room_light_args_cool_and_warm_short_levels() -> None:
    assert parse_set_room_light_args("cool 50") == {"warmth": 50}
    assert parse_set_room_light_args("warm 20") == {"warmth": 20}


def test_parse_set_room_light_args_dim_and_brightness_phrases() -> None:
    assert parse_set_room_light_args("dim the light") == {"brightness": 25}
    assert parse_set_room_light_args("set brightness to 40") == {"brightness": 40}


def test_is_set_room_light_request_rejects_generic_brightness() -> None:
    assert is_set_room_light_request("What is brightness?") is False


def test_resolve_direct_tool_orphan_brightness_single_fixture() -> None:
    resolved = resolve_direct_tool(message="brightness 100", source=None, tool_id=None)
    assert resolved is not None
    assert resolved.tool_name == "set_room_light"
    assert resolved.args["brightness"] == 100
    assert resolved.args.get("light_id") == "room"


def test_resolve_direct_tool_command_source() -> None:
    resolved = resolve_direct_tool(
        message="ignored",
        source="command",
        tool_id="turn_room_light_off",
        arguments=None,
    )
    assert resolved is not None
    assert resolved.tool_name == "turn_room_light_off"
    assert resolved.args == {}


def test_resolve_direct_tool_command_arguments_clamped() -> None:
    resolved = resolve_direct_tool(
        message="slider",
        source="command",
        tool_id="set_room_light",
        arguments={"brightness": 150, "warmth": -5},
    )
    assert resolved is not None
    assert resolved.tool_name == "set_room_light"
    assert resolved.args == {"brightness": 100, "warmth": 0, "light_id": "room"}


def test_resolve_direct_tool_exact_ui_message() -> None:
    tool = get_tool("turn_room_light_on")
    assert tool is not None
    resolved = resolve_direct_tool(message=tool.ui_message or "", source=None, tool_id=None)
    assert resolved is not None
    assert resolved.tool_name == "turn_room_light_on"


def test_resolve_direct_tool_phrase_off() -> None:
    resolved = resolve_direct_tool(message="Turn off the light", source=None, tool_id=None)
    assert resolved is not None
    assert resolved.tool_name == "turn_room_light_off"


def test_resolve_direct_tool_rejects_unknown_command_tool() -> None:
    resolved = resolve_direct_tool(
        message="hello",
        source="command",
        tool_id="check_health",
        arguments=None,
    )
    assert resolved is None
