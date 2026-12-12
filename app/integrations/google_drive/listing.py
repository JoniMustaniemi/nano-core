from __future__ import annotations

from functools import lru_cache
from typing import Any

from googleapiclient.errors import HttpError

from app.config import get_settings
from app.integrations.google_drive.auth import get_drive_service
from app.integrations.google_drive.client import GoogleDriveNotFoundError, _raise_for_http_error


class GoogleDriveLibraryFolderNotFoundError(RuntimeError):
    """Configured library folder is missing in Drive."""


class GoogleDriveFileNotInLibraryFolderError(RuntimeError):
    """File is outside the configured Nano library folder."""


_UNLISTABLE_DRIVE_NAMES = frozenset(
    {
        "nimetön asiakirja",
        "nimetön laskentataulukko",
        "nimetön esitys",
        "untitled document",
        "untitled spreadsheet",
        "untitled presentation",
    }
)


def is_listable_drive_file_name(name: object) -> bool:
    """Return False for blank names and Google default untitled placeholders."""
    text = str(name or "").strip()
    if not text:
        return False
    return text.casefold() not in _UNLISTABLE_DRIVE_NAMES


_SELECTABLE_FILES_MIME_QUERY = (
    "mimeType='application/vnd.google-apps.document' or "
    "mimeType='application/vnd.google-apps.spreadsheet' or "
    "mimeType='application/vnd.google-apps.presentation' or "
    "mimeType contains 'text/' or "
    "mimeType='application/json' or "
    "mimeType='application/xml'"
)

_FOLDER_MIME = "application/vnd.google-apps.folder"


def _escape_drive_query_literal(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def _library_folder_settings() -> tuple[str, str]:
    settings = get_settings()
    return (
        settings.google_drive_library_folder_id.strip(),
        settings.google_drive_library_folder_name.strip(),
    )


@lru_cache
def _configured_library_folder_id() -> str | None:
    """
    Resolve the Drive folder ID for the selectable library.

    Returns:
        Folder ID when library scoping is enabled, else None (list entire Drive).
    """
    folder_id, folder_name = _library_folder_settings()
    if folder_id:
        return folder_id
    if not folder_name:
        return None

    service = get_drive_service()
    escaped = _escape_drive_query_literal(folder_name)
    query = f"mimeType='{_FOLDER_MIME}' and name='{escaped}' and trashed=false"
    try:
        result = (
            service.files()
            .list(
                pageSize=10,
                q=query,
                fields="files(id,name)",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
                orderBy="modifiedTime desc",
            )
            .execute()
        )
    except HttpError as exc:
        _raise_for_http_error(exc)
        raise

    files_raw = result.get("files") if isinstance(result, dict) else None
    if not isinstance(files_raw, list) or not files_raw:
        raise GoogleDriveLibraryFolderNotFoundError(
            f"Google Drive folder '{folder_name}' was not found. "
            f"Create a folder with that name and add files Nano should read."
        )

    for item in files_raw:
        if isinstance(item, dict):
            resolved = item.get("id")
            if isinstance(resolved, str) and resolved.strip():
                return resolved.strip()

    raise GoogleDriveLibraryFolderNotFoundError(
        f"Google Drive folder '{folder_name}' was not found. "
        f"Create a folder with that name and add files Nano should read."
    )


def library_folder_id() -> str | None:
    """Return the configured library folder ID, if library scoping is enabled."""
    return _configured_library_folder_id()


def clear_library_folder_cache() -> None:
    """Clear cached folder resolution (for tests and settings reload)."""
    _configured_library_folder_id.cache_clear()


def _selectable_files_query() -> str:
    mime_query = f"({_SELECTABLE_FILES_MIME_QUERY})"
    folder_id = library_folder_id()
    if not folder_id:
        return mime_query
    return f"'{folder_id}' in parents and trashed=false and {mime_query}"


def assert_file_in_library_folder(file_id: str) -> None:
    """Raise if library scoping is on and the file is not a direct child of that folder."""
    folder_id = library_folder_id()
    if not folder_id:
        return

    service = get_drive_service()
    try:
        result = (
            service.files()
            .get(
                fileId=file_id,
                fields="parents",
                supportsAllDrives=True,
            )
            .execute()
        )
    except HttpError as exc:
        _raise_for_http_error(exc)
        raise

    if not isinstance(result, dict):
        raise GoogleDriveNotFoundError(
            "That Google Drive file was not found, or it is not shared with the "
            "Google account on this device. Open sharing and add that account, or "
            "use a direct file link the account can open."
        )

    parents_raw = result.get("parents")
    parents = parents_raw if isinstance(parents_raw, list) else []
    if folder_id in parents:
        return

    folder_name = _library_folder_settings()[1] or "Nano"
    raise GoogleDriveFileNotInLibraryFolderError(
        f"That file is not in the '{folder_name}' folder on Google Drive. "
        f"Move it there or pick a file from the library list."
    )


def list_selectable_files(
    *,
    page_size: int = 50,
    page_token: str | None = None,
) -> dict[str, Any]:
    """
    List Drive files the authorized account can select for caching.

    Returns:
        Dict with ``files`` and optional ``next_page_token``.
    """
    service = get_drive_service()
    capped_size = max(1, min(page_size, 100))
    kwargs: dict[str, Any] = {
        "pageSize": capped_size,
        "q": _selectable_files_query(),
        "fields": "nextPageToken,files(id,name,mimeType,modifiedTime)",
        "supportsAllDrives": True,
        "includeItemsFromAllDrives": True,
        "orderBy": "modifiedTime desc",
    }
    if page_token:
        kwargs["pageToken"] = page_token

    try:
        result = service.files().list(**kwargs).execute()
    except HttpError as exc:
        _raise_for_http_error(exc)
        raise

    if not isinstance(result, dict):
        return {"files": [], "next_page_token": None}

    files_raw = result.get("files")
    files: list[dict[str, str]] = []
    if isinstance(files_raw, list):
        for item in files_raw:
            if not isinstance(item, dict):
                continue
            file_id = item.get("id")
            name = item.get("name")
            mime = item.get("mimeType")
            if not isinstance(file_id, str) or not file_id.strip():
                continue
            if not is_listable_drive_file_name(name):
                continue
            files.append(
                {
                    "id": file_id,
                    "name": str(name or ""),
                    "mime_type": str(mime or ""),
                    "modified_time": str(item.get("modifiedTime") or ""),
                }
            )

    next_token = result.get("nextPageToken")
    next_page_token = next_token if isinstance(next_token, str) and next_token.strip() else None
    return {"files": files, "next_page_token": next_page_token}
