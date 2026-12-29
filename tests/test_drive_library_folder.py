from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.integrations.google_drive.listing import (
    NANO_LIBRARY_FOLDER_NAME,
    GoogleDriveFileNotInLibraryFolderError,
    GoogleDriveLibraryFolderNotFoundError,
    assert_file_in_library_folder,
    clear_library_folder_cache,
    list_selectable_files,
)

pytestmark = pytest.mark.drive_library_folder


@pytest.fixture(autouse=True)
def _clear_folder_cache() -> None:
    clear_library_folder_cache()
    yield
    clear_library_folder_cache()


def test_list_selectable_files_scopes_to_nano_folder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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

    list_selectable_files(page_size=25)

    folder_call = files_api.list.call_args_list[0].kwargs
    assert f"name='{NANO_LIBRARY_FOLDER_NAME}'" in folder_call["q"]
    file_call = files_api.list.call_args_list[1].kwargs
    assert "'nano-folder-id' in parents" in file_call["q"]
    assert "trashed=false" in file_call["q"]
    assert "application/vnd.google-apps.document" in file_call["q"]
    assert "application/pdf" in file_call["q"]


def test_assert_file_in_library_folder_rejects_outside_parent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = MagicMock()
    files_api = MagicMock()
    service.files.return_value = files_api

    folder_list = MagicMock()
    get_request = MagicMock()
    files_api.list.return_value = folder_list
    files_api.get.return_value = get_request
    folder_list.execute.return_value = {"files": [{"id": "nano-folder-id"}]}
    get_request.execute.return_value = {"parents": ["other-folder"]}

    monkeypatch.setattr(
        "app.integrations.google_drive.listing.get_drive_service",
        lambda: service,
    )
    clear_library_folder_cache()

    with pytest.raises(GoogleDriveFileNotInLibraryFolderError, match=NANO_LIBRARY_FOLDER_NAME):
        assert_file_in_library_folder("file-123")


def test_resolving_missing_nano_folder_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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

    with pytest.raises(GoogleDriveLibraryFolderNotFoundError, match=NANO_LIBRARY_FOLDER_NAME):
        list_selectable_files()
