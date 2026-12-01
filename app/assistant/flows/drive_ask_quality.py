from __future__ import annotations

import re

from app.integrations.google_drive.question_intent import is_drive_summary_question

SUMMARY_ANSWER_MIN_CHARS = 120
SUMMARY_MIN_SENTENCES = 2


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
