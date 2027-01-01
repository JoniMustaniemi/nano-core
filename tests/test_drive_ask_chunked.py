from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.assistant.flows.drive_ask import (
    DriveAskLlmError,
    answer_from_file_text,
)
from app.config import get_settings
from app.llm.providers.shared import unavailable_message


@pytest.fixture(autouse=True)
def small_chunks(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_SINGLE_SHOT_CHARS", "600")
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_CHUNK_CHARS", "500")
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_CHUNK_OVERLAP", "50")
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_MAX_CHUNKS", "12")
    get_settings.cache_clear()
    monkeypatch.setattr(
        "app.integrations.google_drive.llm_budget.effective_context_tokens",
        lambda: 32_768,
    )


def test_short_content_single_llm_call(monkeypatch: pytest.MonkeyPatch) -> None:
    client = MagicMock()
    client.complete.return_value = "Short answer"
    monkeypatch.setattr("app.assistant.flows.drive_ask.get_llm_client", lambda: client)

    answer = answer_from_file_text(
        name="Doc",
        content="small body",
        truncated=False,
        question="What is it?",
    )
    assert answer == "Short answer"
    assert client.complete.call_count == 1


def test_long_content_map_reduce(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.assistant.prompts import DRIVE_ASK_REDUCE_PROMPT

    client = MagicMock()

    def complete_side_effect(*, messages: list[dict[str, str]], **_: object) -> str:
        system = messages[0]["content"]
        if system == DRIVE_ASK_REDUCE_PROMPT:
            return "Merged final answer"
        return "- extracted fact"

    client.complete.side_effect = complete_side_effect
    monkeypatch.setattr("app.assistant.flows.drive_ask.get_llm_client", lambda: client)

    content = ("segment " * 120).strip()  # well over single-shot limit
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
    client.complete.return_value = "NONE"
    monkeypatch.setattr("app.assistant.flows.drive_ask.get_llm_client", lambda: client)

    content = "x" * 2000
    answer = answer_from_file_text(
        name="Empty",
        content=content,
        truncated=False,
        question="What?",
    )
    assert "löytänyt" in answer.lower()
    assert client.complete.call_count >= 1
    assert client.complete.call_count < 10  # no reduce when no notes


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
        if messages[0]["content"] == DRIVE_ASK_REDUCE_PROMPT:
            return unavailable_message()
        return "- a fact"

    client.complete.side_effect = complete_side_effect
    monkeypatch.setattr("app.assistant.flows.drive_ask.get_llm_client", lambda: client)

    content = ("word " * 200).strip()
    with pytest.raises(DriveAskLlmError):
        answer_from_file_text(
            name="Doc",
            content=content,
            truncated=False,
            question="Q?",
        )
