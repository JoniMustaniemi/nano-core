from __future__ import annotations

from app.runtime.room_light_ui_state import record_room_light_tool_success


def test_record_set_room_light_warmth_only_does_not_set_brightness() -> None:
    patch = record_room_light_tool_success("set_room_light", {"warmth": 40})
    assert patch.on is True
    assert patch.warmth == 40
    assert patch.brightness is None


def test_record_turn_off_sets_on_false() -> None:
    patch = record_room_light_tool_success("turn_room_light_off", {})
    assert patch.on is False
    assert patch.brightness is None
    assert patch.warmth is None


def test_record_brightness_only() -> None:
    patch = record_room_light_tool_success("set_room_light", {"brightness": 30})
    assert patch.brightness == 30
    assert patch.warmth is None
    assert patch.on is True
