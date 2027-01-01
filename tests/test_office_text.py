from __future__ import annotations

import io

import pytest
from openpyxl import Workbook
from pptx import Presentation

from app.integrations.google_drive.office_text import (
    MIME_DOCX,
    MIME_PPTX,
    MIME_XLSX,
    OfficeTextExtractionError,
    extract_office_text,
)


def test_extract_xlsx_reads_cells() -> None:
    buffer = io.BytesIO()
    workbook = Workbook()
    workbook.active["A1"] = "hello"
    workbook.save(buffer)
    text = extract_office_text(buffer.getvalue(), MIME_XLSX)
    assert "hello" in text
    assert "Sheet" in text


def test_extract_pptx_reads_slide_text() -> None:
    presentation = Presentation()
    slide = presentation.slides.add_slide(presentation.slide_layouts[0])
    title = slide.shapes.title
    assert title is not None
    title.text = "Slide headline"
    buffer = io.BytesIO()
    presentation.save(buffer)
    text = extract_office_text(buffer.getvalue(), MIME_PPTX)
    assert "Slide headline" in text
    assert "Slide 1" in text


def test_extract_docx_uses_mammoth(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Result:
        value = "Doc body"

    monkeypatch.setattr(
        "mammoth.extract_raw_text",
        lambda _buf: _Result(),
    )
    text = extract_office_text(b"docx-bytes", MIME_DOCX)
    assert text == "Doc body"


def test_extract_office_text_rejects_empty_bytes() -> None:
    with pytest.raises(OfficeTextExtractionError, match="empty"):
        extract_office_text(b"", MIME_XLSX)
