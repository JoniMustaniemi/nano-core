from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.integrations.google_drive.pdf_text import PdfTextExtractionError, extract_pdf_text


def test_extract_pdf_text_joins_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    page_one = MagicMock()
    page_one.extract_text.return_value = "Page one"
    page_two = MagicMock()
    page_two.extract_text.return_value = "Page two"
    reader = MagicMock()
    reader.pages = [page_one, page_two]

    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_text.PdfReader",
        lambda _buf, strict=False: reader,
    )

    assert extract_pdf_text(b"%PDF-sample") == "Page one\n\nPage two"


def test_extract_pdf_text_rejects_empty_extraction(monkeypatch: pytest.MonkeyPatch) -> None:
    page = MagicMock()
    page.extract_text.return_value = ""
    reader = MagicMock()
    reader.pages = [page]

    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_text.PdfReader",
        lambda _buf, strict=False: reader,
    )

    with pytest.raises(PdfTextExtractionError, match="no extractable text"):
        extract_pdf_text(b"%PDF-empty")
