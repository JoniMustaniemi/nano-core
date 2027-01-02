from __future__ import annotations

import re
from collections.abc import Sequence

from app.config import drive_ask_grounding_enabled
from app.integrations.google_drive.question_intent import is_drive_summary_question
from app.integrations.google_drive.relevant_excerpt import document_anchored_topics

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


_URL_PATTERN = re.compile(r"https?://\S+|www\.\S+", re.IGNORECASE)
_SALIENT_TOKEN = re.compile(r"[A-Za-zåäöÅÄÖ]{10,}")
_TITLE_CASE_PHRASE = re.compile(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+\b")


def _normalize_url_fragment(url: str) -> str:
    return url.rstrip(".,);]>\"'").lower()


def _urls_in_text(text: str) -> list[str]:
    return [_normalize_url_fragment(match.group(0)) for match in _URL_PATTERN.finditer(text)]


def answer_has_unsourced_urls(answer: str, source_material: str) -> bool:
    answer_urls = _urls_in_text(answer)
    if not answer_urls:
        return False
    source_lower = source_material.lower()
    return any(url not in source_lower for url in answer_urls)


def answer_has_unsourced_high_salience_tokens(
    answer: str,
    source_material: str,
    question: str,
    *,
    extra_terms: Sequence[str] = (),
) -> bool:
    """Flag distinctive tokens/phrases in the answer that do not appear in the source."""
    source_lower = source_material.lower()
    anchors = {
        token.lower()
        for token in document_anchored_topics(question, source_material, extra_terms=extra_terms)
    }
    for match in _TITLE_CASE_PHRASE.finditer(answer):
        phrase = match.group(0).strip()
        if phrase.lower() in source_lower:
            continue
        if phrase.lower() in anchors:
            continue
        return True
    for match in _SALIENT_TOKEN.finditer(answer):
        token = match.group(0)
        lowered = token.lower()
        if lowered in source_lower:
            continue
        if lowered in anchors:
            continue
        if any(lowered.startswith(anchor) or anchor.startswith(lowered) for anchor in anchors):
            continue
        return True
    return False


def answer_fails_deterministic_grounding(
    answer: str,
    source_material: str,
    question: str,
    *,
    extra_terms: Sequence[str] = (),
) -> bool:
    del question, extra_terms  # reserved for future heuristics; URLs are the hard guard today
    if not drive_ask_grounding_enabled():
        return False
    stripped = answer.strip()
    material = source_material.strip()
    if not stripped or not material:
        return False
    return answer_has_unsourced_urls(stripped, material)
