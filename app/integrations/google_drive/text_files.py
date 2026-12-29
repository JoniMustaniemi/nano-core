from __future__ import annotations

import io

from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseUpload

from app.integrations.google_drive.auth import get_drive_service
from app.integrations.google_drive.client import GoogleDriveAccessError, _raise_for_http_error
from app.integrations.google_drive.listing import _escape_drive_query_literal

_PLAIN_TEXT_MIME = "text/plain"


class GoogleDriveWriteError(GoogleDriveAccessError):
    """Raised when Nano cannot create or update a Drive file (often missing write scope)."""


def find_plain_text_file_in_folder(*, folder_id: str, name: str) -> str | None:
    """Return a text file ID in ``folder_id`` with the exact ``name``, if any."""
    service = get_drive_service()
    escaped = _escape_drive_query_literal(name)
    query = (
        f"'{folder_id}' in parents and trashed=false and "
        f"mimeType='{_PLAIN_TEXT_MIME}' and name='{escaped}'"
    )
    try:
        result = (
            service.files()
            .list(
                pageSize=5,
                q=query,
                fields="files(id,name)",
                supportsAllDrives=True,
                includeItemsFromAllDrives=True,
            )
            .execute()
        )
    except HttpError as exc:
        _raise_for_http_error(exc)
        raise

    files_raw = result.get("files") if isinstance(result, dict) else None
    if not isinstance(files_raw, list):
        return None
    for item in files_raw:
        if isinstance(item, dict):
            file_id = item.get("id")
            if isinstance(file_id, str) and file_id.strip():
                return file_id.strip()
    return None


def upsert_plain_text_file_in_folder(
    *,
    folder_id: str,
    name: str,
    content: str,
    existing_file_id: str | None = None,
) -> tuple[str, bool]:
    """Write UTF-8 plain text into the Nano library folder.

    Returns:
        Tuple of (file id, created?) — ``created`` is False when an existing file was updated.
    """
    service = get_drive_service()
    body_bytes = content.encode("utf-8")
    media = MediaIoBaseUpload(
        io.BytesIO(body_bytes),
        mimetype=_PLAIN_TEXT_MIME,
        resumable=False,
    )

    try:
        if existing_file_id:
            updated = (
                service.files()
                .update(
                    fileId=existing_file_id,
                    media_body=media,
                    fields="id",
                    supportsAllDrives=True,
                )
                .execute()
            )
            file_id = updated.get("id") if isinstance(updated, dict) else existing_file_id
            return str(file_id), False

        created = (
            service.files()
            .create(
                body={
                    "name": name,
                    "parents": [folder_id],
                    "mimeType": _PLAIN_TEXT_MIME,
                },
                media_body=media,
                fields="id",
                supportsAllDrives=True,
            )
            .execute()
        )
    except HttpError as exc:
        status = exc.resp.status if exc.resp else None
        if status in (401, 403):
            raise GoogleDriveWriteError(
                "Google Drive denied writing a text file. Run `nano-core auth-google` again "
                "so Nano can save extracted PDF text in your Nano folder."
            ) from exc
        _raise_for_http_error(exc)
        raise

    if not isinstance(created, dict):
        raise GoogleDriveWriteError("Unexpected response when creating the text file on Drive.")

    file_id = created.get("id")
    if not isinstance(file_id, str) or not file_id.strip():
        raise GoogleDriveWriteError("Drive did not return an id for the new text file.")

    return file_id.strip(), True
