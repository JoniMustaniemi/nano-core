from __future__ import annotations

from typing import Any

from googleapiclient.errors import HttpError

from app.integrations.google_drive.auth import get_drive_service
from app.integrations.google_drive.client import _raise_for_http_error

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


_SELECTABLE_FILES_QUERY = (
    "mimeType='application/vnd.google-apps.document' or "
    "mimeType='application/vnd.google-apps.spreadsheet' or "
    "mimeType='application/vnd.google-apps.presentation' or "
    "mimeType contains 'text/' or "
    "mimeType='application/json' or "
    "mimeType='application/xml'"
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
        "q": _SELECTABLE_FILES_QUERY,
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
