from __future__ import annotations

import random
from unittest.mock import MagicMock

import pytest
from helpers.agent_fixtures import ShouldNotBeCalledClient, patch_agent

from app.assistant.direct_tool_commands import resolve_direct_tool
from app.assistant.light_level_fallback import (
    LIGHT_LEVEL_FALLBACK_ACTIONS,
    LIGHT_LEVEL_FALLBACK_PROMPT,
    LIGHT_LEVEL_THIRD_ATTEMPT_SNARK_POOL,
    light_level_third_attempt_message,
    pick_light_level_third_attempt_snark,
    resolve_light_level_fallback_tool,
)
from app.assistant.orchestrator import AgentOrchestrator
from app.assistant.pending import pending_interactions


@pytest.fixture(autouse=True)
def clear_pending() -> None:
    pending_interactions.reset()
    yield
    pending_interactions.reset()


def test_light_level_snark_pool_has_twenty_entries() -> None:
    assert len(LIGHT_LEVEL_THIRD_ATTEMPT_SNARK_POOL) == 20
    assert len(set(LIGHT_LEVEL_THIRD_ATTEMPT_SNARK_POOL)) == 20
    for line in LIGHT_LEVEL_THIRD_ATTEMPT_SNARK_POOL:
        assert line.strip()
        assert len(line) < 200
        assert "—" not in line
        assert "–" not in line


@pytest.mark.parametrize("action", LIGHT_LEVEL_FALLBACK_ACTIONS, ids=lambda item: item["id"])
def test_fallback_command_fast_path_uses_chip_tool_and_args(action: dict[str, object]) -> None:
    direct = resolve_direct_tool(
        message=action["message"],
        source="command",
        tool_id=action["tool_id"],
        arguments=action["arguments"],
    )
    assert direct is not None
    assert direct.tool_name == action["tool_id"]
    assert direct.args == action["arguments"]


def test_fallback_phrase_overrides_mismatched_command_arguments() -> None:
    """Warm/cool chips must not inherit slider args from a generic command envelope."""
    warm = next(item for item in LIGHT_LEVEL_FALLBACK_ACTIONS if item["id"] == "warm")
    direct = resolve_direct_tool(
        message=warm["message"],
        source="command",
        tool_id="set_room_light",
        arguments={"brightness": 10, "warmth": 10, "light_id": "room"},
    )
    assert direct is not None
    assert direct.tool_name == "set_room_light"
    assert direct.args == warm["arguments"]


@pytest.mark.parametrize(
    "message",
    [action["message"] for action in LIGHT_LEVEL_FALLBACK_ACTIONS],
)
def test_resolve_light_level_fallback_tool_matches_button_phrases(message: str) -> None:
    resolved = resolve_light_level_fallback_tool(message)
    assert resolved is not None
    tool_id, args = resolved
    expected = next(item for item in LIGHT_LEVEL_FALLBACK_ACTIONS if item["message"] == message)
    assert tool_id == expected["tool_id"]
    assert args == expected["arguments"]
    direct = resolve_direct_tool(message=message)
    assert direct is not None
    assert direct.tool_name == tool_id
    assert direct.args == args


