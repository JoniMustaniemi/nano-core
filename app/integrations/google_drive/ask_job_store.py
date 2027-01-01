from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from app.config import get_settings

AskJobStatus = Literal["idle", "pending", "ready", "error"]

_lock = threading.Lock()
_ASK_JOB_FILE = "ask_job.json"
_generation = 0


@dataclass
class DriveAskJobSnapshot:
    status: AskJobStatus
    question: str | None = None
    content: str | None = None
    detail: str | None = None
    job_id: int = 0
    generation: int = 0
    started_at: str | None = None
    phase: str | None = None
    step: int | None = None
    total: int | None = None


@dataclass(slots=True)
class _AskJobRecord:
    generation: int
    status: Literal["pending", "ready", "error"]
    question: str
    content: str | None = None
    detail: str | None = None
    started_at: str = ""
    phase: str | None = "starting"
    step: int | None = None
    total: int | None = None


def _cache_root() -> Path:
    return Path(get_settings().google_drive_cache_dir)


def _job_path() -> Path:
    return _cache_root() / _ASK_JOB_FILE


def _load_record() -> _AskJobRecord | None:
    path = _job_path()
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    status = data.get("status")
    if status not in ("pending", "ready", "error"):
        return None
    phase = data.get("phase")
    return _AskJobRecord(
        generation=int(data.get("generation", 0)),
        status=status,
        question=str(data.get("question", "")),
        content=str(data["content"]) if data.get("content") is not None else None,
        detail=str(data["detail"]) if data.get("detail") is not None else None,
        started_at=str(data.get("started_at", "")),
        phase=str(phase) if phase is not None else None,
        step=int(data["step"]) if data.get("step") is not None else None,
        total=int(data["total"]) if data.get("total") is not None else None,
    )


def _save_record(record: _AskJobRecord) -> None:
    root = _cache_root()
    root.mkdir(parents=True, exist_ok=True)
    path = _job_path()
    tmp = path.with_suffix(".json.new")
    tmp.write_text(json.dumps(asdict(record), indent=2), encoding="utf-8")
    tmp.replace(path)


def reset_drive_ask_job() -> None:
    global _generation
    with _lock:
        _generation = 0
        _job_path().unlink(missing_ok=True)


def read_drive_ask_job(*, job_id: int | None = None) -> DriveAskJobSnapshot:
    with _lock:
        record = _load_record()
        if record is None:
            return DriveAskJobSnapshot(status="idle")
        if job_id is not None and job_id > 0 and record.generation != job_id:
            return DriveAskJobSnapshot(status="idle", job_id=job_id)
        return DriveAskJobSnapshot(
            status=record.status,
            question=record.question,
            content=record.content,
            detail=record.detail,
            job_id=record.generation,
            generation=record.generation,
            started_at=record.started_at or None,
            phase=record.phase,
            step=record.step,
            total=record.total,
        )


def start_drive_ask_job(question: str) -> int:
    global _generation
    text = question.strip()
    if not text:
        raise ValueError("question is required")
    with _lock:
        record_on_disk = _load_record()
        next_gen = (record_on_disk.generation + 1) if record_on_disk else 1
        _generation = max(_generation, next_gen)
        generation = _generation
        record = _AskJobRecord(
            generation=generation,
            status="pending",
            question=text,
            started_at=datetime.now(UTC).isoformat(),
            phase="starting",
        )
        _save_record(record)
        return generation


def update_drive_ask_job_progress(
    *,
    generation: int,
    phase: str,
    step: int | None = None,
    total: int | None = None,
) -> None:
    with _lock:
        record = _load_record()
        if record is None or record.generation != generation:
            return
        if record.status != "pending":
            return
        record.phase = phase
        record.step = step
        record.total = total
        _save_record(record)


def finish_drive_ask_job(
    *,
    generation: int,
    status: Literal["ready", "error"],
    content: str | None = None,
    detail: str | None = None,
) -> None:
    with _lock:
        record = _load_record()
        if record is None or record.generation != generation:
            return
        if record.status != "pending":
            return
        record.status = status
        record.content = content
        record.detail = detail
        record.phase = None
        record.step = None
        record.total = None
        _save_record(record)
