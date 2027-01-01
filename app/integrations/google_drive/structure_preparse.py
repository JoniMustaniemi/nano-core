from __future__ import annotations

import re
from typing import Literal

ContentKind = Literal["prose", "sheet_heavy", "mixed"]

_EM_DASH = "\u2014"
_CURRENCY_IN_LINE = re.compile(
    r"(\d[\d\s]*[,.]?\d*\s*(?:€|EUR|%|kWh|snt))",
    re.IGNORECASE,
)
_VALUE_SOUP = re.compile(
    r"(\d[\d\s,.]*\s*(?:€|EUR|-)?\s*){3,}",
    re.IGNORECASE,
)
_MULTI_AMOUNT_ROW = re.compile(
    r"^(.+?)\s+[-\u2013\u2014]+\s+(\d[\d\s,.]*\s*€-?)\s+[-\u2013\u2014]+\s+(\d[\d\s,.]*\s*€-?)",
    re.IGNORECASE,
)
_HEADING_CASING_MAX_LEN = 96
_HEADING_CASING_MAX_WORDS = 14


def normalize_line_display_casing(line: str) -> str:
    """Turn PDF stunt caps (e.g. rAISInG YoUr LEVEL) into normal title casing."""
    stripped = str(line or "").strip()
    if not stripped or len(stripped) > _HEADING_CASING_MAX_LEN:
        return line
    if stripped.count(".") >= 2 or "://" in stripped:
        return line
    letters = [character for character in stripped if character.isalpha()]
    if len(letters) < 3:
        return line

    words = stripped.split()
    if not words or len(words) > _HEADING_CASING_MAX_WORDS:
        return line

    if stripped.isupper() and "€" not in stripped:
        return " ".join(part.capitalize() for part in words)

    if not _line_has_stylized_caps(stripped):
        return line
    return " ".join(part.capitalize() for part in words)


def _line_has_stylized_caps(line: str) -> bool:
    words = line.split()
    letters = [character for character in line if character.isalpha()]
    if len(letters) < 4 or line.islower():
        return False
    upper_count = sum(1 for character in letters if character.isupper())
    upper_ratio = upper_count / len(letters)
    if upper_ratio > 0.98 or upper_ratio < 0.2:
        return False
    for word in words:
        word_letters = [character for character in word if character.isalpha()]
        if len(word_letters) < 2:
            continue
        if word_letters[0].islower() and any(character.isupper() for character in word_letters[1:]):
            return True
        if sum(1 for character in word_letters[1:] if character.isupper()) >= 2:
            return True
    return upper_ratio >= 0.35 and len(words) <= 8


def detect_content_kind(text: str) -> ContentKind:
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return "prose"
    currency_lines = sum(1 for line in lines if "€" in line or _CURRENCY_IN_LINE.search(line))
    ratio = currency_lines / len(lines)
    if ratio >= 0.25:
        return "sheet_heavy"
    if ratio >= 0.08:
        return "mixed"
    return "prose"


def structure_preparse(text: str) -> str:
    """Expand crushed sheet-like rows into indented blocks (domain-neutral)."""
    raw = str(text or "")
    if not raw.strip():
        return raw

    out_lines: list[str] = []
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped:
            out_lines.append("")
            continue

        stripped = normalize_line_display_casing(stripped)
        cleaned = stripped.replace("€-", "€").replace(_EM_DASH, ":")
        cleaned = re.sub(r"\s{2,}", " ", cleaned)

        match = _MULTI_AMOUNT_ROW.match(cleaned)
        if match:
            label = match.group(1).strip().rstrip(":-")
            val_a = match.group(2).strip().rstrip("-")
            val_b = match.group(3).strip().rstrip("-")
            out_lines.append(f"{label}:")
            out_lines.append(f"  - Value 1: {val_a}")
            out_lines.append(f"  - Value 2: {val_b}")
            continue

        if _VALUE_SOUP.search(cleaned) and "€" in cleaned:
            parts = re.split(r"\s{2,}|\t+", cleaned)
            if len(parts) >= 3:
                out_lines.append(f"{parts[0].rstrip(':')}:")
                for index, part in enumerate(parts[1:], start=1):
                    part = part.strip()
                    if part:
                        out_lines.append(f"  - Value {index}: {part}")
                continue

        if len(cleaned) < 48 and cleaned.isupper() and "€" not in cleaned:
            out_lines.append(f"## {cleaned.title() if cleaned.islower() else cleaned}")
            continue

        if ":" not in cleaned and len(cleaned) < 64 and "€" not in cleaned:
            words = cleaned.split()
            if 1 <= len(words) <= 5:
                out_lines.append(f"## {cleaned}")
                continue

        out_lines.append(cleaned)

    result = "\n".join(out_lines).strip()
    return result if result else raw
