from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest

from app.assistant.flows.drive_ask import (
    _filter_chunk_notes,
    answer_from_file_text,
)
from app.assistant.flows.drive_ask_quality import (
    answer_fails_deterministic_grounding,
    answer_has_unsourced_urls,
)
from app.assistant.prompts import (
    DRIVE_ASK_ANSWER_ALIGNMENT_PROMPT,
    DRIVE_ASK_REDUCE_PROMPT,
    DRIVE_ASK_UNCERTAIN_PROMPT,
)
from app.config import get_settings

_ENCHANTING = (
    "ENCHANTING\n"
    "Enchanting applies magic effects to armor and weapons.\n"
    "To create an enchanted item you need a learned enchantment, a filled soul gem, "
    "and an equipable item with no enchantment.\n"
    "Learn enchantments by destroying enchanted items at an Arcane Enchanter.\n"
    "Use Soul Trap to fill empty soul gems.\n"
)
_XBOX = (
    "Xbox Live family settings help parents manage mature content.\n"
    "Visit www.xbox.com/familysettings for more information.\n"
)
_MISHAP = (
    "Use Soul Trap to destroy gear and learn enchants. "
    "Equip the result with a filled soul gem. "
    "See www.xbox.com/familysettings for parental controls."
)
_GROUNDED_SHORT = (
    "Learn enchantments at an Arcane Enchanter by disenchanting enchanted items. "
    "Create new enchants with a learned effect, a filled soul gem, and plain gear."
)
_ALIGNMENT_OK = json.dumps(
    {
        "answers_question": True,
        "grounded_in_source": True,
        "problems": [],
        "unsupported_claims": [],
    }
)
_UNCERTAIN_LINE = "The file declines to illuminate that topic."


@pytest.fixture(autouse=True)
def grounding_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_GROUNDING", "true")
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_QUESTION_FOCUS", "false")
    get_settings.cache_clear()


def test_answer_has_unsourced_urls() -> None:
    excerpt = _ENCHANTING
    assert answer_has_unsourced_urls(_MISHAP, excerpt)
    assert not answer_has_unsourced_urls(_GROUNDED_SHORT, excerpt)


def test_filter_chunk_notes_drops_xbox_keeps_enchanting() -> None:
    body = _XBOX + ("\n" * 5) + _ENCHANTING
    notes = [
        "- parental controls on Xbox Live",
        "- filled soul gem and Arcane Enchanter for enchanting",
    ]
    kept = _filter_chunk_notes(
        notes,
        lookup_question="help me try enchanting",
        content=body,
    )
    assert any("Arcane" in note for note in kept)
    assert not any("Xbox" in note for note in kept)


def test_mishap_coerced_when_alignment_flags_ungrounded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = MagicMock()
    judge_fail = json.dumps(
        {
            "answers_question": True,
            "grounded_in_source": False,
            "problems": ["Wrong soul gem and Soul Trap usage."],
            "unsupported_claims": ["Soul Trap destroys items to learn enchants"],
        }
    )

    alignment_calls = {"count": 0}

    def complete_side_effect(*, messages: list[dict[str, str]], **_: object) -> str:
        system = messages[0]["content"]
        if system == DRIVE_ASK_ANSWER_ALIGNMENT_PROMPT:
            alignment_calls["count"] += 1
            if alignment_calls["count"] <= 2:
                return judge_fail
            return _ALIGNMENT_OK
        if system == DRIVE_ASK_UNCERTAIN_PROMPT:
            return _UNCERTAIN_LINE
        if system == DRIVE_ASK_REDUCE_PROMPT:
            return _MISHAP
        return _GROUNDED_SHORT

    client.complete.side_effect = complete_side_effect
    monkeypatch.setattr("app.assistant.flows.drive_ask.get_llm_client", lambda: client)

    monkeypatch.setenv("GOOGLE_DRIVE_ASK_SINGLE_SHOT_CHARS", "600")
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_CHUNK_CHARS", "500")
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_CHUNK_OVERLAP", "40")
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_MAX_CHUNKS", "8")
    get_settings.cache_clear()
    monkeypatch.setattr(
        "app.integrations.google_drive.llm_budget.effective_context_tokens",
        lambda: 32_768,
    )

    content = (_XBOX + "\n") * 40 + _ENCHANTING + ("\n" + _XBOX) * 40
    answer = answer_from_file_text(
        name="SkyrimManual",
        content=content,
        truncated=False,
        question="I want to try enchanting, can you help?",
    )
    assert _MISHAP not in answer
    assert "www.xbox.com/familysettings" not in answer


def test_deterministic_grounding_flags_xbox_url_in_answer() -> None:
    assert answer_fails_deterministic_grounding(
        _MISHAP,
        _ENCHANTING,
        "enchanting help",
    )
