from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.config import get_settings

_META_FILE = "meta.json"
_CONTENT_FILE = "content.txt"
_RAW_CONTENT_FILE = "content.raw.txt"
_META_NEW = "meta.json.new"
_CONTENT_NEW = "content.txt.new"
_RAW_CONTENT_NEW = "content.raw.txt.new"


class DriveCacheMissingError(FileNotFoundError):
    """Raised when no cached Drive file is available."""


@dataclass(frozen=True, slots=True)
class DriveCacheMeta:
    file_id: str
    name: str
    mime_type: str
    cached_at: str
    truncated: bool
    size: int | None = None
    normalization_applied: bool = False
    normalization_pending: bool = False
    normalization_error: str | None = None
    normalization_method: str | None = None


class DriveCacheStaleError(RuntimeError):
    """Raised when a background update no longer matches the active cache generation."""


def _cache_root() -> Path:
    return Path(get_settings().google_drive_cache_dir)


def cache_exists() -> bool:
    root = _cache_root()
    return (root / _META_FILE).is_file() and (root / _CONTENT_FILE).is_file()


def clear_cache() -> None:
    from app.integrations.google_drive.ask_job_store import reset_drive_ask_job

    root = _cache_root()
    if not root.exists():
        reset_drive_ask_job()
        return
    for path in root.iterdir():
        if path.is_file():
            path.unlink(missing_ok=True)
    reset_drive_ask_job()


def replace_cache(
    *,
    file_id: str,
    name: str,
    mime_type: str,
    content: str,
    truncated: bool,
    size: int | None = None,
    raw_content: str | None = None,
    normalization_applied: bool = False,
    normalization_pending: bool = False,
) -> DriveCacheMeta:
    """
    Replace the singleton Drive text cache on disk (write new files, then swap).
    """
    root = _cache_root()
    root.mkdir(parents=True, exist_ok=True)

    meta = DriveCacheMeta(
        file_id=file_id,
        name=name,
        mime_type=mime_type,
        cached_at=datetime.now(UTC).isoformat(),
        truncated=truncated,
        size=size,
        normalization_applied=normalization_applied,
        normalization_pending=normalization_pending,
    )

    content_new = root / _CONTENT_NEW
    raw_new = root / _RAW_CONTENT_NEW
    meta_new = root / _META_NEW
    content_new.write_text(content, encoding="utf-8")
    raw_payload = raw_content if raw_content is not None else content
    raw_new.write_text(raw_payload, encoding="utf-8")
    meta_new.write_text(json.dumps(asdict(meta), indent=2), encoding="utf-8")

    final_content = root / _CONTENT_FILE
    final_raw = root / _RAW_CONTENT_FILE
    final_meta = root / _META_FILE
    final_content.unlink(missing_ok=True)
    final_raw.unlink(missing_ok=True)
    final_meta.unlink(missing_ok=True)
    content_new.replace(final_content)
    raw_new.replace(final_raw)
    meta_new.replace(final_meta)

    return meta


def load_cache_meta() -> DriveCacheMeta:
    if not cache_exists():
        raise DriveCacheMissingError("No Drive file cached.")

    root = _cache_root()
    data = json.loads((root / _META_FILE).read_text(encoding="utf-8"))
    return DriveCacheMeta(
        file_id=str(data["file_id"]),
        name=str(data["name"]),
        mime_type=str(data["mime_type"]),
        cached_at=str(data["cached_at"]),
        truncated=bool(data["truncated"]),
        size=int(data["size"]) if data.get("size") is not None else None,
        normalization_applied=bool(data.get("normalization_applied", False)),
        normalization_pending=bool(data.get("normalization_pending", False)),
        normalization_error=(
            str(data["normalization_error"])
            if data.get("normalization_error") is not None
            else None
        ),
        normalization_method=(
            str(data["normalization_method"])
            if data.get("normalization_method") is not None
            else None
        ),
    )


def finish_cache_normalization(
    *,
    file_id: str,
    cached_at: str,
    content: str,
    normalization_applied: bool,
    normalization_error: str | None = None,
    normalization_method: str | None = None,
) -> DriveCacheMeta:
    """
    Apply LLM-normalized text when it still matches the cache generation from PUT.
    """
    meta = load_cache_meta()
    if meta.file_id != file_id or meta.cached_at != cached_at:
        raise DriveCacheStaleError("Drive cache was replaced before normalization finished.")

    root = _cache_root()
    updated = DriveCacheMeta(
        file_id=meta.file_id,
        name=meta.name,
        mime_type=meta.mime_type,
        cached_at=meta.cached_at,
        truncated=meta.truncated,
        size=meta.size,
        normalization_applied=normalization_applied,
        normalization_pending=False,
        normalization_error=normalization_error,
        normalization_method=normalization_method,
    )
    content_new = root / _CONTENT_NEW
    meta_new = root / _META_NEW
    content_new.write_text(content, encoding="utf-8")
    meta_new.write_text(json.dumps(asdict(updated), indent=2), encoding="utf-8")
    final_content = root / _CONTENT_FILE
    final_meta = root / _META_FILE
    final_content.unlink(missing_ok=True)
    final_meta.unlink(missing_ok=True)
    content_new.replace(final_content)
    meta_new.replace(final_meta)
    return updated


_MIN_CACHE_CONTENT_RATIO = 0.85


def _prefer_raw_cache_text(*, meta: DriveCacheMeta, content: str, raw: str) -> str:
    normalized = content.strip()
    extracted = raw.strip()
    if not extracted:
        return content
    if not normalized or len(extracted) <= len(normalized):
        return content
    ratio = len(normalized) / len(extracted)
    if meta.normalization_applied and ratio < _MIN_CACHE_CONTENT_RATIO:
        return raw
    return content


def load_cache_text() -> tuple[str, str, bool]:
    meta = load_cache_meta()
    root = _cache_root()
    content = (root / _CONTENT_FILE).read_text(encoding="utf-8")
    raw = load_cache_raw_text()
    resolved = _prefer_raw_cache_text(meta=meta, content=content, raw=raw)
    if (
        resolved != content
        and meta.normalization_applied
        and len(raw.strip()) > len(content.strip())
    ):
        content_path = root / _CONTENT_FILE
        content_path.write_text(resolved, encoding="utf-8")
        if meta.normalization_applied:
            healed = DriveCacheMeta(
                file_id=meta.file_id,
                name=meta.name,
                mime_type=meta.mime_type,
                cached_at=meta.cached_at,
                truncated=meta.truncated,
                size=meta.size,
                normalization_applied=False,
                normalization_pending=False,
                normalization_error=(
                    "Reverted to full extract because the tidy layer dropped too much text."
                ),
                normalization_method="reverted_to_raw",
            )
            (root / _META_FILE).write_text(json.dumps(asdict(healed), indent=2), encoding="utf-8")
    return meta.name, resolved, meta.truncated


def load_cache_raw_text() -> str:
    root = _cache_root()
    raw_path = root / _RAW_CONTENT_FILE
    if raw_path.is_file():
        return raw_path.read_text(encoding="utf-8")
    return (root / _CONTENT_FILE).read_text(encoding="utf-8")


def load_cache_raw_content() -> tuple[str, str, bool]:
    """Return file name, extracted text before LLM normalize, and truncated flag."""
    meta = load_cache_meta()
    return meta.name, load_cache_raw_text(), meta.truncated
