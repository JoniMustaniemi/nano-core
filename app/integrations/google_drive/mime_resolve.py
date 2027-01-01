from __future__ import annotations

from pathlib import PurePosixPath

MIME_OCTET_STREAM = "application/octet-stream"

_EXTENSION_TO_MIME: dict[str, str] = {
    ".pdf": "application/pdf",
    ".xml": "application/xml",
    ".json": "application/json",
    ".md": "text/markdown",
    ".csv": "text/csv",
    ".txt": "text/plain",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}


def effective_mime_type(mime_type: str, filename: str) -> str:
    """Infer a concrete MIME type when Drive returns empty or generic octet-stream."""
    normalized = str(mime_type or "").strip()
    if normalized and normalized.casefold() != MIME_OCTET_STREAM:
        return normalized

    suffix = PurePosixPath(str(filename or "")).suffix.casefold()
    if suffix in _EXTENSION_TO_MIME:
        return _EXTENSION_TO_MIME[suffix]
    return normalized
