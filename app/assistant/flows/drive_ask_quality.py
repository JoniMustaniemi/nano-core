from __future__ import annotations

import re

from app.integrations.google_drive.question_intent import is_drive_summary_question

SUMMARY_ANSWER_MIN_CHARS = 120
SUMMARY_MIN_SENTENCES = 2

_OUTSIDE_KNOWLEDGE_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bno\s+specific\s+information\b",
        r"\bnot\s+(?:specifically\s+)?mentioned\s+in\s+(?:this|the)\b",
        r"\bnot\s+in\s+(?:this|the)\s+(?:file|document|context|manual|text)\b",
        r"\bgeneral\s+(?:knowledge|information|details|definition)\b",
        r"\bin\s+general\b",
        r"\boutside\s+(?:of\s+)?(?:this|the)\s+(?:file|document|context|manual)\b",
        r"\bwhile\s+i\s+(?:have|do\s+not\s+have)\s+no\b",
        r"\bi\s+don'?t\s+have\s+(?:any\s+)?(?:specific\s+)?information\b",
        r"\bshould\s+help\s+you\s+understand\s+how\s+they\s+function\b",
        r"\btypically\s+used\s+for\b",
        r"\bcommonly\s+used\s+to\b",
        r"\bas\s+a\s+general\s+rule\b",
    )
)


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


def answer_uses_outside_knowledge(answer: str) -> bool:
    stripped = answer.strip()
    if not stripped:
        return False
    if re.fullmatch(r"n/?a\.?", stripped, flags=re.IGNORECASE):
        return True
    return any(pattern.search(stripped) for pattern in _OUTSIDE_KNOWLEDGE_PATTERNS)


_PROMPT_LEAK = re.compile(
    r"(?:\n\s*)"
    r"(?:Question:\s*)?"
    r"(?:Recent conversation about this file:|Interpreted request:)",
    re.IGNORECASE,
)


def strip_drive_answer_prompt_leak(answer: str) -> str:
    """
    Local models sometimes echo Drive ask scaffolding (conversation context, Question: labels).
    """
    text = answer.strip()
    if not text:
        return text
    match = _PROMPT_LEAK.search(text)
    if match:
        text = text[: match.start()].rstrip()
    return text


_CONVERSATION_ROLE_LEAK = re.compile(r"\n\s*User:\s*", re.IGNORECASE)


def strip_drive_answer_conversation_leak(answer: str) -> str:
    """Drop fabricated User:/Assistant: continuation appended to an answer."""
    text = answer.strip()
    if not text:
        return text
    match = _CONVERSATION_ROLE_LEAK.search(text)
    if match:
        text = text[: match.start()].rstrip()
    return text


def clean_drive_answer_surface(answer: str) -> str:
    return strip_drive_answer_conversation_leak(strip_drive_answer_prompt_leak(answer))
