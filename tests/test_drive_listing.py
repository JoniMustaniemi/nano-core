from __future__ import annotations

from app.integrations.google_drive.listing import is_listable_drive_file_name


def test_listable_drive_name_requires_non_empty() -> None:
    assert is_listable_drive_file_name("Notes")
    assert not is_listable_drive_file_name("")
    assert not is_listable_drive_file_name("   ")


def test_listable_drive_name_rejects_untitled_placeholders() -> None:
    assert not is_listable_drive_file_name("nimetön asiakirja")
    assert not is_listable_drive_file_name("Nimetön asiakirja")
    assert not is_listable_drive_file_name("Untitled document")
    assert not is_listable_drive_file_name("nimetön laskentataulukko")
