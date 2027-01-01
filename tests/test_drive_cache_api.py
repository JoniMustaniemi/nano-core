from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.integrations.google_drive import replace_cache
from app.integrations.google_drive.cache_normalize import NormalizeCacheResult
from app.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def isolated_drive_cache(tmp_path, monkeypatch: pytest.MonkeyPatch):
    cache_dir = tmp_path / "drive_context"
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_NORMALIZE_BACKGROUND", "false")
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_BACKGROUND", "false")
    get_settings.cache_clear()
    yield cache_dir
    get_settings.cache_clear()


def test_put_and_get_cache(
    client: TestClient,
    isolated_drive_cache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.api.drive.assert_file_in_library_folder", lambda _file_id: None)
    monkeypatch.setattr(
        "app.api.drive.get_file_metadata",
        lambda _file_id: {
            "id": "abc1234567890",
            "name": "Notes",
            "mimeType": "text/plain",
            "size": 5,
        },
    )
    monkeypatch.setattr(
        "app.api.drive.read_file_content",
        lambda _file_id: ("Notes", "hello", False),
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.cache_jobs.normalize_drive_cache_text",
        lambda **_kwargs: NormalizeCacheResult(
            text=_kwargs["raw"],
            applied=False,
            method="failed",
        ),
    )

    response = client.put("/api/drive/cache", json={"file_id": "abc1234567890"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["file_id"] == "abc1234567890"
    assert payload["name"] == "Notes"

    response = client.get("/api/drive/cache")
    assert response.status_code == 200
    assert response.json()["name"] == "Notes"


def test_second_put_replaces_cache(
    client: TestClient,
    isolated_drive_cache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.api.drive.assert_file_in_library_folder", lambda _file_id: None)
    monkeypatch.setattr(
        "app.api.drive.get_file_metadata",
        lambda _file_id: {"id": _file_id, "name": _file_id, "mimeType": "text/plain", "size": 1},
    )
    monkeypatch.setattr(
        "app.api.drive.read_file_content",
        lambda file_id: (file_id, f"body-{file_id}", False),
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.cache_jobs.normalize_drive_cache_text",
        lambda **_kwargs: NormalizeCacheResult(
            text=_kwargs["raw"],
            applied=False,
            method="failed",
        ),
    )

    client.put("/api/drive/cache", json={"file_id": "first1234567890"})
    client.put("/api/drive/cache", json={"file_id": "second123456789"})
    response = client.get("/api/drive/cache")
    assert response.json()["file_id"] == "second123456789"


def test_get_cache_without_file_returns_404(
    client: TestClient,
    isolated_drive_cache,
) -> None:
    response = client.get("/api/drive/cache")
    assert response.status_code == 404
    assert "välimuistissa" in response.json()["detail"]


def test_delete_cache(
    client: TestClient,
    isolated_drive_cache,
) -> None:
    replace_cache(
        file_id="abc1234567890",
        name="Notes",
        mime_type="text/plain",
        content="hello",
        truncated=False,
    )
    response = client.delete("/api/drive/cache")
    assert response.status_code == 204
    assert client.get("/api/drive/cache").status_code == 404


def test_post_ask_from_cache(
    client: TestClient,
    isolated_drive_cache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flow = MagicMock()
    flow.answer_cached.return_value = "Cached answer."
    monkeypatch.setattr("app.api.drive._drive_ask_flow", flow)
    replace_cache(
        file_id="abc1234567890",
        name="Notes",
        mime_type="text/plain",
        content="hello",
        truncated=False,
    )

    response = client.post(
        "/api/drive/ask",
        json={"question": "Summarize?"},
    )
    assert response.status_code == 200
    assert response.json()["content"] == "Cached answer."
    flow.answer_cached.assert_called_once_with("Summarize?")


def test_post_ask_without_cache_returns_404(
    client: TestClient,
    isolated_drive_cache,
) -> None:
    response = client.post(
        "/api/drive/ask",
        json={"question": "Summarize?"},
    )
    assert response.status_code == 404


def test_get_library(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.api.drive.list_selectable_files",
        lambda **_kwargs: {
            "files": [
                {
                    "id": "abc1234567890",
                    "name": "Sheet",
                    "mime_type": "application/vnd.google-apps.spreadsheet",
                    "modified_time": "2026-01-01T00:00:00.000Z",
                }
            ],
            "next_page_token": "token-2",
        },
    )

    response = client.get("/api/drive/library")
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["files"]) == 1
    assert payload["files"][0]["id"] == "abc1234567890"
    assert payload["next_page_token"] == "token-2"


def test_get_cache_content(
    client: TestClient,
    isolated_drive_cache,
) -> None:
    replace_cache(
        file_id="abc1234567890",
        name="Notes",
        mime_type="text/plain",
        content="hello cache body",
        truncated=True,
    )
    response = client.get("/api/drive/cache/content")
    assert response.status_code == 200
    assert response.text == "hello cache body"
    assert response.headers["x-file-name"] == "Notes"
    assert response.headers["x-char-count"] == "16"
    assert response.headers["x-content-truncated"] == "true"


def test_get_cache_content_without_file_returns_404(
    client: TestClient,
    isolated_drive_cache,
) -> None:
    response = client.get("/api/drive/cache/content")
    assert response.status_code == 404


def test_get_cache_raw_content(
    client: TestClient,
    isolated_drive_cache,
) -> None:
    replace_cache(
        file_id="abc1234567890",
        name="Budget.pdf",
        mime_type="application/pdf",
        content="## Tidy body",
        truncated=False,
        raw_content="messy extract",
        normalization_applied=True,
    )
    raw = client.get("/api/drive/cache/raw-content")
    assert raw.status_code == 200
    assert raw.text == "messy extract"
    assert raw.headers["x-cache-layer"] == "raw"
    assert raw.headers["x-normalization-applied"] == "true"

    tidy = client.get("/api/drive/cache/content")
    assert tidy.text == "## Tidy body"


def test_get_cache_raw_content_without_file_returns_404(
    client: TestClient,
    isolated_drive_cache,
) -> None:
    response = client.get("/api/drive/cache/raw-content")
    assert response.status_code == 404


def test_put_cache_applies_normalization(
    client: TestClient,
    isolated_drive_cache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.api.drive.assert_file_in_library_folder", lambda _file_id: None)
    monkeypatch.setattr(
        "app.api.drive.get_file_metadata",
        lambda _file_id: {
            "id": "abc1234567890",
            "name": "Budget.pdf",
            "mimeType": "application/pdf",
            "size": 100,
        },
    )
    monkeypatch.setattr(
        "app.api.drive.read_pdf_text_from_drive",
        lambda _file_id: ("Budget.pdf", "raw messy text", False),
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.cache_jobs.normalize_drive_cache_text",
        lambda **_kwargs: NormalizeCacheResult(
            text="## Organized\n\nraw messy text",
            applied=True,
            method="llm_document",
        ),
    )
    response = client.put("/api/drive/cache", json={"file_id": "abc1234567890"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["normalization_pending"] is False
    assert payload["normalization_applied"] is True
    assert client.get("/api/drive/cache/content").text.startswith("## Organized")


def test_put_cache_normalization_failure_uses_raw(
    client: TestClient,
    isolated_drive_cache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.assistant.flows.drive_ask import DriveAskLlmError

    monkeypatch.setattr("app.api.drive.assert_file_in_library_folder", lambda _file_id: None)
    monkeypatch.setattr(
        "app.api.drive.get_file_metadata",
        lambda _file_id: {
            "id": "abc1234567890",
            "name": "Notes",
            "mimeType": "text/plain",
            "size": 5,
        },
    )
    monkeypatch.setattr(
        "app.api.drive.read_file_content",
        lambda _file_id: ("Notes", "raw only", False),
    )

    def fail_normalize(**_kwargs: object) -> str:
        raise DriveAskLlmError("llm down")

    monkeypatch.setattr(
        "app.integrations.google_drive.cache_jobs.normalize_drive_cache_text",
        fail_normalize,
    )

    response = client.put("/api/drive/cache", json={"file_id": "abc1234567890"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["normalization_pending"] is False
    assert payload["normalization_method"] in ("failed", "rules_only")
    assert payload.get("normalization_error")
    assert "raw" in client.get("/api/drive/cache/content").text


def test_put_cache_pdf(
    client: TestClient,
    isolated_drive_cache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.api.drive.assert_file_in_library_folder", lambda _file_id: None)
    monkeypatch.setattr(
        "app.api.drive.get_file_metadata",
        lambda _file_id: {
            "id": "pdf12345678901",
            "name": "Manual.pdf",
            "mimeType": "application/pdf",
            "size": 5000,
        },
    )
    monkeypatch.setattr(
        "app.api.drive.read_pdf_text_from_drive",
        lambda _file_id: ("Manual.pdf", "Chapter one", False),
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.cache_jobs.normalize_drive_cache_text",
        lambda **_kwargs: NormalizeCacheResult(
            text=_kwargs["raw"],
            applied=False,
            method="failed",
        ),
    )
    response = client.put("/api/drive/cache", json={"file_id": "pdf12345678901"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "Manual.pdf"
    assert payload["mime_type"] == "application/pdf"
    assert payload["text_export"] is None

    content = client.get("/api/drive/cache/content")
    assert content.status_code == 200
    assert content.text == "Chapter one"


def test_put_cache_returns_pending_when_normalize_runs_in_background(
    client: TestClient,
    isolated_drive_cache,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_NORMALIZE_BACKGROUND", "true")
    get_settings.cache_clear()
    monkeypatch.setattr("app.api.drive.assert_file_in_library_folder", lambda _file_id: None)
    monkeypatch.setattr(
        "app.api.drive.get_file_metadata",
        lambda _file_id: {
            "id": "abc1234567890",
            "name": "Notes",
            "mimeType": "text/plain",
            "size": 5,
        },
    )
    monkeypatch.setattr(
        "app.api.drive.read_file_content",
        lambda _file_id: ("Notes", "hello", False),
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.cache_jobs.normalize_drive_cache_text",
        lambda **_kwargs: NormalizeCacheResult(
            text=_kwargs["raw"],
            applied=False,
            method="failed",
        ),
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.cache_jobs.run_background",
        lambda _fn, **_: MagicMock(),
    )

    response = client.put("/api/drive/cache", json={"file_id": "abc1234567890"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["normalization_pending"] is True
    assert payload["normalization_applied"] is False


def test_export_pdf_as_txt_returns_410(client: TestClient) -> None:
    response = client.post("/api/drive/files/pdf12345678901/export-txt")
    assert response.status_code == 410
