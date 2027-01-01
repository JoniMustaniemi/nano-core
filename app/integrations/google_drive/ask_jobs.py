from __future__ import annotations

from collections.abc import Callable

from app.assistant.flows.drive_ask import DriveAskLlmError
from app.config import get_settings
from app.integrations.google_drive.ask_job_store import (
    DriveAskJobSnapshot,
    finish_drive_ask_job,
    read_drive_ask_job,
    reset_drive_ask_job,
    start_drive_ask_job,
    update_drive_ask_job_progress,
)
from app.integrations.google_drive.context_store import DriveCacheMissingError
from app.integrations.google_drive.user_copy import drive_http_detail
from app.runtime.background import run_background

__all__ = [
    "DriveAskJobSnapshot",
    "read_drive_ask_job",
    "reset_drive_ask_job",
    "schedule_drive_cached_ask",
]


def schedule_drive_cached_ask(
    question: str,
    *,
    answer_cached: Callable[..., str],
) -> int:
    generation = start_drive_ask_job(question)

    def _run() -> None:
        def _progress(phase: str, step: int | None = None, total: int | None = None) -> None:
            update_drive_ask_job_progress(
                generation=generation,
                phase=phase,
                step=step,
                total=total,
            )

        try:
            content = answer_cached(question.strip(), on_progress=_progress)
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
        except Exception as exc:
            finish_drive_ask_job(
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
