from __future__ import annotations

import pytest

from app.config import get_settings
from app.integrations.google_drive.context_store import (
    DriveCacheMissingError,
    cache_exists,
    clear_cache,
    load_cache_meta,
    load_cache_text,
    replace_cache,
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
