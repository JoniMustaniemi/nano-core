from __future__ import annotations

import io


class PdfTextExtractionError(ValueError):
    """Raised when PDF bytes cannot be turned into extractable text."""


def _looks_like_pdf(data: bytes) -> bool:
    head = data.lstrip()[:5]
    return head.startswith(b"%PDF")


def extract_pdf_text(data: bytes) -> str:
    """Return UTF-8 text extracted from a PDF byte blob."""
    if not data:
        raise PdfTextExtractionError("PDF file is empty.")

    if not _looks_like_pdf(data):
        raise PdfTextExtractionError(
            "Download did not return a valid PDF (check Drive sharing and file type)."
        )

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
        message = str(exc).casefold()
        if "encrypt" in message or "password" in message:
            raise PdfTextExtractionError(
                "This PDF is password-protected; Nano cannot extract text from it."
            ) from exc
        raise PdfTextExtractionError("Could not parse the PDF file.") from exc

    if getattr(reader, "is_encrypted", False):
        try:
            if reader.decrypt("") == 0:
                raise PdfTextExtractionError(
                    "This PDF is password-protected; Nano cannot extract text from it."
                )
        except PdfTextExtractionError:
            raise
        except Exception as exc:
            raise PdfTextExtractionError(
                "This PDF is password-protected; Nano cannot extract text from it."
            ) from exc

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
