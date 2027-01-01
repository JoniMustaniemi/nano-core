from __future__ import annotations

import re

from app.integrations.google_drive.structure_preparse import detect_content_kind

_EM_DASH = "\u2014"
_VALUE_SOUP = re.compile(
    r"^.+(\d[\d\s,.]*\s*€-?\s*){2,}.+$",
    re.IGNORECASE | re.MULTILINE,
)


_MIN_TIDY_CHARS_RATIO = 0.85


def tidy_passes_quality_gate(*, raw: str, tidy: str) -> bool:
    raw_text = str(raw or "").strip()
    tidy_text = str(tidy or "").strip()
    if not raw_text or not tidy_text:
        return False
    if len(tidy_text) < len(raw_text) * _MIN_TIDY_CHARS_RATIO:
        return False
    if _EM_DASH in tidy_text:
        return False

    raw_lines = [line for line in raw_text.splitlines() if line.strip()]
    tidy_lines = [line for line in tidy_text.splitlines() if line.strip()]
    if not raw_lines:
        return True

    similar_size = abs(len(tidy_text) - len(raw_text)) < max(80, len(raw_text) * 0.05)
    similar_lines = abs(len(tidy_lines) - len(raw_lines)) <= max(2, len(raw_lines) * 0.05)
    if similar_size and similar_lines:
        if tidy_text.replace(" ", "") == raw_text.replace(" ", ""):
            return False

    kind = detect_content_kind(raw_text)
    if kind in ("sheet_heavy", "mixed"):
        soup_after = len(_VALUE_SOUP.findall(tidy_text))
        soup_before = len(_VALUE_SOUP.findall(raw_text))
        has_structure = (
            "##" in tidy_text
            or "\n  - " in tidy_text
            or tidy_text.count("\n|") >= 2
            or len(tidy_lines) > len(raw_lines)
        )
        if soup_before > 0 and soup_after >= soup_before and not has_structure:
            return False
        if not has_structure and len(tidy_lines) <= len(raw_lines):
            return False

    if kind == "prose":
        has_breaks = tidy_text.count("\n\n") >= raw_text.count("\n\n") or "##" in tidy_text
        if len(raw_text) > 400 and not has_breaks and len(tidy_lines) <= len(raw_lines):
            return False

    return True
