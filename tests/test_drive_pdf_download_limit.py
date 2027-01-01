from __future__ import annotations

import pytest

from app.integrations.google_drive.client import GoogleDriveBinaryNotSupportedError
from app.integrations.google_drive.pdf_export import read_pdf_text_from_drive


def test_read_pdf_rejects_truncated_download(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export.get_file_metadata",
        lambda _file_id: {
            "id": "pdf1",
            "name": "Big.pdf",
            "mimeType": "application/pdf",
            "size": 5_000_000,
        },
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export._max_pdf_download_bytes",
        lambda: 1_000_000,
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export._download_media",
        lambda _file_id, _limit: (b"%PDF-truncated", True),
    )

    with pytest.raises(GoogleDriveBinaryNotSupportedError, match="download limit"):
        read_pdf_text_from_drive("pdf1")


def test_read_pdf_rejects_metadata_size_over_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export.get_file_metadata",
        lambda _file_id: {
            "id": "pdf1",
            "name": "Huge.pdf",
            "mimeType": "application/pdf",
            "size": 25_000_000,
        },
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export._max_pdf_download_bytes",
        lambda: 20_000_000,
    )

    with pytest.raises(GoogleDriveBinaryNotSupportedError, match="larger than the download limit"):
        read_pdf_text_from_drive("pdf1")
