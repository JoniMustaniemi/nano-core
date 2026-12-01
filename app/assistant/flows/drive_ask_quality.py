from __future__ import annotations

import re

from app.integrations.google_drive.question_intent import (
    is_drive_count_question,
    is_drive_summary_question,
)

SUMMARY_ANSWER_MIN_CHARS = 120
SUMMARY_MIN_SENTENCES = 2

_BROKEN_FI_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\btyöpaikkaa\s+listattuun\b",
        r"\blistattuun\s+on\b",
        r"\b\d+\s+\w+oja\b",  # e.g. 34 työpaikkoja (often wrong vs partitive singular)
    )
)

_DIGIT_RE = re.compile(r"\d")


def count_sentences(text: str) -> int:
    parts = re.split(r"[.!?]+", text.strip())
    return sum(1 for part in parts if part.strip())


def summary_answer_needs_retry(question: str, answer: str) -> bool:
    if not is_drive_summary_question(question):
        return False
    stripped = answer.strip()
    if len(stripped) < SUMMARY_ANSWER_MIN_CHARS:
        return True
    return count_sentences(stripped) < SUMMARY_MIN_SENTENCES


def looks_like_broken_finnish(answer: str) -> bool:
    text = answer.strip()
    if not text:
        return False
    return any(pattern.search(text) for pattern in _BROKEN_FI_PATTERNS)


def count_answer_needs_rewrite(question: str, answer: str) -> bool:
    if not is_drive_count_question(question):
        return False
    stripped = answer.strip()
    if looks_like_broken_finnish(stripped):
        return True
    if not _DIGIT_RE.search(stripped):
        return True
    return False


def drive_answer_needs_fi_rewrite(question: str, answer: str) -> bool:
    stripped = answer.strip()
    if not stripped:
        return False
    if count_answer_needs_rewrite(question, stripped):
        return True
    return looks_like_broken_finnish(stripped)
