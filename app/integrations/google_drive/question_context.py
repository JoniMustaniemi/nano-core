from __future__ import annotations

import re

_MAX_CONTEXT_CHARS = 2400

_FOLLOW_UP_HINTS = re.compile(
    r"\b("
    r"it|its|that|this|they|them|those|"
    r"the\s+skill|the\s+same|"
    r"level\s+it|level\s+that|level\s+this|"
    r"how\s+do\s+i\s+level|how\s+to\s+level"
    r")\b",
    re.IGNORECASE,
)


def is_follow_up_question(question: str) -> bool:
    text = question.strip()
    if not text:
        return False
    return bool(_FOLLOW_UP_HINTS.search(text))


def normalize_conversation_context(context: str) -> str:
    text = context.strip()
    if not text:
        return ""
    if len(text) <= _MAX_CONTEXT_CHARS:
        return text
    return text[-_MAX_CONTEXT_CHARS:].lstrip()


def compose_retrieval_question(question: str, conversation_context: str = "") -> str:
    """
    Merge prior drive Q&A into the text used for keyword search and question-focus.
    """
    q = question.strip()
    context = normalize_conversation_context(conversation_context)
    if not q:
        return q
    if not context:
        return q
    if is_follow_up_question(q) or len(q) < 48:
        return f"{context}\n\nCurrent question: {q}"
    return f"{context}\n\nAlso answer: {q}"
