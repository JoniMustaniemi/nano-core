from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from app.assistant.flows.drive_ask import DriveAskLlmError
from app.config import get_settings
from app.integrations.google_drive.context_store import DriveCacheMissingError
from app.integrations.google_drive.user_copy import drive_http_detail
from app.runtime.background import run_background

AskJobStatus = Literal["idle", "pending", "ready", "error"]

_lock = threading.Lock()
_generation = 0


@dataclass
class DriveAskJobSnapshot:
    status: AskJobStatus
    question: str | None = None
    content: str | None = None
    detail: str | None = None
    generation: int = 0
    started_at: str | None = None


@dataclass(slots=True)
class _AskJob:
    generation: int
    status: Literal["pending", "ready", "error"]
    question: str
    content: str | None = None
    detail: str | None = None
    started_at: str = ""


_job: _AskJob | None = None


def read_drive_ask_job() -> DriveAskJobSnapshot:
    with _lock:
        if _job is None:
            return DriveAskJobSnapshot(status="idle")
        return DriveAskJobSnapshot(
            status=_job.status,
            question=_job.question,
            content=_job.content,
            detail=_job.detail,
            generation=_job.generation,
            started_at=_job.started_at or None,
        )


def reset_drive_ask_job() -> None:
    """Clear in-memory ask state (tests)."""
    global _job
    with _lock:
        _job = None


def _finish_job(
    *,
    generation: int,
    status: Literal["ready", "error"],
    content: str | None = None,
    detail: str | None = None,
) -> None:
    with _lock:
        if _job is None or _job.generation != generation:
            return
        _job.status = status
        _job.content = content
        _job.detail = detail


def schedule_drive_cached_ask(
    question: str,
    *,
    answer_cached: Callable[[str], str],
) -> int:
    global _generation, _job
    text = question.strip()
    if not text:
        raise ValueError("question is required")

    with _lock:
        _generation += 1
        generation = _generation
        started_at = datetime.now(UTC).isoformat()
        _job = _AskJob(
            generation=generation,
            status="pending",
            question=text,
            started_at=started_at,
        )

    def _run() -> None:
        try:
            content = answer_cached(text)
            _finish_job(generation=generation, status="ready", content=content)
        except DriveCacheMissingError as exc:
            _finish_job(
                generation=generation,
                status="error",
                detail=drive_http_detail(exc),
            )
        except DriveAskLlmError as exc:
            _finish_job(
                generation=generation,
                status="error",
                detail=drive_http_detail(exc),
            )
        except Exception as exc:
            _finish_job(
                generation=generation,
                status="error",
                detail=str(exc) or "Drive ask failed.",
            )

    settings = get_settings()
    if settings.google_drive_ask_background:
        run_background(_run, label="drive-ask")
        return generation
    _run()
    return generation
