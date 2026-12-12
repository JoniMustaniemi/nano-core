from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.integrations.google_drive.listing import (
    GoogleDriveFileNotInLibraryFolderError,
    GoogleDriveLibraryFolderNotFoundError,
    assert_file_in_library_folder,
    clear_library_folder_cache,
    list_selectable_files,
)


@pytest.fixture(autouse=True)
def _clear_folder_cache() -> None:
    clear_library_folder_cache()
    yield
    clear_library_folder_cache()


def test_list_selectable_files_adds_folder_parent_to_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_LIBRARY_FOLDER_ID", "folder-abc")
    from app.config import get_settings

    get_settings.cache_clear()
    clear_library_folder_cache()

    service = MagicMock()
    files_api = MagicMock()
    service.files.return_value = files_api
    list_request = MagicMock()
    files_api.list.return_value = list_request
    list_request.execute.return_value = {"files": []}

    monkeypatch.setattr(
        "app.integrations.google_drive.listing.get_drive_service",
        lambda: service,
    )

    list_selectable_files(page_size=25)

    _, kwargs = files_api.list.call_args
    query = kwargs["q"]
    assert "'folder-abc' in parents" in query
    assert "trashed=false" in query
    assert "application/vnd.google-apps.document" in query


def test_list_selectable_files_resolves_folder_by_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_LIBRARY_FOLDER_ID", "")
    monkeypatch.setenv("GOOGLE_DRIVE_LIBRARY_FOLDER_NAME", "Nano")
    from app.config import get_settings

    get_settings.cache_clear()
    clear_library_folder_cache()

    service = MagicMock()
    files_api = MagicMock()
    service.files.return_value = files_api

    folder_list = MagicMock()
    file_list = MagicMock()
    files_api.list.side_effect = [folder_list, file_list]
    folder_list.execute.return_value = {"files": [{"id": "nano-folder-id"}]}
    file_list.execute.return_value = {"files": []}

    monkeypatch.setattr(
        "app.integrations.google_drive.listing.get_drive_service",
        lambda: service,
    )

    list_selectable_files()

    folder_call = files_api.list.call_args_list[0].kwargs
    assert "name='Nano'" in folder_call["q"]
    file_call = files_api.list.call_args_list[1].kwargs
    assert "'nano-folder-id' in parents" in file_call["q"]


def test_assert_file_in_library_folder_rejects_outside_parent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_LIBRARY_FOLDER_ID", "nano-folder-id")
    from app.config import get_settings

    get_settings.cache_clear()
    clear_library_folder_cache()

    service = MagicMock()
    files_api = MagicMock()
    service.files.return_value = files_api
    get_request = MagicMock()
    files_api.get.return_value = get_request
    get_request.execute.return_value = {"parents": ["other-folder"]}

    monkeypatch.setattr(
        "app.integrations.google_drive.listing.get_drive_service",
        lambda: service,
    )

    with pytest.raises(GoogleDriveFileNotInLibraryFolderError, match="Nano"):
        assert_file_in_library_folder("file-123")


def test_resolving_missing_folder_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_LIBRARY_FOLDER_ID", "")
    monkeypatch.setenv("GOOGLE_DRIVE_LIBRARY_FOLDER_NAME", "Nano")
    from app.config import get_settings

    get_settings.cache_clear()
    clear_library_folder_cache()

    service = MagicMock()
    files_api = MagicMock()
    service.files.return_value = files_api
    list_request = MagicMock()
    files_api.list.return_value = list_request
    list_request.execute.return_value = {"files": []}

    monkeypatch.setattr(
        "app.integrations.google_drive.listing.get_drive_service",
        lambda: service,
    )

    with pytest.raises(GoogleDriveLibraryFolderNotFoundError, match="Nano"):
        list_selectable_files()
