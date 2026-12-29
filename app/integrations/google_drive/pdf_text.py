from __future__ import annotations

import io


class PdfTextExtractionError(ValueError):
    """Raised when PDF bytes cannot be turned into extractable text."""


def extract_pdf_text(data: bytes) -> str:
    """Return UTF-8 text extracted from a PDF byte blob."""
    if not data:
        raise PdfTextExtractionError("PDF file is empty.")

    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise PdfTextExtractionError(
            "PDF support is not installed on the Pi. Run: "
            "cd /home/nano/nano-core && .venv/bin/pip install -e ."
        ) from exc

    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
    except Exception as exc:
        raise PdfTextExtractionError("Could not parse the PDF file.") from exc

    parts: list[str] = []
    for page in reader.pages:
        page_text = page.extract_text()
        if page_text:
            parts.append(page_text)

    text = "\n\n".join(parts).strip()
    if not text:
        raise PdfTextExtractionError(
            "PDF has no extractable text (it may be a scan or image-only document)."
        )
    return text
