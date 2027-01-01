from __future__ import annotations

from app.integrations.google_drive.mime_resolve import effective_mime_type
from app.integrations.google_drive.office_text import MIME_DOCX


def test_effective_mime_type_keeps_known_type() -> None:
    assert effective_mime_type("text/plain", "notes.txt") == "text/plain"


def test_effective_mime_type_infers_from_extension() -> None:
    assert effective_mime_type("application/octet-stream", "report.pdf") == "application/pdf"
    assert effective_mime_type("", "data.xml") == "application/xml"
    assert effective_mime_type("application/octet-stream", "brief.docx") == MIME_DOCX
