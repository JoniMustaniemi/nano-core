from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.integrations.google_drive import read_file_content
from app.integrations.google_drive.pdf_export import read_pdf_text_from_drive


def test_read_file_content_pdf_uses_read_not_library_export(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = MagicMock()
    service.files().get().execute.return_value = {
        "id": "pdf1",
        "name": "Spec.pdf",
        "mimeType": "application/pdf",
    }
    monkeypatch.setattr(
        "app.integrations.google_drive.client.get_drive_service",
        lambda: service,
    )

    called: list[str] = []

    def fake_read(pdf_file_id: str) -> tuple[str, str, bool]:
        called.append(pdf_file_id)
        return "Spec.pdf", "body", False

    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export.read_pdf_text_from_drive",
        fake_read,
    )

    name, content, truncated = read_file_content("pdf1")
    assert called == ["pdf1"]
    assert name == "Spec.pdf"
    assert content == "body"
    assert truncated is False


def test_read_pdf_text_from_drive_no_library_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export.get_file_metadata",
        lambda _file_id: {
            "id": "pdf1",
            "name": "Remote.pdf",
            "mimeType": "application/pdf",
        },
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export._download_media",
        lambda _file_id, _limit: (b"%PDF", False),
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export.extract_pdf_text",
        lambda _data: "Remote text",
    )

    def fail_if_library_check(_file_id: str) -> None:
        raise AssertionError("read_pdf_text_from_drive must not require the Nano folder")

    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export.assert_file_in_library_folder",
        fail_if_library_check,
    )

    name, text, truncated = read_pdf_text_from_drive("pdf1")
    assert name == "Remote.pdf"
    assert text == "Remote text"
    assert truncated is False
