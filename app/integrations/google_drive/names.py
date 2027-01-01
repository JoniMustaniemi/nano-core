from __future__ import annotations


def sidecar_text_name_for_pdf(pdf_name: str) -> str:
    stem = str(pdf_name or "").strip()
    if stem.casefold().endswith(".pdf"):
        stem = stem[:-4].rstrip()
    return f"{stem}.txt" if stem else "document.txt"
