from __future__ import annotations

import re

from app.assistant.flows.drive_ask_align import (
    drive_answer_is_unusable,
    polish_drive_answer_alignment,
)
from app.assistant.flows.drive_ask_quality import (
    answer_uses_outside_knowledge,
    summary_answer_needs_retry,
)
from app.assistant.prompts import (
    DRIVE_ASK_CHUNK_PROMPT,
    DRIVE_ASK_CHUNK_SUMMARY_PROMPT,
    DRIVE_ASK_NARROW_PROMPT,
    DRIVE_ASK_PROMPT,
    DRIVE_ASK_REDUCE_PROMPT,
    DRIVE_ASK_REDUCE_SUMMARY_PROMPT,
    DRIVE_ASK_SUMMARY_PROMPT,
    DRIVE_ASK_UNCERTAIN_PROMPT,
)
from app.config import get_settings
from app.integrations.google_drive import format_file_content, read_file_content
from app.integrations.google_drive.chunking import iter_text_chunks
from app.integrations.google_drive.context_store import load_cache_text
from app.integrations.google_drive.keyword_context import has_keyword_context_hits
from app.integrations.google_drive.llm_budget import DriveAskCharLimits, drive_ask_char_limits
from app.integrations.google_drive.question_intent import (
    DriveQuestionKind,
    classify_drive_question,
)
from app.integrations.google_drive.relevant_excerpt import (
    excerpt_matches_question,
    keyword_search_excerpt,
    select_relevant_chunks,
)
from app.integrations.google_drive.user_copy import drive_http_detail, drive_user_text
from app.llm.factory import get_llm_client
from app.llm.protocol import LLMClient
from app.llm.providers.shared import unavailable_message
from app.runtime.activity import activity
from app.runtime.status_copy import THINKING_DETAIL, THINKING_TITLE

_EMPTY_LLM_RESPONSE = "Local LLM returned an empty response."
_NONE_MARKERS = frozenset({"NONE", "none", "None", "N/A", "n/a", "N/A."})
_SUMMARY_TRUNCATION_NOTE = (
    "Note: the answer must state that only partial file content was available."
)
_REDUCE_BATCH_SIZE = 4


class DriveAskLlmError(RuntimeError):
    """Raised when the LLM fails during Drive Q&A."""


def _complete_or_raise(
    client: LLMClient,
    messages: list[dict[str, str]],
    *,
    max_tokens: int | None = None,
    temperature: float | None = None,
) -> str:
    content = client.complete(
        messages=messages,
        max_tokens=max_tokens,
        temperature=temperature,
    ).strip()
    if not content or content == unavailable_message() or content == _EMPTY_LLM_RESPONSE:
        raise DriveAskLlmError(drive_user_text("llm_failure"))
    return content


def _is_none_note(note: str) -> bool:
    stripped = note.strip()
    if stripped in _NONE_MARKERS or stripped.upper() == "NONE":
        return True
    if re.fullmatch(r"n/?a\.?", stripped, flags=re.IGNORECASE):
        return True
    return False


def _no_answer_copy(*, question: str) -> str:
    if question.strip():
        return drive_user_text("no_answer_in_file")
    return drive_user_text("no_relevant_info")


def _drive_uncertain_reply(
    client: LLMClient,
    *,
    question: str,
    file_name: str | None = None,
) -> str:
    q = question.strip()
    if not q:
        return drive_user_text("no_relevant_info")
    name = (file_name or "").strip()
    file_line = f"Cached file name: {name}\n" if name else ""
    user_message = (
        f"{file_line}Outcome: the file text did not support a reliable answer.\nUser question: {q}"
    )
    try:
        content = client.complete(
            messages=[
                {"role": "system", "content": DRIVE_ASK_UNCERTAIN_PROMPT},
                {"role": "user", "content": user_message},
            ],
            max_tokens=280,
            temperature=0.45,
        ).strip()
    except Exception:
        return _no_answer_copy(question=q)
    if (
        not content
        or _is_none_note(content)
        or content == unavailable_message()
        or content == _EMPTY_LLM_RESPONSE
    ):
        return _no_answer_copy(question=q)
    return content


def _needs_uncertain_reply(question: str, answer: str) -> bool:
    stripped = answer.strip()
    if not stripped:
        return True
    if _is_none_note(stripped) or drive_answer_is_unusable(stripped):
        return True
    if answer_uses_outside_knowledge(stripped):
        return True
    return False


def _coerce_file_only_answer(
    client: LLMClient,
    question: str,
    answer: str,
    *,
    file_name: str | None = None,
) -> str:
    if _needs_uncertain_reply(question, answer):
        return _drive_uncertain_reply(client, question=question, file_name=file_name)
    return answer.strip()


def _ask_system_prompt(kind: DriveQuestionKind) -> str:
    if kind == "summary":
        return DRIVE_ASK_SUMMARY_PROMPT
    if kind == "narrow":
        return DRIVE_ASK_NARROW_PROMPT
    return DRIVE_ASK_PROMPT


