from __future__ import annotations

from app.assistant.prompts import DRIVE_CACHE_NORMALIZE_PROMPT


def test_normalize_prompt_requires_query_friendly_layout() -> None:
    lowered = DRIVE_CACHE_NORMALIZE_PROMPT.casefold()
    assert "label: value" in lowered
    assert "bullets" in lowered or "- bullets" in lowered
    assert "markdown pipes" in lowered or "pipes" in lowered
    assert "do not use em dashes" in lowered or "u+2014" in lowered
    assert "yhteensä" not in lowered
