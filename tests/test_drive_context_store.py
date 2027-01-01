from __future__ import annotations

import pytest

from app.config import get_settings
from app.integrations.google_drive.context_store import (
    DriveCacheMissingError,
    DriveCacheStaleError,
    cache_exists,
    clear_cache,
    finish_cache_normalization,
    load_cache_meta,
    load_cache_text,
    replace_cache,
    update_cache_normalization_progress,
)


@pytest.fixture
def isolated_drive_cache(tmp_path, monkeypatch: pytest.MonkeyPatch):
    cache_dir = tmp_path / "drive_context"
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_DIR", str(cache_dir))
    get_settings.cache_clear()
    yield cache_dir
    get_settings.cache_clear()


def test_replace_and_load_cache(isolated_drive_cache) -> None:
    meta = replace_cache(
        file_id="abc1234567890",
        name="Notes",
        mime_type="text/plain",
        content="hello",
        truncated=False,
    )
    assert meta.file_id == "abc1234567890"
    assert cache_exists()
    loaded = load_cache_meta()
    assert loaded.name == "Notes"
    name, content, truncated = load_cache_text()
    assert name == "Notes"
    assert content == "hello"
    assert truncated is False


def test_replace_clears_previous_cache(isolated_drive_cache) -> None:
    replace_cache(
        file_id="first123456789",
        name="First",
        mime_type="text/plain",
        content="first",
        truncated=False,
    )
    replace_cache(
        file_id="second12345678",
        name="Second",
        mime_type="text/plain",
        content="second",
        truncated=True,
    )
    meta = load_cache_meta()
    assert meta.file_id == "second12345678"
    assert meta.truncated is True
    _, content, _ = load_cache_text()
    assert content == "second"


def test_load_cache_missing_raises(isolated_drive_cache) -> None:
    with pytest.raises(DriveCacheMissingError):
        load_cache_meta()


def test_update_cache_normalization_progress_while_pending(isolated_drive_cache) -> None:
    meta = replace_cache(
        file_id="abc1234567890",
        name="Notes",
        mime_type="text/plain",
        content="raw",
        truncated=False,
        normalization_pending=True,
    )
    updated = update_cache_normalization_progress(
        file_id=meta.file_id,
        cached_at=meta.cached_at,
        phase="model_chunks",
        step=2,
        total=5,
    )
    assert updated.normalization_phase == "model_chunks"
    assert updated.normalization_step == 2
    assert updated.normalization_total == 5
    loaded = load_cache_meta()
    assert loaded.normalization_step == 2


def test_update_cache_normalization_progress_stale(isolated_drive_cache) -> None:
    meta = replace_cache(
        file_id="abc1234567890",
        name="Notes",
        mime_type="text/plain",
        content="raw",
        truncated=False,
        normalization_pending=True,
    )
    replace_cache(
        file_id="other123456789",
        name="Other",
        mime_type="text/plain",
        content="x",
        truncated=False,
    )
    with pytest.raises(DriveCacheStaleError):
        update_cache_normalization_progress(
            file_id=meta.file_id,
            cached_at=meta.cached_at,
            phase="preparse",
        )


def test_finish_cache_normalization_updates_content(isolated_drive_cache) -> None:
    meta = replace_cache(
        file_id="abc1234567890",
        name="Budget.pdf",
        mime_type="application/pdf",
        content="raw",
        truncated=False,
        raw_content="raw",
        normalization_pending=True,
    )
    updated = finish_cache_normalization(
        file_id=meta.file_id,
        cached_at=meta.cached_at,
        content="## Tidy",
        normalization_applied=True,
    )
    assert updated.normalization_pending is False
    assert updated.normalization_applied is True
    _, content, _ = load_cache_text()
    assert content == "## Tidy"


def test_finish_cache_normalization_stale_after_replace(isolated_drive_cache) -> None:
    meta = replace_cache(
        file_id="abc1234567890",
        name="First",
        mime_type="text/plain",
        content="raw",
        truncated=False,
        normalization_pending=True,
    )
    replace_cache(
        file_id="other123456789",
        name="Other",
        mime_type="text/plain",
        content="other",
        truncated=False,
    )
    with pytest.raises(DriveCacheStaleError):
        finish_cache_normalization(
            file_id=meta.file_id,
            cached_at=meta.cached_at,
            content="## Tidy",
            normalization_applied=True,
        )


def test_clear_cache_idempotent(isolated_drive_cache) -> None:
    replace_cache(
        file_id="abc1234567890",
        name="Notes",
        mime_type="text/plain",
        content="hello",
        truncated=False,
    )
    clear_cache()
    assert not cache_exists()
    clear_cache()