def _chunk_system_prompt(kind: DriveQuestionKind) -> str:
    if kind == "summary":
        return DRIVE_ASK_CHUNK_SUMMARY_PROMPT
    return DRIVE_ASK_CHUNK_PROMPT


def _reduce_system_prompt(kind: DriveQuestionKind) -> str:
    if kind == "summary":
        return DRIVE_ASK_REDUCE_SUMMARY_PROMPT
    return DRIVE_ASK_REDUCE_PROMPT


def _completion_options(kind: DriveQuestionKind) -> tuple[int | None, float | None]:
    settings = get_settings()
    if kind == "summary":
        tokens = max(settings.google_drive_ask_summary_max_tokens, settings.llm_max_tokens)
        return tokens, None
    if kind == "narrow":
        return None, settings.google_drive_ask_factual_temperature
    return None, None


def _user_message_suffix(*, truncated: bool, kind: DriveQuestionKind) -> str:
    if truncated and kind == "summary":
        return f"\n\n{_SUMMARY_TRUNCATION_NOTE}"
    return ""


def _post_process_answer(
    client: LLMClient,
    *,
    question: str,
    kind: DriveQuestionKind,
    answer: str,
    file_name: str | None = None,
    messages_for_retry: list[dict[str, str]] | None = None,
    source_material: str = "",
) -> str:
    result = answer.strip()
    if summary_answer_needs_retry(question, result) and messages_for_retry is not None:
        expanded = list(messages_for_retry)
        expanded.append(
            {
                "role": "user",
                "content": (
                    "Expand the answer: provide at least 2–4 full sentences in the "
                    "same language as the question. Cover purpose, structure, and key points."
                ),
            }
        )
        max_tokens, temperature = _completion_options("summary")
        result = _complete_or_raise(
            client,
            expanded,
            max_tokens=max_tokens,
            temperature=temperature if temperature is not None else 0.3,
        )

    if (
        source_material.strip()
        and not _is_drive_no_answer_text(result)
        and not _is_none_note(result)
    ):
        result = polish_drive_answer_alignment(
            client,
            question=question,
            answer=result,
            file_name=file_name,
            source_material=source_material,
        )

    return _coerce_file_only_answer(
        client,
        question,
        result,
        file_name=file_name,
    )


def _is_drive_no_answer_text(answer: str) -> bool:
    stripped = answer.strip()
    if not stripped:
        return True
    for key in ("no_answer_in_file", "no_relevant_info"):
        if stripped == drive_user_text(key):
            return True
    return False


def _try_keyword_context_answer(
    *,
    name: str,
    content: str,
    truncated: bool,
    question: str,
    kind: DriveQuestionKind,
    limits: DriveAskCharLimits,
) -> str | None:
    if not has_keyword_context_hits(content, question):
        return None
    excerpt = keyword_search_excerpt(
        content,
        question,
        max_chars=limits.single_shot_chars,
    )
    if not excerpt.strip():
        return None
    if len(content.strip()) > limits.single_shot_chars and not excerpt_matches_question(
        excerpt,
        question,
    ):
        return None
    partial = truncated or len(excerpt) < len(content.strip())
    try:
        answer = _answer_single_shot(
            name=name,
            content=excerpt,
            truncated=partial,
            question=question,
            kind=kind,
        )
    except DriveAskLlmError:
        return None
    if _is_drive_no_answer_text(answer):
        return None
    return answer


def answer_from_file_text(
    *,
    name: str,
    content: str,
    truncated: bool,
    question: str,
) -> str:
    kind = classify_drive_question(question)
    max_tokens, _temperature = _completion_options(kind)
    settings = get_settings()
    output_tokens = max_tokens if max_tokens is not None else settings.llm_max_tokens
    limits = drive_ask_char_limits(
        kind=kind,
        question=question,
        name=name,
        max_output_tokens=output_tokens,
    )
    if len(content) > limits.single_shot_chars:
        excerpt_answer = _try_keyword_context_answer(
            name=name,
            content=content,
            truncated=truncated,
            question=question,
            kind=kind,
            limits=limits,
        )
        if excerpt_answer is not None:
            return excerpt_answer
    if len(content) <= limits.single_shot_chars:
        try:
            return _answer_single_shot(
                name=name,
                content=content,
                truncated=truncated,
                question=question,
                kind=kind,
            )
        except DriveAskLlmError:
            return _answer_chunked(
                name=name,
                content=content,
                truncated=truncated,
                question=question,
                kind=kind,
                limits=limits,
            )
    return _answer_chunked(
        name=name,
        content=content,
        truncated=truncated,
        question=question,
        kind=kind,
        limits=limits,
    )


