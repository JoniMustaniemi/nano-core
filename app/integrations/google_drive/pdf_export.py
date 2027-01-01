from __future__ import annotations

from dataclasses import dataclass

from app.integrations.google_drive.client import (
    MIME_PDF,
    GoogleDriveBinaryNotSupportedError,
    _decode_text,
    _download_media,
    _max_export_bytes,
    _max_pdf_download_bytes,
    _truncate_bytes,
    get_file_metadata,
)
from app.integrations.google_drive.listing import assert_file_in_library_folder, library_folder_id
from app.integrations.google_drive.mime_resolve import effective_mime_type
from app.integrations.google_drive.names import sidecar_text_name_for_pdf
from app.integrations.google_drive.pdf_text import PdfTextExtractionError, extract_pdf_text
from app.integrations.google_drive.text_files import (
    find_plain_text_file_in_folder,
    upsert_plain_text_file_in_folder,
)

__all__ = [
    "PdfTextExportResult",
    "export_pdf_to_library_text",
    "read_pdf_text_from_drive",
    "sidecar_text_name_for_pdf",
    "write_pdf_sidecar_to_library",
]


@dataclass(frozen=True)
class PdfTextExportResult:
    pdf_file_id: str
    pdf_name: str
    text: str
    truncated: bool
    text_file_id: str | None
    text_file_name: str | None
    text_file_created: bool | None


def read_pdf_text_from_drive(pdf_file_id: str) -> tuple[str, str, bool]:
    """
    Download a PDF and extract text (no Nano-folder check, no Drive sidecar write).
    """
    metadata = get_file_metadata(pdf_file_id)
    name = str(metadata.get("name") or pdf_file_id)
    mime_type = effective_mime_type(str(metadata.get("mimeType") or ""), name)
    if mime_type != MIME_PDF:
        raise GoogleDriveBinaryNotSupportedError(
            f"File '{name}' is not a PDF; only application/pdf can be exported to text."
        )

    download_limit = _max_pdf_download_bytes()
    size_raw = metadata.get("size")
    if isinstance(size_raw, int) and size_raw > download_limit:
        mb = max(1, download_limit // 1_000_000)
        raise GoogleDriveBinaryNotSupportedError(
            f"PDF '{name}' is larger than the download limit ({mb} MB). "
            "Increase GOOGLE_DRIVE_MAX_PDF_DOWNLOAD_BYTES on the Pi."
        )

    data, truncated_download = _download_media(pdf_file_id, download_limit)
    if truncated_download:
        mb = max(1, download_limit // 1_000_000)
        raise GoogleDriveBinaryNotSupportedError(
            f"PDF '{name}' exceeds the download limit ({mb} MB). "
            "Increase GOOGLE_DRIVE_MAX_PDF_DOWNLOAD_BYTES on the Pi."
        )

    try:
        text = extract_pdf_text(data)
    except PdfTextExtractionError as exc:
        raise GoogleDriveBinaryNotSupportedError(str(exc)) from exc

    export_limit = _max_export_bytes()
    text_bytes = text.encode("utf-8")
    truncated = False
    if len(text_bytes) > export_limit:
        clipped, _ = _truncate_bytes(text_bytes, export_limit)
        text = _decode_text(clipped)
        truncated = True

    return name, text, truncated


def write_pdf_sidecar_to_library(
    pdf_file_id: str,
    pdf_name: str,
    text: str,
) -> tuple[str, str, bool]:
    """Mirror extracted PDF text as a ``.txt`` file in the Nano library folder."""
    folder_id = library_folder_id()
    text_file_name = sidecar_text_name_for_pdf(pdf_name)
    existing_id = find_plain_text_file_in_folder(folder_id=folder_id, name=text_file_name)
    text_file_id, created = upsert_plain_text_file_in_folder(
        folder_id=folder_id,
        name=text_file_name,
        content=text,
        existing_file_id=existing_id,
    )
    return text_file_id, text_file_name, created


def export_pdf_to_library_text(
    pdf_file_id: str,
    *,
    write_sidecar: bool = True,
) -> PdfTextExportResult:
    """
    Download a PDF from the Nano library folder, extract text, and optionally mirror it as ``.txt``.
    """
    assert_file_in_library_folder(pdf_file_id)
    name, text, truncated = read_pdf_text_from_drive(pdf_file_id)

    text_file_id: str | None = None
    text_file_name: str | None = None
    text_file_created: bool | None = None

    if write_sidecar:
        text_file_id, text_file_name, text_file_created = write_pdf_sidecar_to_library(
            pdf_file_id,
            name,
            text,
        )

    return PdfTextExportResult(
        pdf_file_id=pdf_file_id,
        pdf_name=name,
        text=text,
        truncated=truncated,
        text_file_id=text_file_id,
        text_file_name=text_file_name,
        text_file_created=text_file_created,
    )