def test_pick_light_level_third_attempt_snark_returns_pool_member(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    forced = LIGHT_LEVEL_THIRD_ATTEMPT_SNARK_POOL[7]
    monkeypatch.setattr(random, "choice", lambda pool: forced)
    assert pick_light_level_third_attempt_snark() == forced
    assert pick_light_level_third_attempt_snark() in LIGHT_LEVEL_THIRD_ATTEMPT_SNARK_POOL


def test_light_level_invalid_twice_returns_text_only() -> None:
    orchestrator = AgentOrchestrator()
    conversation_id = "light-fallback-attempts"
    _, _, _, first_actions = orchestrator.respond(
        "something about the light",
        conversation_id=conversation_id,
    )
    assert first_actions is None

    for attempt in (1, 2):
        content, _, _, actions = orchestrator.respond(
            f"unclear-{attempt}",
            conversation_id=conversation_id,
        )
        assert actions is None
        assert "did not catch" in content.lower() or "adjust the light" in content.lower()


def test_light_level_third_invalid_returns_snark_and_buttons() -> None:
    orchestrator = AgentOrchestrator()
    conversation_id = "light-fallback-third"
    orchestrator.respond("adjust the lighting", conversation_id=conversation_id)
    orchestrator.respond("umm", conversation_id=conversation_id)
    orchestrator.respond("huh", conversation_id=conversation_id)
    content, _, _, actions = orchestrator.respond("what", conversation_id=conversation_id)

    snark_used = next(
        (line for line in LIGHT_LEVEL_THIRD_ATTEMPT_SNARK_POOL if line in content),
        None,
    )
    assert snark_used is not None
    assert LIGHT_LEVEL_FALLBACK_PROMPT not in content
    assert actions is not None
    assert len(actions) == len(LIGHT_LEVEL_FALLBACK_ACTIONS)
    labels = {action["label"] for action in actions}
    assert labels == {"On", "Off", "Warm", "Cool", "Brighter", "Dimmer"}
    warm = next(action for action in actions if action["id"] == "warm")
    assert warm["tool_id"] == "set_room_light"
    assert warm["arguments"]["warmth"] == 100


def test_light_level_third_attempt_message_is_snark_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    forced = LIGHT_LEVEL_THIRD_ATTEMPT_SNARK_POOL[11]
    monkeypatch.setattr(
        "app.assistant.light_level_fallback.pick_light_level_third_attempt_snark",
        lambda: forced,
    )
    message = light_level_third_attempt_message()
    assert message == forced
    assert LIGHT_LEVEL_FALLBACK_PROMPT not in message


def test_light_level_fallback_command_clears_pending_and_returns_no_actions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("AWOX_BRIDGE_ENABLED", "true")
    monkeypatch.setenv("AWOX_BRIDGE_BASE_URL", "http://127.0.0.1:8087")
    get_settings.cache_clear()

    response = MagicMock()
    response.raise_for_status = MagicMock()
    response.content = b'{"ok": true}'
    response.json.return_value = {"ok": True}
    monkeypatch.setattr(
        "app.integrations.awox_bridge.client.httpx.post",
        MagicMock(return_value=response),
    )
    conversation_id = "light-fallback-finalize"
    pending_interactions.set(
        conversation_id=conversation_id,
        kind="light_level",
        payload={"invalid_attempts": 3},
    )
    warm = next(action for action in LIGHT_LEVEL_FALLBACK_ACTIONS if action["id"] == "warm")
    orchestrator = AgentOrchestrator()
    content, _, _, actions = orchestrator.respond(
        warm["message"],
        conversation_id=conversation_id,
        source="command",
        tool_id=warm["tool_id"],
        arguments=dict(warm["arguments"]),
    )

    assert pending_interactions.get(conversation_id) is None
    assert actions is None
    assert "warmth" in content.lower() or "adjusted" in content.lower()
    get_settings.cache_clear()


def test_light_level_attempt_counter_resets_after_fallback_button(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("AWOX_BRIDGE_ENABLED", "true")
    monkeypatch.setenv("AWOX_BRIDGE_BASE_URL", "http://127.0.0.1:8087")
    get_settings.cache_clear()

    response = MagicMock()
    response.raise_for_status = MagicMock()
    response.content = b'{"ok": true}'
    response.json.return_value = {"ok": True}
    monkeypatch.setattr(
        "app.integrations.awox_bridge.client.httpx.post",
        MagicMock(return_value=response),
    )
    conversation_id = "light-fallback-counter-reset"
    orchestrator = AgentOrchestrator()
    orchestrator.respond("adjust the lighting", conversation_id=conversation_id)
    orchestrator.respond("umm", conversation_id=conversation_id)
    orchestrator.respond("huh", conversation_id=conversation_id)
    orchestrator.respond("what", conversation_id=conversation_id)
    pending_before = pending_interactions.get(conversation_id)
    assert pending_before is not None
    assert int(pending_before.payload.get("invalid_attempts", 0)) >= 3

    warm = next(action for action in LIGHT_LEVEL_FALLBACK_ACTIONS if action["id"] == "warm")
    orchestrator.respond(
        warm["message"],
        conversation_id=conversation_id,
        source="command",
        tool_id=warm["tool_id"],
        arguments=dict(warm["arguments"]),
    )
    assert pending_interactions.get(conversation_id) is None

    orchestrator.respond("let's talk about the light", conversation_id=conversation_id)
    pending_after = pending_interactions.get(conversation_id)
    assert pending_after is not None
    assert pending_after.payload.get("invalid_attempts") == 0

    content, _, _, actions = orchestrator.respond("garbage-once", conversation_id=conversation_id)
    assert actions is None
    assert "did not catch" in content.lower()
    pending_retry = pending_interactions.get(conversation_id)
    assert pending_retry is not None
    assert pending_retry.payload.get("invalid_attempts") == 1
    get_settings.cache_clear()


def test_agent_third_light_attempt_includes_snark_without_llm(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    client = ShouldNotBeCalledClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path)
    forced = LIGHT_LEVEL_THIRD_ATTEMPT_SNARK_POOL[3]
    monkeypatch.setattr(
        "app.assistant.light_level_fallback.pick_light_level_third_attempt_snark",
        lambda: forced,
    )
    orchestrator = AgentOrchestrator()
    conversation_id = "agent-light-fallback"
    orchestrator.respond("let's talk about lighting", conversation_id=conversation_id)
    orchestrator.respond("nope", conversation_id=conversation_id)
    orchestrator.respond("still no", conversation_id=conversation_id)
    content, _, _, actions = orchestrator.respond("again", conversation_id=conversation_id)
    assert forced in content
    assert LIGHT_LEVEL_FALLBACK_PROMPT not in content
    assert actions is not None
    assert len(actions) == len(LIGHT_LEVEL_FALLBACK_ACTIONS)
    labels = {action["label"] for action in actions}
    assert labels == {"On", "Off", "Warm", "Cool", "Brighter", "Dimmer"}
