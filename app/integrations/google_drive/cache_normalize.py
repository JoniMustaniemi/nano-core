from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.assistant.flows.drive_ask import DriveAskLlmError, _complete_or_raise
from app.assistant.prompts import (
    DRIVE_CACHE_NORMALIZE_CHUNK_PROMPT,
    DRIVE_CACHE_NORMALIZE_PROMPT,
    DRIVE_CACHE_NORMALIZE_REDUCE_PROMPT,
    DRIVE_CACHE_NORMALIZE_RETRY_PROMPT,
)
from app.config import get_settings
from app.integrations.google_drive.chunking import iter_text_chunks
from app.integrations.google_drive.llm_budget import (
    DriveNormalizeCharLimits,
    drive_normalize_char_limits,
)
from app.integrations.google_drive.structure_preparse import detect_content_kind, structure_preparse
from app.integrations.google_drive.tidy_quality_gate import tidy_passes_quality_gate
from app.integrations.google_drive.user_copy import drive_http_detail
from app.llm.factory import get_llm_client
from app.runtime.activity import activity
from app.runtime.status_copy import THINKING_DETAIL, THINKING_TITLE

_NORMALIZE_TEMPERATURE = 0.2
_REDUCE_BATCH_SIZE = 4

DriveNormalizeProgress = Callable[[str, int | None, int | None], None]


def _emit_progress(
    on_progress: DriveNormalizeProgress | None,
    phase: str,
    step: int | None = None,
    total: int | None = None,
) -> None:
    if on_progress is not None:
        on_progress(phase, step, total)


@dataclass(frozen=True, slots=True)
class NormalizeCacheResult:
    text: str
    applied: bool
    method: str
    error: str | None = None


def normalize_drive_cache_text(
    *,
    name: str,
    raw: str,
    on_progress: DriveNormalizeProgress | None = None,
) -> NormalizeCacheResult:
    """Reorganize extracted file text into a readable document (one-time at cache)."""
    text = str(raw or "")
    if not text.strip():
        return NormalizeCacheResult(text=text, applied=False, method="failed")

    settings = get_settings()
    if not settings.google_drive_cache_normalize_enabled:
        return NormalizeCacheResult(text=text, applied=False, method="disabled")

    _emit_progress(on_progress, "preparse")
    preparsed = structure_preparse(text)

    activity.working(
        title=THINKING_TITLE,
        detail=THINKING_DETAIL,
        source="assistant.drive_cache_normalize",
    )
    try:
        limits = drive_normalize_char_limits(name=name, max_output_tokens=_normalize_max_tokens())
        llm_error: str | None = None
        try:
            tidy = _normalize_with_llm(
                name=name,
                raw=preparsed,
                limits=limits,
                on_progress=on_progress,
            )
            if tidy_passes_quality_gate(raw=preparsed, tidy=tidy):
                return NormalizeCacheResult(
                    text=tidy,
                    applied=True,
                    method="llm_document",
                )
            retry = _normalize_with_llm(
                name=name,
                raw=preparsed,
                limits=limits,
                retry=True,
                on_progress=on_progress,
            )
            if tidy_passes_quality_gate(raw=preparsed, tidy=retry):
                return NormalizeCacheResult(
                    text=retry,
                    applied=True,
                    method="llm_document",
                )
            llm_error = "Tidy did not add enough structure."
            fallback_text = retry if retry.strip() else tidy
        except DriveAskLlmError as exc:
            llm_error = drive_http_detail(exc)
            fallback_text = preparsed

        rules_improved = preparsed.strip() != text.strip()
        if rules_improved:
            return NormalizeCacheResult(
                text=preparsed,
                applied=True,
                method="rules_only",
                error=llm_error,
            )
        return NormalizeCacheResult(
            text=fallback_text if fallback_text.strip() else text,
            applied=False,
            method="failed",
            error=llm_error,
        )
    finally:
        activity.release_to_idle(source="assistant.drive_cache_normalize")


def _normalize_with_llm(
    *,
    name: str,
    raw: str,
    limits: DriveNormalizeCharLimits,
    retry: bool = False,
    on_progress: DriveNormalizeProgress | None = None,
) -> str:
    if len(raw) <= limits.single_shot_chars:
        try:
            return _normalize_single_shot(
                name=name,
                raw=raw,
                retry=retry,
                on_progress=on_progress,
            )
        except DriveAskLlmError:
            return _normalize_chunked(
                name=name,
                raw=raw,
                limits=limits,
                retry=retry,
                on_progress=on_progress,
            )
    return _normalize_chunked(
        name=name,
        raw=raw,
        limits=limits,
        retry=retry,
        on_progress=on_progress,
    )


def _normalize_max_tokens() -> int:
    settings = get_settings()
    return max(settings.google_drive_cache_normalize_max_tokens, settings.llm_max_tokens)


def _kind_hint(raw: str) -> str:
    kind = detect_content_kind(raw)
    if kind == "sheet_heavy":
        return "Detected sheet-like rows: expand multi-column lines, bullets under headings."
    if kind == "prose":
        return "Detected prose: use paragraphs and headings, not one wall of text."
    return "Detected mixed layout: combine headings, lists, and labeled values."


