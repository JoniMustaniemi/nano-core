from __future__ import annotations

import pytest

from app.integrations.google_drive.pdf_export import (
    export_pdf_to_library_text,
    sidecar_text_name_for_pdf,
)


def test_sidecar_text_name_for_pdf() -> None:
    assert sidecar_text_name_for_pdf("Report.PDF") == "Report.txt"
    assert sidecar_text_name_for_pdf("notes.pdf") == "notes.txt"
    assert sidecar_text_name_for_pdf("scan") == "scan.txt"


def test_export_pdf_to_library_text_writes_sidecar(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export.assert_file_in_library_folder",
        lambda _file_id: None,
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export.get_file_metadata",
        lambda _file_id: {
            "id": "pdf1",
            "name": "Manual.pdf",
            "mimeType": "application/pdf",
        },
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export._download_media",
        lambda _file_id, _limit: (b"%PDF-body", False),
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export.extract_pdf_text",
        lambda _data: "Chapter one",
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export.library_folder_id",
        lambda: "folder-nano",
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export.find_plain_text_file_in_folder",
        lambda **_kwargs: None,
    )

    created_ids: list[str] = []

    def fake_upsert(**kwargs: object) -> tuple[str, bool]:
        created_ids.append(str(kwargs.get("name")))
        return "txt-new", True

    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export.upsert_plain_text_file_in_folder",
        fake_upsert,
    )

    result = export_pdf_to_library_text("pdf1")
    assert result.text == "Chapter one"
    assert result.text_file_name == "Manual.txt"
    assert result.text_file_id == "txt-new"
    assert result.text_file_created is True
    assert created_ids == ["Manual.txt"]
