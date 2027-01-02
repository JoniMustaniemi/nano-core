from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.assistant.flows.drive_ask import answer_from_file_text
from app.assistant.prompts import (
    DRIVE_ASK_ANSWER_ALIGNMENT_PROMPT,
    DRIVE_ASK_NARROW_PROMPT,
    DRIVE_ASK_SUMMARY_PROMPT,
)
from app.config import get_settings

_ALIGNMENT_OK = '{"answers_question": true, "grounded_in_source": true, "problems": [], "unsupported_claims": []}'
FIXTURE = Path(__file__).parent / "fixtures" / "drive_mess_master.txt"


@pytest.fixture(autouse=True)
def clear_settings_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_QUESTION_FOCUS", "false")
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_SINGLE_SHOT_CHARS", "50000")
    get_settings.cache_clear()
    monkeypatch.setattr(
        "app.integrations.google_drive.llm_budget.effective_context_tokens",
        lambda: 32_768,
    )


def test_summary_question_uses_summary_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    client = MagicMock()
    long_answer = (
        "Dokumentti kuvaa siivousjärjestyksen. "
        "Siinä on huonekohtaiset osiot keittiöstä ja olohuoneesta. "
        "Keskeiset asiat sisältävät listan tehtävistä."
    )
    client.complete.return_value = long_answer
    monkeypatch.setattr("app.assistant.flows.drive_ask.get_llm_client", lambda: client)

    content = FIXTURE.read_text(encoding="utf-8")
    answer = answer_from_file_text(
        name="Mess Master",
        content=content,
        truncated=False,
        question="mitä tämä dokumentti sisältää?",
    )
    assert len(answer) >= 120
    assert client.complete.call_count >= 1
    first_messages = (
        client.complete.call_args_list[0].kwargs.get("messages")
        or client.complete.call_args_list[0].args[0]
    )
    assert first_messages[0]["content"] == DRIVE_ASK_SUMMARY_PROMPT


def test_summary_retry_on_short_first_response(monkeypatch: pytest.MonkeyPatch) -> None:
    client = MagicMock()
    expanded = (
        "Dokumentin tarkoitus on kuvata siivousrutiinit. "
        "Rakenne jakautuu huoneisiin kuten keittiö ja olohuone. "
        "Keskeisiä kohtia ovat lista ja tehtävien määrä."
    )

    def side_effect(*, messages: list[dict[str, str]], **_: object) -> str:
        system = messages[0]["content"]
        if system == DRIVE_ASK_ANSWER_ALIGNMENT_PROMPT:
            return _ALIGNMENT_OK
        if system == DRIVE_ASK_NARROW_PROMPT:
            return expanded
        if any(
            "Expand the answer" in m.get("content", "") for m in messages if m.get("role") == "user"
        ):
            return expanded
        return "Lyhyt."

    client.complete.side_effect = side_effect
    monkeypatch.setattr("app.assistant.flows.drive_ask.get_llm_client", lambda: client)

    content = FIXTURE.read_text(encoding="utf-8")
    answer = answer_from_file_text(
        name="Mess Master",
        content=content,
        truncated=False,
        question="mitä tämä dokumentti sisältää?",
    )
    assert answer == expanded
    assert client.complete.call_count >= 3


def test_narrow_count_uses_lower_temperature(monkeypatch: pytest.MonkeyPatch) -> None:
    client = MagicMock()
    client.complete.return_value = "Listalla on 34 työpaikkaa."
    monkeypatch.setattr("app.assistant.flows.drive_ask.get_llm_client", lambda: client)

    answer = answer_from_file_text(
        name="TYÖNHAKU",
        content="Työpaikat:\n1. Dev\n2. QA\n" + "rivi\n" * 5,
        truncated=False,
        question="kuinka monta työpaikkaa on listattuna?",
    )
    assert "34" in answer
    assert client.complete.call_count >= 1
    kwargs = client.complete.call_args_list[0].kwargs
    assert kwargs.get("temperature") == get_settings().google_drive_ask_factual_temperature
