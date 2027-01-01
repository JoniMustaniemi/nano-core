from __future__ import annotations

from app.assistant.flows.drive_ask import DriveAskLlmError, _complete_or_raise
from app.assistant.prompts import (
    DRIVE_CACHE_NORMALIZE_CHUNK_PROMPT,
    DRIVE_CACHE_NORMALIZE_PROMPT,
    DRIVE_CACHE_NORMALIZE_REDUCE_PROMPT,
)
from app.config import get_settings
from app.integrations.google_drive.chunking import iter_text_chunks
from app.integrations.google_drive.llm_budget import (
    DriveNormalizeCharLimits,
    drive_normalize_char_limits,
)
from app.llm.factory import get_llm_client
from app.runtime.activity import activity
from app.runtime.status_copy import THINKING_DETAIL, THINKING_TITLE

_NORMALIZE_TEMPERATURE = 0.2
_REDUCE_BATCH_SIZE = 4


def normalize_drive_cache_text(*, name: str, raw: str) -> str:
    """
    Reorganize extracted file text into a readable document (one-time at cache).
    """
    text = str(raw or "")
    if not text.strip():
        return text

    settings = get_settings()
    if not settings.google_drive_cache_normalize_enabled:
        return text

    activity.working(
        title=THINKING_TITLE,
        detail=THINKING_DETAIL,
        source="assistant.drive_cache_normalize",
    )
    try:
        limits = drive_normalize_char_limits(name=name, max_output_tokens=_normalize_max_tokens())
        if len(text) <= limits.single_shot_chars:
            try:
                return _normalize_single_shot(name=name, raw=text)
            except DriveAskLlmError:
                return _normalize_chunked(name=name, raw=text, limits=limits)
        return _normalize_chunked(name=name, raw=text, limits=limits)
    finally:
        activity.release_to_idle(source="assistant.drive_cache_normalize")


def _normalize_max_tokens() -> int:
    settings = get_settings()
    return max(settings.google_drive_cache_normalize_max_tokens, settings.llm_max_tokens)


def _normalize_single_shot(*, name: str, raw: str) -> str:
    user_message = f"File: {name}\n\n{text_excerpt_label()}\n\n{raw}"
    client = get_llm_client()
    return _complete_or_raise(
        client,
        [
            {"role": "system", "content": DRIVE_CACHE_NORMALIZE_PROMPT},
            {"role": "user", "content": user_message},
        ],
        max_tokens=_normalize_max_tokens(),
        temperature=_NORMALIZE_TEMPERATURE,
    )


def _normalize_chunked(*, name: str, raw: str, limits: DriveNormalizeCharLimits) -> str:
    settings = get_settings()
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
    for index, chunk in enumerate(chunks, start=1):
        user_message = (
            f"File: {name} (part {index} of {len(chunks)})\n\n{text_excerpt_label()}\n\n{chunk}"
        )
        try:
            part = _complete_or_raise(
                client,
                [
                    {"role": "system", "content": DRIVE_CACHE_NORMALIZE_CHUNK_PROMPT},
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
        )
    except DriveAskLlmError:
        return _concat_normalized_parts(name=name, parts=parts, chunks_dropped=chunks_dropped)


def _merge_normalized_parts(
    *,
    name: str,
    parts: list[str],
    chunks_dropped: bool,
    reduce_max_chars: int,
) -> str:
    total_len = sum(len(part) for part in parts)
    if len(parts) == 1:
        return parts[0]
    if total_len <= reduce_max_chars:
        return _reduce_parts(name=name, parts=parts, chunks_dropped=chunks_dropped)

    reduced: list[str] = list(parts)
    while len(reduced) > 1:
        next_level: list[str] = []
        for start in range(0, len(reduced), _REDUCE_BATCH_SIZE):
            batch = reduced[start : start + _REDUCE_BATCH_SIZE]
            if len(batch) == 1:
                next_level.append(batch[0])
                continue
            batch_len = sum(len(item) for item in batch)
            if batch_len <= reduce_max_chars:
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
