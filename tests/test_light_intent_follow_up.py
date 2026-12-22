from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from helpers.agent_fixtures import agent_respond, patch_agent

from app.assistant.agent_router import AgentRouter
from app.assistant.pending import pending_interactions
from app.assistant.rules.room_light import (
    is_set_room_light_request,
    mentions_conversational_light_intent,
    mentions_light_word,
    needs_light_intent_clarification,
    parse_light_follow_up_command,
    parse_light_follow_up_turn_off,
    parse_light_follow_up_turn_on,
    parse_light_level_args,
    plan_light_intent_clarification_route,
)


@pytest.fixture(autouse=True)
def clear_pending() -> None:
    pending_interactions.reset()
    yield
    pending_interactions.reset()


@pytest.mark.parametrize(
    "message",
    (
        "dim them",
        "turn them up",
        "make it brighter",
        "switch them off",
        "shut them off",
        "brighter",
        "dimmer",
        "make it warmer",
    ),
)
def test_parse_light_follow_up_command_maps_natural_phrases(message: str) -> None:
    command = parse_light_follow_up_command(message)
    assert command is not None, message


def test_parse_light_follow_up_dim_them_brightness() -> None:
    command = parse_light_follow_up_command("dim them")
    assert command is not None
    assert command.tool_name == "set_room_light"
    assert command.tool_args.get("brightness") == 25


def test_parse_light_follow_up_make_it_brighter() -> None:
    command = parse_light_follow_up_command("make it brighter")
    assert command is not None
    assert command.tool_name == "set_room_light"
    assert command.tool_args.get("brightness") == 75


def test_parse_light_follow_up_switch_off() -> None:
    assert parse_light_follow_up_turn_off("switch them off")
    command = parse_light_follow_up_command("switch them off")
    assert command is not None
    assert command.tool_name == "turn_room_light_off"


def test_parse_light_follow_up_turn_on() -> None:
    assert parse_light_follow_up_turn_on("turn them on")
    command = parse_light_follow_up_command("turn them on")
    assert command is not None
    assert command.tool_name == "turn_room_light_on"


def test_parse_light_level_follow_up_does_not_require_light_noun() -> None:
    assert parse_light_level_args("dim them", follow_up=True) == {"brightness": 25}
    assert parse_light_level_args("dim them", follow_up=False) == {}


def test_clarification_route_starts_light_level_interaction() -> None:
    decision = plan_light_intent_clarification_route("help with the light")
    assert decision.mode == "interaction"
    assert decision.interaction == "light_level"


@pytest.mark.parametrize(
    "message",
    (
        "let's talk about lighting",
        "let's adjust the lighting",
        "can we discuss the lighting",
        "lets talk about the lighting",
    ),
)
def test_conversational_lighting_routes_to_light_level(message: str) -> None:
    assert mentions_light_word(message)
    assert mentions_conversational_light_intent(message)
    assert needs_light_intent_clarification(message)
    decision = AgentRouter().decide(message, conversation_id="lighting-opener", history=[])
    assert decision.mode == "interaction"
    assert decision.interaction == "light_level"


def test_make_the_light_warmer_is_actionable_level_request() -> None:
    assert parse_light_level_args("make the light warmer") == {"warmth": 100}
    assert is_set_room_light_request("make the light warmer") is True
    assert needs_light_intent_clarification("make the light warmer") is False


@pytest.mark.parametrize(
    "message",
    (
        "alter the lighting",
        "change the lights",
        "change the light",
        "adjust the lighting",
        "fix the lights",
        "modify the room lighting",
        "help with the lighting",
    ),
)
def test_vague_light_phrases_need_clarification(message: str) -> None:
    assert mentions_light_word(message)
    assert needs_light_intent_clarification(message)


@pytest.mark.parametrize(
    "message",
    (
        "highlighting the document",
        "tell me a story about a status light",
    ),
)
def test_non_room_light_phrases_skip_clarification(message: str) -> None:
    assert not needs_light_intent_clarification(message)


def test_agent_clarify_then_follow_up_dim(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    from helpers.agent_fixtures import ShouldNotBeCalledClient

    from app.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("AWOX_BRIDGE_ENABLED", "true")
    monkeypatch.setenv("AWOX_BRIDGE_BASE_URL", "http://127.0.0.1:8087")
    get_settings.cache_clear()

    response = MagicMock()
    response.raise_for_status = MagicMock()
    response.status_code = 200
    response.content = b'{"ok": true}'
    response.json.return_value = {"ok": True}
    mock_post = MagicMock(return_value=response)
    monkeypatch.setattr("app.integrations.awox_bridge.client.httpx.post", mock_post)

    client = ShouldNotBeCalledClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path, announce=lambda text: None)

    first = agent_respond("Something about the light", conversation_id="light-follow-up")
    assert "adjust the light" in first.lower()

    second = agent_respond("dim them", conversation_id="light-follow-up")
    assert "brightness" in second.lower() or "25" in second
    mock_post.assert_called()
