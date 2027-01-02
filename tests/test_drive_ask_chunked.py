from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.assistant.flows.drive_ask import (
    DriveAskLlmError,
    answer_from_file_text,
)
from app.assistant.prompts import (
    DRIVE_ASK_ANSWER_ALIGNMENT_PROMPT,
    DRIVE_ASK_CHUNK_PROMPT,
    DRIVE_ASK_NARROW_PROMPT,
    DRIVE_ASK_PROMPT,
    DRIVE_ASK_UNCERTAIN_PROMPT,
)
from app.config import get_settings
from app.llm.providers.shared import unavailable_message

_ALIGNMENT_OK = '{"answers_question": true, "grounded_in_source": true, "problems": [], "unsupported_claims": []}'

_UNCERTAIN_LINE = "The file declines to illuminate that topic."


@pytest.fixture(autouse=True)
def small_chunks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_QUESTION_FOCUS", "false")
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_SINGLE_SHOT_CHARS", "600")
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_CHUNK_CHARS", "500")
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_CHUNK_OVERLAP", "50")
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_MAX_CHUNKS", "12")
    get_settings.cache_clear()
    monkeypatch.setattr(
        "app.integrations.google_drive.llm_budget.effective_context_tokens",
        lambda: 32_768,
    )


def test_general_knowledge_answer_coerced_to_uncertain_reply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = MagicMock()

    def complete_side_effect(*, messages: list[dict[str, str]], **_: object) -> str:
        system = messages[0]["content"]
        if system == DRIVE_ASK_ANSWER_ALIGNMENT_PROMPT:
            return _ALIGNMENT_OK
        if system == DRIVE_ASK_UNCERTAIN_PROMPT:
            return _UNCERTAIN_LINE
        return (
            "A grindstone is for grinding grain. "
            "While I have no specific information in this context, in general they help you understand."
        )

    client.complete.side_effect = complete_side_effect
    monkeypatch.setattr("app.assistant.flows.drive_ask.get_llm_client", lambda: client)

    answer = answer_from_file_text(
        name="Manual",
        content="Guards may fine you when you are caught.",
        truncated=False,
        question="what is a grindstone",
    )
    assert answer == _UNCERTAIN_LINE
    assert client.complete.call_count >= 3


def test_short_content_single_llm_call(monkeypatch: pytest.MonkeyPatch) -> None:
    client = MagicMock()

    def complete_side_effect(*, messages: list[dict[str, str]], **_: object) -> str:
        if messages[0]["content"] == DRIVE_ASK_ANSWER_ALIGNMENT_PROMPT:
            return _ALIGNMENT_OK
        return "Short answer"

    client.complete.side_effect = complete_side_effect
    monkeypatch.setattr("app.assistant.flows.drive_ask.get_llm_client", lambda: client)

    answer = answer_from_file_text(
        name="Doc",
        content="small body",
        truncated=False,
        question="What is it?",
    )
    assert answer == "Short answer"
    assert client.complete.call_count == 2


def test_long_content_map_reduce(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.assistant.prompts import DRIVE_ASK_REDUCE_PROMPT

    client = MagicMock()

    def complete_side_effect(*, messages: list[dict[str, str]], **_: object) -> str:
        system = messages[0]["content"]
        if system == DRIVE_ASK_ANSWER_ALIGNMENT_PROMPT:
            return _ALIGNMENT_OK
        if system == DRIVE_ASK_CHUNK_PROMPT:
            return "- extracted fact"
        if system in (DRIVE_ASK_REDUCE_PROMPT, DRIVE_ASK_NARROW_PROMPT, DRIVE_ASK_PROMPT):
            return "Merged final answer"
        return "Merged final answer"

    client.complete.side_effect = complete_side_effect
    monkeypatch.setattr("app.assistant.flows.drive_ask.get_llm_client", lambda: client)

    content = ("lorem ipsum dolor " * 120).strip()  # well over single-shot limit
    answer = answer_from_file_text(
        name="Big",
        content=content,
        truncated=False,
        question="Explain segment three.",
    )
    assert answer == "Merged final answer"
    assert client.complete.call_count >= 2


def test_all_map_none_skips_inventing(monkeypatch: pytest.MonkeyPatch) -> None:
    client = MagicMock()

    def complete_side_effect(*, messages: list[dict[str, str]], **_: object) -> str:
        system = messages[0]["content"]
        if system == DRIVE_ASK_ANSWER_ALIGNMENT_PROMPT:
            return _ALIGNMENT_OK
        if system == DRIVE_ASK_UNCERTAIN_PROMPT:
            return _UNCERTAIN_LINE
        return "NONE"

    client.complete.side_effect = complete_side_effect
    monkeypatch.setattr("app.assistant.flows.drive_ask.get_llm_client", lambda: client)

    content = "x" * 2000
    answer = answer_from_file_text(
        name="Empty",
        content=content,
        truncated=False,
        question="What?",
    )
    assert answer == _UNCERTAIN_LINE
    assert client.complete.call_count >= 2
    assert client.complete.call_count < 20


def test_single_shot_failure_falls_back_to_chunked(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.assistant.flows.drive_ask import DriveAskLlmError
    from app.integrations.google_drive.llm_budget import DriveAskCharLimits

    calls = {"single": 0, "chunked": 0}

    def fake_single(**_kwargs: object) -> str:
        calls["single"] += 1
        raise DriveAskLlmError("too big")

    def fake_chunked(**_kwargs: object) -> str:
        calls["chunked"] += 1
        return "chunked answer"

    limits = DriveAskCharLimits(
        single_shot_chars=50_000,
        chunk_chars=500,
        reduce_max_chars=10_000,
    )
    monkeypatch.setattr(
        "app.assistant.flows.drive_ask.drive_ask_char_limits",
        lambda **_kwargs: limits,
    )
    monkeypatch.setattr("app.assistant.flows.drive_ask._answer_single_shot", fake_single)
    monkeypatch.setattr("app.assistant.flows.drive_ask._answer_chunked", fake_chunked)

    answer = answer_from_file_text(
        name="Doc",
        content="small",
        truncated=False,
        question="What?",
    )
    assert answer == "chunked answer"
    assert calls["single"] == 1
    assert calls["chunked"] == 1


def test_unavailable_message_raises_on_reduce(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.assistant.prompts import DRIVE_ASK_REDUCE_PROMPT

    client = MagicMock()

    def complete_side_effect(*, messages: list[dict[str, str]], **_: object) -> str:
        system = messages[0]["content"]
        if system == DRIVE_ASK_ANSWER_ALIGNMENT_PROMPT:
            return _ALIGNMENT_OK
        if system == DRIVE_ASK_UNCERTAIN_PROMPT:
            return _UNCERTAIN_LINE
        if system == DRIVE_ASK_REDUCE_PROMPT:
            return unavailable_message()
        return "- a fact mentioning segment three details"

    client.complete.side_effect = complete_side_effect
    monkeypatch.setattr("app.assistant.flows.drive_ask.get_llm_client", lambda: client)

    content = ("word " * 200).strip()
    with pytest.raises(DriveAskLlmError):
        answer_from_file_text(
            name="Doc",
            content=content,
            truncated=False,
            question="Explain segment three.",
        )
