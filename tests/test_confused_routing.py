from helpers.agent_fixtures import (
    agent_respond,
    patch_agent,
)

from app.assistant.agent_router import AgentRouter
from app.assistant.rules import message_matches_any_tool_intent
from app.runtime.status_copy import CONFUSED_RESPONSES


class NoCallClient:
    def complete(self, messages) -> str:
        raise AssertionError("The model should not be called for confused routing.")


def test_message_matches_any_tool_intent_for_weather() -> None:
    assert message_matches_any_tool_intent("What's the weather?") is True


def test_message_matches_any_tool_intent_for_arithmetic() -> None:
    assert message_matches_any_tool_intent("What is 2 + 2?") is True


def test_message_matches_any_tool_intent_for_calendar() -> None:
    assert message_matches_any_tool_intent("What's on my calendar today?") is True


def test_message_matches_any_tool_intent_for_unmatched_chat() -> None:
    assert message_matches_any_tool_intent("How are you?") is False
    assert message_matches_any_tool_intent("Tell me a joke") is False


def test_message_matches_any_tool_intent_for_drive_bare_id_prefix() -> None:
    message = "abcdefghijklmnop\n\nMitä tässä sanotaan?"
    assert message_matches_any_tool_intent(message) is True


def test_agent_router_returns_planner_for_drive_bare_id_prefix() -> None:
    message = "abcdefghijklmnop\n\nMitä tässä sanotaan?"
    decision = AgentRouter().decide(
        message,
        conversation_id="default",
        history=[],
    )
    assert decision.mode == "planner"


def test_agent_router_returns_confused_for_unmatched_message() -> None:
    decision = AgentRouter().decide(
        "How are you?",
        conversation_id="default",
        history=[],
    )
    assert decision.mode == "confused"


def test_agent_router_clarifies_vague_light_mention() -> None:
    decision = AgentRouter().decide(
        "Can you help with the light?",
        conversation_id="default",
        history=[],
    )
    assert decision.mode == "interaction"
    assert decision.interaction == "light_level"


def test_agent_router_still_runs_turn_on_light_without_clarification() -> None:
    decision = AgentRouter().decide(
        "Turn on the room light",
        conversation_id="default",
        history=[],
    )
    assert decision.mode == "tool"
    assert decision.tool_name == "turn_room_light_on"


def test_agent_returns_light_clarification_without_llm(monkeypatch, tmp_path) -> None:
    client = NoCallClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path)

    content = agent_respond("Something about the light")

    assert "adjust the light" in content.lower()
    assert content not in CONFUSED_RESPONSES


def test_agent_clarifies_conversational_lighting_without_llm(monkeypatch, tmp_path) -> None:
    client = NoCallClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path)

    for phrase in ("let's talk about lighting", "let's adjust the lighting"):
        content = agent_respond(phrase, conversation_id=f"lighting-talk-{phrase}")
        assert "adjust the light" in content.lower(), phrase
        assert content not in CONFUSED_RESPONSES, phrase


def test_agent_clarifies_natural_lighting_phrases_without_llm(monkeypatch, tmp_path) -> None:
    client = NoCallClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path)

    for phrase in ("alter the lighting", "change the lights", "change the light"):
        content = agent_respond(phrase, conversation_id=f"light-{phrase}")
        assert "adjust the light" in content.lower(), phrase
        assert content not in CONFUSED_RESPONSES, phrase


def test_agent_router_returns_planner_when_tool_keywords_match() -> None:
    decision = AgentRouter().decide(
        "What's the weather?",
        conversation_id="default",
        history=[],
    )
    assert decision.mode == "planner"


def test_agent_returns_confused_response_without_llm(monkeypatch, tmp_path) -> None:
    client = NoCallClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path)

    content = agent_respond("How are you?")

    assert content in CONFUSED_RESPONSES


def test_agent_returns_confused_response_for_joke_request(monkeypatch, tmp_path) -> None:
    client = NoCallClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path)

    content = agent_respond("Tell me a joke")

    assert content in CONFUSED_RESPONSES


def test_agent_returns_confused_response_for_help_without_llm(monkeypatch, tmp_path) -> None:
    client = NoCallClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path)

    content = agent_respond("help")

    assert content in CONFUSED_RESPONSES


def test_agent_router_returns_answer_for_help() -> None:
    decision = AgentRouter().decide(
        "help",
        conversation_id="default",
        history=[],
    )
    assert decision.mode == "answer"
