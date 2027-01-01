from __future__ import annotations

import re

_MAX_HINT_LINES = 48
_MAX_HINT_CHARS = 2800
_MIN_HEADING_LETTERS = 3
_HEADING_LINE_RE = re.compile(r"^={3,}.+={3,}$")


def _line_looks_like_heading(line: str) -> bool:
    stripped = line.strip()
    if not stripped or len(stripped) > 96:
        return False
    if _HEADING_LINE_RE.match(stripped):
        return True
    if re.match(r"^\d+(?:\.\d+)*[.)]\s+\S", stripped):
        return True
    letters = [character for character in stripped if character.isalpha()]
    if len(letters) < _MIN_HEADING_LETTERS:
        return False
    if stripped.isupper() and len(stripped.split()) <= 12:
        return True
    words = stripped.split()
    if len(words) <= 8 and stripped[0].isupper() and stripped.endswith(":"):
        return True
    return False


def outline_hints_for_focus(content: str, *, max_chars: int = _MAX_HINT_CHARS) -> str:
    """
    Compact list of section-like lines from cached text for the question-focus LLM.
    """
    text = content.strip()
    if not text:
        return ""
    seen: set[str] = set()
    lines_out: list[str] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not _line_looks_like_heading(line):
            continue
        key = line.lower()
        if key in seen:
            continue
        seen.add(key)
        lines_out.append(line)
        if len(lines_out) >= _MAX_HINT_LINES:
            break
    if not lines_out:
        return ""
    joined = "\n".join(f"- {line}" for line in lines_out)
    if len(joined) <= max_chars:
        return joined
    return joined[:max_chars].rsplit("\n", 1)[0].rstrip()
