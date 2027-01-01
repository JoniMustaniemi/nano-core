from __future__ import annotations

import logging
import threading

from app.config import get_settings
from app.integrations.google_drive.cache_normalize import normalize_drive_cache_text
from app.integrations.google_drive.context_store import (
    DriveCacheStaleError,
    finish_cache_normalization,
    update_cache_normalization_progress,
)
from app.integrations.google_drive.structure_preparse import structure_preparse
from app.runtime.background import run_background

logger = logging.getLogger(__name__)

_normalize_lock = threading.Lock()


def schedule_drive_cache_normalization(
    *,
    file_id: str,
    cached_at: str,
    name: str,
    raw_content: str,
) -> None:
    settings = get_settings()
    if not settings.google_drive_cache_normalize_enabled:
        return

    def _job() -> None:
        with _normalize_lock:
            _run_normalize(
                file_id=file_id,
                cached_at=cached_at,
                name=name,
                raw_content=raw_content,
            )

    if settings.google_drive_cache_normalize_background:
        run_background(_job, label="drive-cache-normalize")
        return
    _job()


def _run_normalize(
    *,
    file_id: str,
    cached_at: str,
    name: str,
    raw_content: str,
) -> None:
    def _progress(phase: str, step: int | None = None, total: int | None = None) -> None:
        try:
            update_cache_normalization_progress(
                file_id=file_id,
                cached_at=cached_at,
                phase=phase,
                step=step,
                total=total,
            )
        except DriveCacheStaleError:
            return

    cache_content = raw_content
    normalization_applied = False
    normalization_error: str | None = None
    normalization_method: str | None = None

    try:
        _progress("queued")
        result = normalize_drive_cache_text(
            name=name,
            raw=raw_content,
            on_progress=_progress,
        )
        cache_content = result.text
        normalization_applied = result.applied
        normalization_method = result.method
        normalization_error = result.error
        if result.error:
            logger.warning(
                "Drive cache normalize finished with method=%s error=%s",
                result.method,
                result.error,
            )
    except Exception as exc:
        logger.warning("Drive cache normalize crashed: %s", exc, exc_info=True)
        preparse = structure_preparse(raw_content)
        normalization_error = str(exc) or "Drive cache normalize failed."
        if preparse.strip() != raw_content.strip():
            cache_content = preparse
            normalization_applied = True
            normalization_method = "rules_only"
        else:
            cache_content = raw_content
            normalization_applied = False
            normalization_method = "failed"

    try:
        _progress("saving")
        finish_cache_normalization(
            file_id=file_id,
            cached_at=cached_at,
            content=cache_content,
            normalization_applied=normalization_applied,
            normalization_error=normalization_error,
            normalization_method=normalization_method,
        )
    except DriveCacheStaleError:
        return
