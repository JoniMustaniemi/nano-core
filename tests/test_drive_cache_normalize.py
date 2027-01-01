from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.assistant.flows.drive_ask import DriveAskLlmError
from app.config import get_settings
from app.integrations.google_drive.cache_normalize import (
    normalize_drive_cache_text,
)
from app.integrations.google_drive.context_store import load_cache_raw_text, replace_cache


@pytest.fixture(autouse=True)
def drive_large_llm_context(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "app.integrations.google_drive.llm_budget.effective_context_tokens",
        lambda: 32_768,
    )


def test_normalize_single_shot(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_NORMALIZE_ENABLED", "true")
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_NORMALIZE_SINGLE_SHOT_CHARS", "50000")
    get_settings.cache_clear()

    client = MagicMock()
    client.complete.return_value = "## Section\n\n- Item: 1 €"

    monkeypatch.setattr(
        "app.integrations.google_drive.cache_normalize.get_llm_client",
        lambda: client,
    )

    result = normalize_drive_cache_text(name="Budget.pdf", raw="messy 1 € text")
    assert result.text == "## Section\n\n- Item: 1 €"
    assert result.method == "llm_document"
    assert client.complete.call_count >= 1


def test_normalize_uses_chunks_when_text_exceeds_single_shot_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_NORMALIZE_ENABLED", "true")
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_NORMALIZE_SINGLE_SHOT_CHARS", "600")
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_NORMALIZE_CHUNK_CHARS", "500")
    get_settings.cache_clear()

    client = MagicMock()
    client.complete.return_value = "## chunk ok\n\n- row: 1 €"

    monkeypatch.setattr(
        "app.integrations.google_drive.cache_normalize.get_llm_client",
        lambda: client,
    )

    raw = "x" * 1200
    result = normalize_drive_cache_text(name="Big.pdf", raw=raw)
    assert "chunk ok" in result.text or "Part" in result.text
    assert client.complete.call_count >= 2


def test_normalize_single_shot_failure_falls_back_to_chunks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_NORMALIZE_ENABLED", "true")
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_NORMALIZE_SINGLE_SHOT_CHARS", "50000")
    get_settings.cache_clear()

    calls = {"single": 0, "chunked": 0}

    def fake_single(**_kwargs: object) -> str:
        calls["single"] += 1
        raise DriveAskLlmError("too big")

    def fake_chunked(**_kwargs: object) -> str:
        calls["chunked"] += 1
        return "## merged chunks\n\n" + ("- a: 1 €\n" * 80)

    monkeypatch.setattr(
        "app.integrations.google_drive.cache_normalize._normalize_single_shot",
        fake_single,
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.cache_normalize._normalize_chunked",
        fake_chunked,
    )

    result = normalize_drive_cache_text(name="Budget.pdf", raw="a" * 500)
    assert "## merged chunks" in result.text
    assert calls["single"] >= 1
    assert calls["chunked"] >= 1


def test_normalize_disabled_returns_raw(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_NORMALIZE_ENABLED", "false")
    get_settings.cache_clear()

    called = False

    def fail_client() -> MagicMock:
        nonlocal called
        called = True
        return MagicMock()

    monkeypatch.setattr(
        "app.integrations.google_drive.cache_normalize.get_llm_client",
        fail_client,
    )

    raw = "keep as-is"
    result = normalize_drive_cache_text(name="Doc", raw=raw)
    assert result.text == raw
    assert result.method == "disabled"
    assert called is False


def test_replace_cache_stores_raw_and_normalized(
    tmp_path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache_dir = tmp_path / "drive_context"
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_DIR", str(cache_dir))
    get_settings.cache_clear()

    replace_cache(
        file_id="abc1234567890",
        name="Budget.pdf",
        mime_type="application/pdf",
        content="## tidy",
        raw_content="messy raw",
        truncated=False,
        normalization_applied=True,
    )

    assert (cache_dir / "content.txt").read_text(encoding="utf-8") == "## tidy"
    assert load_cache_raw_text() == "messy raw"
