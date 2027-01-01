from __future__ import annotations

import re

from app.integrations.google_drive.relevant_excerpt import salient_content_tokens

_MAX_CONTEXT_CHARS = 2400

_FOLLOW_UP_HINTS = re.compile(
    r"\b("
    r"it|its|they|them|those|"
    r"the\s+skill|the\s+same|"
    r"level\s+it|level\s+that|level\s+this|"
    r"how\s+do\s+i\s+level|how\s+to\s+level"
    r")\b",
    re.IGNORECASE,
)

_NON_TOPIC_SALIENT = frozenset(
    {
        "about",
        "interested",
        "tell",
        "please",
        "thanks",
        "thank",
        "hello",
        "nice",
    }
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


def _prior_user_text(conversation_context: str) -> str:
    lines: list[str] = []
    for line in conversation_context.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("user:"):
            lines.append(stripped.split(":", 1)[1].strip())
    return "\n".join(lines)


def introduces_new_topic(question: str, conversation_context: str) -> bool:
    """True when the question names a subject not present in prior user turns."""
    prior = _prior_user_text(conversation_context).lower()
    if not prior.strip():
        return False
    for token in salient_content_tokens(question, max_tokens=12):
        key = token.lower()
        if len(key) < 5 or key in _NON_TOPIC_SALIENT:
            continue
        if key in prior:
            continue
        return True
    return False


def should_attach_conversation_context(question: str, conversation_context: str) -> bool:
    q = question.strip()
    context = normalize_conversation_context(conversation_context)
    if not q or not context:
        return False
    if is_follow_up_question(q):
        return True
    if introduces_new_topic(q, context):
        return False
    return len(q) < 48


def effective_conversation_context(question: str, conversation_context: str) -> str:
    context = normalize_conversation_context(conversation_context)
    if should_attach_conversation_context(question, context):
        return context
    return ""


def compose_retrieval_question(question: str, conversation_context: str = "") -> str:
    """
    Merge prior drive Q&A into the text used for keyword search and question-focus.
    """
    q = question.strip()
    context = effective_conversation_context(q, conversation_context)
    if not q:
        return q
    if not context:
        return q
    return f"{context}\n\nCurrent question: {q}"
