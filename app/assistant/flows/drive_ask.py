from __future__ import annotations

from googleapiclient.errors import HttpError

from app.assistant.prompts import DRIVE_ASK_PROMPT
from app.integrations.google_drive import (
    GoogleDriveAccessError,
    GoogleDriveAuthenticationError,
    GoogleDriveBinaryNotSupportedError,
    GoogleDriveNotFoundError,
    format_file_content,
    read_file_content,
)
from app.integrations.google_drive.context_store import (
    DriveCacheMissingError,
    load_cache_text,
)
from app.llm.factory import get_llm_client
from app.runtime.activity import activity
from app.runtime.status_copy import THINKING_DETAIL, THINKING_TITLE


def answer_from_file_text(
    *,
    name: str,
    content: str,
    truncated: bool,
    question: str,
) -> str:
    file_body = format_file_content(name, content, truncated=truncated)
    user_message = f"{file_body}\n\nQuestion: {question}"
    client = get_llm_client()
    return client.complete(
        messages=[
            {"role": "system", "content": DRIVE_ASK_PROMPT},
            {"role": "user", "content": user_message},
        ]
    ).strip()


class DriveAskFlow:
    """Deterministic Drive Q&A: read file text once, answer with one LLM call."""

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
