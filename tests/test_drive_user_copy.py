from __future__ import annotations

import pytest

from app.config import get_settings
from app.integrations.google_drive.user_copy import drive_user_text


@pytest.fixture(autouse=True)
def default_fi_locale(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOOGLE_DRIVE_LOCALE", raising=False)
    get_settings.cache_clear()


def test_default_locale_finnish_strings() -> None:
    assert get_settings().google_drive_locale == "fi"
    assert "Kielimalli" in drive_user_text("llm_failure")
    assert "välimuistissa" in drive_user_text("no_cache")


def test_english_locale_for_api_copy(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_LOCALE", "en")
    get_settings.cache_clear()
    # LLM answers follow the question language; only static API copy follows locale.
    assert "No Drive file cached" in drive_user_text("no_cache")
    assert "language model" in drive_user_text("llm_failure").lower()