def _normalize_single_shot(
    *,
    name: str,
    raw: str,
    retry: bool = False,
    on_progress: DriveNormalizeProgress | None = None,
) -> str:
    _emit_progress(on_progress, "model_retry" if retry else "model")
    prompt = DRIVE_CACHE_NORMALIZE_RETRY_PROMPT if retry else DRIVE_CACHE_NORMALIZE_PROMPT
    user_message = f"File: {name}\n{_kind_hint(raw)}\n\n{text_excerpt_label()}\n\n{raw}"
    client = get_llm_client()
    return _complete_or_raise(
        client,
        [
            {"role": "system", "content": prompt},
            {"role": "user", "content": user_message},
        ],
        max_tokens=_normalize_max_tokens(),
        temperature=_NORMALIZE_TEMPERATURE,
    )


def _normalize_chunked(
    *,
    name: str,
    raw: str,
    limits: DriveNormalizeCharLimits,
    retry: bool = False,
    on_progress: DriveNormalizeProgress | None = None,
) -> str:
    settings = get_settings()
    prompt = DRIVE_CACHE_NORMALIZE_RETRY_PROMPT if retry else DRIVE_CACHE_NORMALIZE_CHUNK_PROMPT
    chunks, chunks_dropped = iter_text_chunks(
        raw,
        size=limits.chunk_chars,
        overlap=settings.google_drive_cache_normalize_chunk_overlap,
        max_chunks=settings.google_drive_cache_normalize_max_chunks,
    )
    if not chunks:
        return raw

    client = get_llm_client()
    max_tokens = _normalize_max_tokens()
    parts: list[str] = []
    phase = "model_retry" if retry else "model_chunks"
    total_chunks = len(chunks)
    for index, chunk in enumerate(chunks, start=1):
        _emit_progress(on_progress, phase, index, total_chunks)
        user_message = (
            f"File: {name} (part {index} of {len(chunks)})\n{_kind_hint(chunk)}\n\n"
            f"{text_excerpt_label()}\n\n{chunk}"
        )
        try:
            part = _complete_or_raise(
                client,
                [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": user_message},
                ],
                max_tokens=max_tokens,
                temperature=_NORMALIZE_TEMPERATURE,
            )
        except DriveAskLlmError:
            parts.append(f"```\n{chunk.strip()}\n```")
            continue
        stripped = part.strip()
        if stripped:
            parts.append(stripped)

    if not parts:
        raise DriveAskLlmError("Normalization produced no output.")

    try:
        return _merge_normalized_parts(
            name=name,
            parts=parts,
            chunks_dropped=chunks_dropped,
            reduce_max_chars=limits.reduce_max_chars,
            on_progress=on_progress,
        )
    except DriveAskLlmError:
        return _concat_normalized_parts(name=name, parts=parts, chunks_dropped=chunks_dropped)


def _merge_normalized_parts(
    *,
    name: str,
    parts: list[str],
    chunks_dropped: bool,
    reduce_max_chars: int,
    on_progress: DriveNormalizeProgress | None = None,
) -> str:
    total_len = sum(len(part) for part in parts)
    if len(parts) == 1:
        return parts[0]
    if total_len <= reduce_max_chars:
        _emit_progress(on_progress, "model_merge", 1, 1)
        return _reduce_parts(name=name, parts=parts, chunks_dropped=chunks_dropped)

    reduced: list[str] = list(parts)
    merge_pass = 0
    while len(reduced) > 1:
        merge_pass += 1
        next_level: list[str] = []
        batch_count = (len(reduced) + _REDUCE_BATCH_SIZE - 1) // _REDUCE_BATCH_SIZE
        batch_index = 0
        for start in range(0, len(reduced), _REDUCE_BATCH_SIZE):
            batch_index += 1
            batch = reduced[start : start + _REDUCE_BATCH_SIZE]
            if len(batch) == 1:
                next_level.append(batch[0])
                continue
            batch_len = sum(len(item) for item in batch)
            if batch_len <= reduce_max_chars:
                _emit_progress(on_progress, "model_merge", batch_index, batch_count)
                next_level.append(_reduce_parts(name=name, parts=batch, chunks_dropped=False))
            else:
                next_level.extend(batch)
        if len(next_level) == len(reduced):
            return _concat_normalized_parts(name=name, parts=parts, chunks_dropped=chunks_dropped)
        reduced = next_level

    return reduced[0]


def _reduce_parts(*, name: str, parts: list[str], chunks_dropped: bool) -> str:
    merged_input = "\n\n---\n\n".join(parts)
    partial_note = ""
    if chunks_dropped:
        partial_note = (
            "\n\n(Note: the source text was partial; some trailing content was not included.)"
        )

    reduce_user = f"File: {name}\n\nExcerpts to merge:\n\n{merged_input}{partial_note}"
    client = get_llm_client()
    return _complete_or_raise(
        client,
        [
            {"role": "system", "content": DRIVE_CACHE_NORMALIZE_REDUCE_PROMPT},
            {"role": "user", "content": reduce_user},
        ],
        max_tokens=_normalize_max_tokens(),
        temperature=_NORMALIZE_TEMPERATURE,
    )


def _concat_normalized_parts(
    *,
    name: str,
    parts: list[str],
    chunks_dropped: bool,
) -> str:
    lines = [f"# {name}", ""]
    if chunks_dropped:
        lines.append("(Partial source: trailing content was omitted from normalization.)")
        lines.append("")
    for index, part in enumerate(parts, start=1):
        lines.append(f"## Part {index}")
        lines.append("")
        lines.append(part)
        lines.append("")
    return "\n".join(lines).strip()


def text_excerpt_label() -> str:
    return "Extracted text (reorganize without losing facts):"
