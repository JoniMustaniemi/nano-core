from __future__ import annotations

import pytest
from helpers.agent_fixtures import ShouldNotBeCalledClient, patch_agent

from app.assistant.light_level_fallback import (
    LIGHT_LEVEL_FALLBACK_ACTIONS,
    LIGHT_LEVEL_THIRD_ATTEMPT_SNARK,
    light_level_third_attempt_message,
)
from app.assistant.orchestrator import AgentOrchestrator
from app.assistant.pending import pending_interactions


@pytest.fixture(autouse=True)
def clear_pending() -> None:
    pending_interactions.reset()
    yield
    pending_interactions.reset()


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

    assert LIGHT_LEVEL_THIRD_ATTEMPT_SNARK in content
    assert actions is not None
    assert len(actions) == len(LIGHT_LEVEL_FALLBACK_ACTIONS)
    labels = {action["label"] for action in actions}
    assert labels == {"On", "Off", "Warm", "Cool", "Brighter", "Dimmer"}
    warm = next(action for action in actions if action["id"] == "warm")
    assert warm["tool_id"] == "set_room_light"
    assert warm["arguments"]["warmth"] == 100


def test_light_level_third_attempt_message_includes_snark_and_prompt() -> None:
    message = light_level_third_attempt_message()
    assert LIGHT_LEVEL_THIRD_ATTEMPT_SNARK in message
    assert "Pick a command below" in message


def test_agent_third_light_attempt_includes_snark_without_llm(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    client = ShouldNotBeCalledClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path)
    orchestrator = AgentOrchestrator()
    conversation_id = "agent-light-fallback"
    orchestrator.respond("let's talk about lighting", conversation_id=conversation_id)
    orchestrator.respond("nope", conversation_id=conversation_id)
    orchestrator.respond("still no", conversation_id=conversation_id)
    content, _, _, actions = orchestrator.respond("again", conversation_id=conversation_id)
    assert LIGHT_LEVEL_THIRD_ATTEMPT_SNARK in content
    assert actions
