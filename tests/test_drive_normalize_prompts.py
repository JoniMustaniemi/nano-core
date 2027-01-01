from __future__ import annotations

from app.assistant.prompts import DRIVE_CACHE_NORMALIZE_PROMPT


def test_normalize_prompt_requires_query_friendly_tables() -> None:
    lowered = DRIVE_CACHE_NORMALIZE_PROMPT.casefold()
    assert "markdown table" in lowered
    assert "one logical line item" in lowered
    assert "yhteensä" in lowered
