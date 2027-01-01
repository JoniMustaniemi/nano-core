from __future__ import annotations

import re

_MIN_TOKEN_LEN = 3
_CONTEXT_LINES = 4
_MAX_SNIPPETS = 48


def _question_tokens(question: str) -> list[str]:
    raw = re.findall(r"[\wåäöÅÄÖ]+", question.lower())
    seen: set[str] = set()
    tokens: list[str] = []
    for token in raw:
        if len(token) < _MIN_TOKEN_LEN:
            continue
        candidates = [token]
        if len(token) >= 5:
            candidates.append(token[:4])
        for piece in candidates:
            if piece in seen:
                continue
            seen.add(piece)
            tokens.append(piece)
    return tokens


def narrow_relevant_excerpt(
    content: str,
    question: str,
    *,
    max_chars: int,
) -> str:
    """
    Build a compact excerpt for narrow factual questions using question tokens.
    """
    limit = max(500, max_chars)
    text = content.strip()
    if not text or len(text) <= limit:
        return text

    tokens = _question_tokens(question)
    if not tokens:
        return text[:limit]

    lines = text.splitlines()
    hits: list[int] = []
    for index, line in enumerate(lines):
        lowered = line.lower()
        if any(token in lowered for token in tokens):
            hits.append(index)

    if not hits:
        return text[:limit]

    span: set[int] = set()
    for index in hits[:_MAX_SNIPPETS]:
        start = max(0, index - _CONTEXT_LINES)
        end = min(len(lines), index + _CONTEXT_LINES + 1)
        span.update(range(start, end))

    ordered = [lines[i] for i in sorted(span)]
    excerpt = "\n".join(ordered).strip()
    if len(excerpt) > limit:
        excerpt = excerpt[:limit].rstrip()
    return excerpt or text[:limit]