def _answer_single_shot(
    *,
    name: str,
    content: str,
    truncated: bool,
    question: str,
    kind: DriveQuestionKind,
) -> str:
    file_body = format_file_content(name, content, truncated=truncated)
    suffix = _user_message_suffix(truncated=truncated, kind=kind)
    user_message = f"{file_body}\n\nQuestion: {question}{suffix}"
    client = get_llm_client()
    max_tokens, temperature = _completion_options(kind)
    messages = [
        {"role": "system", "content": _ask_system_prompt(kind)},
        {"role": "user", "content": user_message},
    ]
    answer = _complete_or_raise(
        client,
        messages,
        max_tokens=max_tokens,
        temperature=temperature,
    )
    return _post_process_answer(
        client,
        question=question,
        kind=kind,
        answer=answer,
        file_name=name,
        messages_for_retry=messages if kind == "summary" else None,
        source_material=content,
    )


def _answer_chunked(
    *,
    name: str,
    content: str,
    truncated: bool,
    question: str,
    kind: DriveQuestionKind,
    limits: DriveAskCharLimits,
) -> str:
    settings = get_settings()
    all_chunks, split_dropped = iter_text_chunks(
        content,
        size=limits.chunk_chars,
        overlap=settings.google_drive_ask_chunk_overlap,
        max_chunks=None,
    )
    chunks, rank_dropped = select_relevant_chunks(
        all_chunks,
        question,
        max_chunks=settings.google_drive_ask_max_chunks,
    )
    partial = truncated or split_dropped or rank_dropped
    client = get_llm_client()
    notes: list[str] = []
    chunk_prompt = _chunk_system_prompt(kind)
    max_tokens, temperature = _completion_options(kind)

    for index, chunk in enumerate(chunks, start=1):
        user_message = (
            f"File: {name} (part {index} of {len(chunks)})\n\n{chunk}\n\nQuestion: {question}"
        )
        try:
            note = _complete_or_raise(
                client,
                [
                    {"role": "system", "content": chunk_prompt},
                    {"role": "user", "content": user_message},
                ],
                max_tokens=max_tokens,
                temperature=temperature,
            )
        except DriveAskLlmError:
            continue
        if not _is_none_note(note):
            notes.append(note.strip())

    if not notes:
        return _drive_uncertain_reply(client, question=question, file_name=name)

    answer, messages = _reduce_ask_notes(
        client,
        kind=kind,
        question=question,
        notes=notes,
        partial=partial,
        limits=limits,
        max_tokens=max_tokens,
        temperature=temperature,
    )
    alignment_source = keyword_search_excerpt(
        content,
        question,
        max_chars=12_000,
    ).strip()
    if not alignment_source:
        alignment_source = _format_collected_notes(notes)
    return _post_process_answer(
        client,
        question=question,
        kind=kind,
        answer=answer,
        file_name=name,
        messages_for_retry=messages if kind == "summary" else None,
        source_material=alignment_source,
    )


def _format_collected_notes(notes: list[str]) -> str:
    return "\n".join(f"- {line}" if not line.startswith("-") else line for line in notes)


def _reduce_ask_notes(
    client: LLMClient,
    *,
    kind: DriveQuestionKind,
    question: str,
    notes: list[str],
    partial: bool,
    limits: DriveAskCharLimits,
    max_tokens: int | None,
    temperature: float | None,
) -> tuple[str, list[dict[str, str]]]:
    collected = _format_collected_notes(notes)
    partial_note = ""
    if partial:
        partial_note = (
            "\n\n(Notes are from part of the file only; export or chunk limit may apply.)"
        )
    suffix = _user_message_suffix(truncated=partial, kind=kind)
    reduce_prompt = _reduce_system_prompt(kind)

    def build_messages(collected_text: str) -> list[dict[str, str]]:
        reduce_user = (
            f"Collected notes:\n{collected_text}{partial_note}\n\nQuestion: {question}{suffix}"
        )
        return [
            {"role": "system", "content": reduce_prompt},
            {"role": "user", "content": reduce_user},
        ]

    if len(collected) <= limits.reduce_max_chars:
        messages = build_messages(collected)
        answer = _complete_or_raise(
            client,
            messages,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        return answer, messages

    reduced: list[str] = list(notes)
    while len(reduced) > 1:
        next_level: list[str] = []
        for start in range(0, len(reduced), _REDUCE_BATCH_SIZE):
            batch = reduced[start : start + _REDUCE_BATCH_SIZE]
            if len(batch) == 1:
                next_level.append(batch[0])
                continue
            batch_text = _format_collected_notes(batch)
            if len(batch_text) <= limits.reduce_max_chars:
                batch_messages = build_messages(batch_text)
                merged = _complete_or_raise(
                    client,
                    batch_messages,
                    max_tokens=max_tokens,
                    temperature=temperature,
                )
                next_level.append(merged.strip())
            else:
                next_level.extend(batch)
        if len(next_level) == len(reduced):
            collected = _format_collected_notes(reduced)
            messages = build_messages(collected)
            answer = _complete_or_raise(
                client,
                messages,
                max_tokens=max_tokens,
                temperature=temperature,
            )
            return answer, messages
        reduced = next_level

    messages = build_messages(reduced[0])
    answer = _complete_or_raise(
        client,
        messages,
        max_tokens=max_tokens,
        temperature=temperature,
    )
    return answer, messages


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
    return drive_http_detail(exc)
