from __future__ import annotations

import logging
from collections.abc import Callable

from app.assistant.flows.drive_ask import DriveAskLlmError
from app.config import get_settings
from app.integrations.google_drive.ask_job_store import (
    DriveAskJobSnapshot,
    finish_drive_ask_job,
    read_drive_ask_job,
    reset_drive_ask_job,
    start_drive_ask_job,
)
from app.integrations.google_drive.context_store import DriveCacheMissingError
from app.integrations.google_drive.user_copy import drive_http_detail, drive_user_text
from app.runtime.background import run_background

logger = logging.getLogger(__name__)

__all__ = [
    "DriveAskJobSnapshot",
    "read_drive_ask_job",
    "reset_drive_ask_job",
    "schedule_drive_cached_ask",
]


def schedule_drive_cached_ask(
    question: str,
    *,
    conversation_context: str = "",
    answer_cached: Callable[..., str],
) -> int:
    ctx = (conversation_context or "").strip()[:2400]
    generation = start_drive_ask_job(
        question,
        conversation_context=ctx,
    )

    def _run() -> None:
        try:
            content = answer_cached(
                question.strip(),
                conversation_context=ctx,
            )
            finish_drive_ask_job(generation=generation, status="ready", content=content)
        except DriveCacheMissingError as exc:
            finish_drive_ask_job(
                generation=generation,
                status="error",
                detail=drive_http_detail(exc),
            )
        except DriveAskLlmError as exc:
            finish_drive_ask_job(
                generation=generation,
                status="error",
                detail=drive_http_detail(exc),
            )
        except Exception:
            logger.exception("Drive ask background job failed")
            finish_drive_ask_job(
                generation=generation,
                status="error",
                detail=drive_user_text("llm_failure"),
            )

    settings = get_settings()
    if settings.google_drive_ask_background:
        run_background(_run, label="drive-ask")
        return generation
    _run()
    return generation
