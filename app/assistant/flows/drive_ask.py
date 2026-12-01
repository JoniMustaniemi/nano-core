from __future__ import annotations

from googleapiclient.errors import HttpError

from app.assistant.prompts import (
    DRIVE_ASK_CHUNK_PROMPT,
    DRIVE_ASK_PROMPT,
    DRIVE_ASK_REDUCE_PROMPT,
)
from app.config import get_settings
from app.integrations.google_drive import (
    GoogleDriveAccessError,
    GoogleDriveAuthenticationError,
    GoogleDriveBinaryNotSupportedError,
    GoogleDriveNotFoundError,
    format_file_content,
    read_file_content,
)
from app.integrations.google_drive.chunking import iter_text_chunks
from app.integrations.google_drive.context_store import (
    DriveCacheMissingError,
    load_cache_text,
)
from app.llm.factory import get_llm_client
from app.llm.protocol import LLMClient
from app.llm.providers.shared import unavailable_message
from app.runtime.activity import activity
from app.runtime.status_copy import THINKING_DETAIL, THINKING_TITLE

_DRIVE_LLM_FAILURE = (
    "The language model could not complete this request. "
    "The file may be too large for one pass, or the model is busy. Try again shortly."
)
_EMPTY_LLM_RESPONSE = "Local LLM returned an empty response."
_NONE_MARKERS = frozenset({"NONE", "none", "None"})


class DriveAskLlmError(RuntimeError):
    """Raised when the LLM fails during Drive Q&A."""


def _complete_or_raise(client: LLMClient, messages: list[dict[str, str]]) -> str:
    content = client.complete(messages=messages).strip()
    if not content or content == unavailable_message() or content == _EMPTY_LLM_RESPONSE:
        raise DriveAskLlmError(_DRIVE_LLM_FAILURE)
    return content


def _is_none_note(note: str) -> bool:
    stripped = note.strip()
    return stripped in _NONE_MARKERS or stripped.upper() == "NONE"


def answer_from_file_text(
    *,
    name: str,
    content: str,
    truncated: bool,
    question: str,
) -> str:
    settings = get_settings()
    if len(content) <= settings.google_drive_ask_single_shot_chars:
        return _answer_single_shot(
            name=name, content=content, truncated=truncated, question=question
        )
    return _answer_chunked(name=name, content=content, truncated=truncated, question=question)


def _answer_single_shot(
    *,
    name: str,
    content: str,
    truncated: bool,
    question: str,
) -> str:
    file_body = format_file_content(name, content, truncated=truncated)
    user_message = f"{file_body}\n\nQuestion: {question}"
    client = get_llm_client()
    return _complete_or_raise(
        client,
        [
            {"role": "system", "content": DRIVE_ASK_PROMPT},
            {"role": "user", "content": user_message},
        ],
    )


def _answer_chunked(
    *,
    name: str,
    content: str,
    truncated: bool,
    question: str,
) -> str:
    settings = get_settings()
    chunks, chunks_dropped = iter_text_chunks(
        content,
        size=settings.google_drive_ask_chunk_chars,
        overlap=settings.google_drive_ask_chunk_overlap,
        max_chunks=settings.google_drive_ask_max_chunks,
    )
    partial = truncated or chunks_dropped
    client = get_llm_client()
    notes: list[str] = []

    for index, chunk in enumerate(chunks, start=1):
        user_message = (
            f"File: {name} (part {index} of {len(chunks)})\n\n{chunk}\n\nQuestion: {question}"
        )
        note = _complete_or_raise(
            client,
            [
                {"role": "system", "content": DRIVE_ASK_CHUNK_PROMPT},
                {"role": "user", "content": user_message},
            ],
        )
        if not _is_none_note(note):
            notes.append(note.strip())

    if not notes:
        return (
            "I could not find anything in the file text that answers that question."
            if question.strip()
            else "I could not find relevant information in the file."
        )

    collected = "\n".join(f"- {line}" if not line.startswith("-") else line for line in notes)
    partial_note = ""
    if partial:
        partial_note = (
            "\n\n(Notes are from part of the file only; export or chunk limit may apply.)"
        )
    reduce_user = f"Collected notes:\n{collected}{partial_note}\n\nQuestion: {question}"
    return _complete_or_raise(
        client,
        [
            {"role": "system", "content": DRIVE_ASK_REDUCE_PROMPT},
            {"role": "user", "content": reduce_user},
        ],
    )


class DriveAskFlow:
    """Deterministic Drive Q&A: read file text, answer with one or more LLM calls."""

    def answer(self, *, file_id: str, question: str) -> str:
        activity.working(
            title=THINKING_TITLE,
            detail=THINKING_DETAIL,
            source="assistant.drive_ask",
        )
        try:
            name, content, truncated = read_file_content(file_id)
            return answer_from_file_text(
                name=name,
                content=content,
                truncated=truncated,
                question=question,
            )
        finally:
            activity.release_to_idle(source="assistant.drive_ask")

    def answer_cached(self, question: str) -> str:
        activity.working(
            title=THINKING_TITLE,
            detail=THINKING_DETAIL,
            source="assistant.drive_ask",
        )
        try:
            name, content, truncated = load_cache_text()
            return answer_from_file_text(
                name=name,
                content=content,
                truncated=truncated,
                question=question,
            )
        finally:
            activity.release_to_idle(source="assistant.drive_ask")


def drive_ask_user_message_for_error(exc: BaseException) -> str:
    """Map Drive integration errors to chat-visible text (HTTP 200 on /api/chat)."""
    if isinstance(exc, DriveAskLlmError):
        return str(exc)
    if isinstance(exc, DriveCacheMissingError):
        return str(exc)
    if isinstance(exc, GoogleDriveAuthenticationError):
        return str(exc)
    if isinstance(exc, GoogleDriveNotFoundError):
        return str(exc)
    if isinstance(exc, GoogleDriveAccessError):
        return str(exc)
    if isinstance(exc, GoogleDriveBinaryNotSupportedError):
        return str(exc)
    if isinstance(exc, HttpError):
        return f"Google Drive API request failed: {exc}"
    raise exc
