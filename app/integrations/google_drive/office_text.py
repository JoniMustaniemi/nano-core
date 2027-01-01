from __future__ import annotations

import io

MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MIME_PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"

_OFFICE_MIMES = frozenset({MIME_DOCX, MIME_XLSX, MIME_PPTX})


class OfficeTextExtractionError(ValueError):
    """Raised when an Office file cannot be turned into extractable text."""


def is_office_mime(mime_type: str) -> bool:
    return mime_type in _OFFICE_MIMES


def extract_office_text(data: bytes, mime_type: str) -> str:
    """Return UTF-8 text extracted from docx, xlsx, or pptx bytes."""
    if not data:
        raise OfficeTextExtractionError("Office file is empty.")

    if mime_type == MIME_DOCX:
        return _extract_docx(data)
    if mime_type == MIME_XLSX:
        return _extract_xlsx(data)
    if mime_type == MIME_PPTX:
        return _extract_pptx(data)

    raise OfficeTextExtractionError(f"Unsupported Office MIME type: {mime_type}")


def _extract_docx(data: bytes) -> str:
    try:
        import mammoth
    except ImportError as exc:
        raise OfficeTextExtractionError(
            "Word (.docx) support is not installed on the Pi. Run: "
            "cd /home/nano/nano-core && .venv/bin/pip install -e ."
        ) from exc

    try:
        result = mammoth.extract_raw_text(io.BytesIO(data))
    except Exception as exc:
        raise OfficeTextExtractionError("Could not parse the Word document.") from exc

    text = str(result.value or "").strip()
    if not text:
        raise OfficeTextExtractionError("Word document has no extractable text.")
    return text


def _extract_xlsx(data: bytes) -> str:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise OfficeTextExtractionError(
            "Excel (.xlsx) support is not installed on the Pi. Run: "
            "cd /home/nano/nano-core && .venv/bin/pip install -e ."
        ) from exc

    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise OfficeTextExtractionError("Could not parse the Excel workbook.") from exc

    parts: list[str] = []
    try:
        for sheet_name in workbook.sheetnames:
            sheet = workbook[sheet_name]
            parts.append(f"## Sheet: {sheet_name}")
            for row in sheet.iter_rows(values_only=True):
                cells = ["" if value is None else str(value) for value in row]
                if any(cell.strip() for cell in cells):
                    parts.append("\t".join(cells))
    finally:
        workbook.close()

    text = "\n".join(parts).strip()
    if not text:
        raise OfficeTextExtractionError("Excel workbook has no extractable text.")
    return text


def _extract_pptx(data: bytes) -> str:
    try:
        from pptx import Presentation
    except ImportError as exc:
        raise OfficeTextExtractionError(
            "PowerPoint (.pptx) support is not installed on the Pi. Run: "
            "cd /home/nano/nano-core && .venv/bin/pip install -e ."
        ) from exc

    try:
        presentation = Presentation(io.BytesIO(data))
    except Exception as exc:
        raise OfficeTextExtractionError("Could not parse the PowerPoint file.") from exc

    parts: list[str] = []
    for index, slide in enumerate(presentation.slides, start=1):
        slide_lines: list[str] = []
        for shape in slide.shapes:
            text_frame = getattr(shape, "text", None)
            if isinstance(text_frame, str):
                line = text_frame.strip()
                if line:
                    slide_lines.append(line)
        if slide_lines:
            parts.append(f"## Slide {index}")
            parts.extend(slide_lines)

    text = "\n".join(parts).strip()
    if not text:
        raise OfficeTextExtractionError("PowerPoint file has no extractable text.")
    return text
