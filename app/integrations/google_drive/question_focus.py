from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.assistant.prompts import DRIVE_ASK_QUESTION_FOCUS_PROMPT
from app.config import get_settings
from app.integrations.google_drive.relevant_excerpt import (
    _CONTENT_STOPWORDS,
    salient_content_tokens,
)
from app.llm.protocol import LLMClient

_MAX_RETRIEVAL_TERMS = 14
_MIN_TERM_LEN = 3


@dataclass(frozen=True)
class DriveQuestionFocus:
    """User question plus LLM-inferred terms for document keyword search."""

    question: str
    retrieval_terms: tuple[str, ...] = ()
    intent_summary: str = ""

    @property
    def extra_terms(self) -> tuple[str, ...]:
        return self.retrieval_terms


def _parse_focus_payload(raw: str) -> dict[str, object] | None:
    stripped = raw.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        stripped = "\n".join(lines[1:-1] if len(lines) > 2 else lines).strip()
    try:
        payload = json.loads(stripped)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _tokenize_focus_phrase(phrase: str) -> list[str]:
    text = phrase.strip().lower()
    if not text:
        return []
    out: list[str] = []
    for word in re.findall(r"[\wåäöÅÄÖ]+", text):
        if len(word) < _MIN_TERM_LEN or word in _CONTENT_STOPWORDS:
            continue
        out.append(word)
    return out


def sanitize_retrieval_terms(candidates: Sequence[str]) -> tuple[str, ...]:
    merged: list[str] = []
    seen: set[str] = set()
    for item in candidates:
        if not item:
            continue
        pieces = _tokenize_focus_phrase(str(item))
        if not pieces and len(item.strip()) >= _MIN_TERM_LEN:
            pieces = [item.strip().lower()]
        for piece in pieces:
            key = piece.lower()
            if key in seen or key in _CONTENT_STOPWORDS:
                continue
            seen.add(key)
            merged.append(piece)
            if len(merged) >= _MAX_RETRIEVAL_TERMS:
                return tuple(merged)
    return tuple(merged)


def _terms_from_payload(payload: dict[str, object]) -> tuple[str, ...]:
    raw_terms: list[str] = []
    search = payload.get("search_terms")
    if isinstance(search, list):
        for entry in search:
            if isinstance(entry, str) and entry.strip():
                raw_terms.append(entry.strip())
    intent = payload.get("user_intent")
    if isinstance(intent, str) and intent.strip():
        raw_terms.append(intent.strip())
    return sanitize_retrieval_terms(raw_terms)


def infer_drive_question_focus(
    client: LLMClient,
    question: str,
    *,
    file_name: str | None = None,
    content_outline: str = "",
) -> DriveQuestionFocus:
    """Ask the LLM what topic to search for in the file (keywords only, no answer)."""
    q = question.strip()
    if not q:
        return DriveQuestionFocus(question=question)
    settings = get_settings()
    if not settings.google_drive_ask_question_focus:
        return DriveQuestionFocus(question=question)

    name = (file_name or "").strip()
    name_line = f"Cached file name: {name}\n" if name else ""
    outline = content_outline.strip()
    outline_block = (
        f"Document outline (topics/headings from cached text):\n{outline}\n\n" if outline else ""
    )
    user_message = f"{name_line}{outline_block}User message:\n{q}"
    try:
        raw = client.complete(
            messages=[
                {"role": "system", "content": DRIVE_ASK_QUESTION_FOCUS_PROMPT},
                {"role": "user", "content": user_message},
            ],
            max_tokens=220,
            temperature=0.0,
        ).strip()
    except Exception:
        return DriveQuestionFocus(question=question)

    payload = _parse_focus_payload(raw)
    if payload is None:
        return DriveQuestionFocus(question=question)

    retrieval_terms = _terms_from_payload(payload)
    fallback = tuple(salient_content_tokens(q, max_tokens=8))
    if not retrieval_terms:
        retrieval_terms = sanitize_retrieval_terms(fallback)
    else:
        retrieval_terms = sanitize_retrieval_terms((*retrieval_terms, *fallback))

    intent_summary = ""
    intent = payload.get("user_intent")
    if isinstance(intent, str):
        intent_summary = intent.strip()

    return DriveQuestionFocus(
        question=question,
        retrieval_terms=retrieval_terms,
        intent_summary=intent_summary,
    )
