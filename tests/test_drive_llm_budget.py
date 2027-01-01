from __future__ import annotations

import pytest

from app.integrations.google_drive.llm_budget import (
    drive_ask_char_limits,
    drive_normalize_char_limits,
)


@pytest.fixture(autouse=True)
def clear_settings_cache() -> None:
    from app.config import get_settings

    get_settings.cache_clear()


def test_drive_ask_limits_cap_to_small_context(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_SINGLE_SHOT_CHARS", "6000")
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_CHUNK_CHARS", "3500")
    from app.config import get_settings

    get_settings.cache_clear()

    monkeypatch.setattr(
        "app.integrations.google_drive.llm_budget.effective_context_tokens",
        lambda: 2048,
    )

    limits = drive_ask_char_limits(
        kind="default",
        question="Paljonko sähkö?",
        name="Budget.pdf",
        max_output_tokens=512,
    )
    assert limits.single_shot_chars < 6000
    assert limits.chunk_chars <= 3500
    assert limits.chunk_chars >= 500


def test_drive_normalize_limits_respect_env_ceiling(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_NORMALIZE_SINGLE_SHOT_CHARS", "6000")
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_NORMALIZE_CHUNK_CHARS", "3000")
    from app.config import get_settings

    get_settings.cache_clear()

    monkeypatch.setattr(
        "app.integrations.google_drive.llm_budget.effective_context_tokens",
        lambda: 32768,
    )

    limits = drive_normalize_char_limits(name="Budget.pdf", max_output_tokens=2048)
    assert limits.single_shot_chars == 6000
    assert limits.chunk_chars == 3000
