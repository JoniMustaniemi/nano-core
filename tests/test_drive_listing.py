from __future__ import annotations

from app.integrations.google_drive.listing import (
    _filter_pdf_sidecar_text_files,
    is_listable_drive_file_name,
)


def test_listable_drive_name_requires_non_empty() -> None:
    assert is_listable_drive_file_name("Notes")
    assert not is_listable_drive_file_name("")
    assert not is_listable_drive_file_name("   ")


def test_filter_pdf_sidecar_text_hides_matching_txt() -> None:
    files = [
        {
            "id": "pdf1",
            "name": "Omakoti_budjetti_2026.pdf",
            "mime_type": "application/pdf",
            "modified_time": "",
        },
        {
            "id": "txt1",
            "name": "Omakoti_budjetti_2026.txt",
            "mime_type": "text/plain",
            "modified_time": "",
        },
        {
            "id": "txt2",
            "name": "notes.txt",
            "mime_type": "text/plain",
            "modified_time": "",
        },
    ]
    filtered = _filter_pdf_sidecar_text_files(files)
    names = {item["name"] for item in filtered}
    assert "Omakoti_budjetti_2026.pdf" in names
    assert "notes.txt" in names
    assert "Omakoti_budjetti_2026.txt" not in names


def test_listable_drive_name_rejects_untitled_placeholders() -> None:
    assert not is_listable_drive_file_name("nimetön asiakirja")
    assert not is_listable_drive_file_name("Nimetön asiakirja")
    assert not is_listable_drive_file_name("Untitled document")
    assert not is_listable_drive_file_name("nimetön laskentataulukko")
