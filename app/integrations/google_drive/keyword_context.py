from __future__ import annotations

import re

from app.integrations.google_drive.relevant_excerpt import _scoring_tokens

_CONTEXT_BEFORE_CHARS = 720
_CONTEXT_AFTER_CHARS = 1080
_MAX_MATCH_SPANS = 96
_SNIPPET_SEPARATOR = "\n\n---\n\n"
_MIN_SNIPPET_SCORE = 1


def _collect_match_spans(text: str, tokens: list[str]) -> list[tuple[int, int]]:
    lowered = text.lower()
    spans: list[tuple[int, int]] = []
    for token in tokens:
        if not token:
            continue
        pattern = re.compile(rf"(?<![\wåäöÅÄÖ]){re.escape(token)}", re.IGNORECASE)
        for match in pattern.finditer(text):
            spans.append((match.start(), match.end()))
            if len(spans) >= _MAX_MATCH_SPANS:
                return spans
        start = 0
        while len(spans) < _MAX_MATCH_SPANS:
            idx = lowered.find(token, start)
            if idx < 0:
                break
            spans.append((idx, idx + len(token)))
            start = idx + max(1, len(token))
    spans.sort(key=lambda pair: (pair[0], pair[1]))
    return spans


def _merge_context_windows(
    text_len: int,
    spans: list[tuple[int, int]],
) -> list[tuple[int, int]]:
    if not spans:
        return []
    merged: list[tuple[int, int]] = []
    for start, end in spans:
        win_start = max(0, start - _CONTEXT_BEFORE_CHARS)
        win_end = min(text_len, end + _CONTEXT_AFTER_CHARS)
        if merged and win_start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], win_end))
            continue
        merged.append((win_start, win_end))
    return merged


def _trim_window_slice(
    slice_text: str,
    tokens: list[str],
    *,
    max_chars: int,
) -> str:
    text = slice_text.strip()
    if not text or len(text) <= max_chars:
        return text
    lowered = text.lower()
    anchor = -1
    for token in tokens:
        idx = lowered.find(token.lower())
        if idx >= 0 and (anchor < 0 or idx < anchor):
            anchor = idx
    if anchor < 0:
        return text[:max_chars].rstrip()
    half = max_chars // 2
    start = max(0, anchor - half)
    if start + max_chars > len(text):
        start = max(0, len(text) - max_chars)
    return text[start : start + max_chars].rstrip()


def _score_window(lowered_slice: str, tokens: list[str]) -> int:
    score = 0
    for token in tokens:
        weight = 3 if len(token) >= 6 else 2 if len(token) >= 4 else 1
        score += lowered_slice.count(token.lower()) * weight
    return score


def keyword_context_excerpt(
    content: str,
    question: str,
    *,
    max_chars: int,
) -> str:
    """
    Keyword search over cached file text: find question terms and return merged
    surrounding context windows (no LLM). Returns empty when nothing matches.
    """
    limit = max(500, max_chars)
    text = content.strip()
    if not text:
        return ""

    tokens = _scoring_tokens(question)
    if not tokens:
        return ""

    spans = _collect_match_spans(text, tokens)
    if not spans:
        return ""

    if len(text) <= limit:
        return text

    lowered = text.lower()
    windows = _merge_context_windows(len(text), spans)
    scored: list[tuple[int, int, int]] = []
    for start, end in windows:
        window_score = _score_window(lowered[start:end], tokens)
        if window_score >= _MIN_SNIPPET_SCORE:
            scored.append((window_score, start, end))
    if not scored:
        return ""

    ranked = sorted(scored, key=lambda entry: (-entry[0], entry[1]))
    selected: list[tuple[int, int, int]] = []
    budget = limit
    separator_len = len(_SNIPPET_SEPARATOR)

    per_snippet_cap = max(400, min(limit, 1800))

    for score, start, end in ranked:
        snippet = _trim_window_slice(text[start:end], tokens, max_chars=per_snippet_cap)
        if not snippet:
            continue
        extra = len(snippet) + (separator_len if selected else 0)
        if extra > budget:
            if not selected and budget > 240:
                selected.append((score, start, end))
            break
        budget -= extra
        selected.append((score, start, end))

    if not selected:
        best = ranked[0]
        snippet = _trim_window_slice(text[best[1] : best[2]], tokens, max_chars=limit)
        return snippet or ""

    selected.sort(key=lambda entry: entry[1])
    parts = [
        _trim_window_slice(text[start:end], tokens, max_chars=per_snippet_cap)
        for _, start, end in selected
    ]
    joined = _SNIPPET_SEPARATOR.join(part for part in parts if part)
    if len(joined) > limit:
        return joined[:limit].rstrip()
    return joined


def has_keyword_context_hits(content: str, question: str) -> bool:
    text = content.strip()
    if not text:
        return False
    tokens = _scoring_tokens(question)
    if not tokens:
        return False
    return bool(_collect_match_spans(text, tokens))
