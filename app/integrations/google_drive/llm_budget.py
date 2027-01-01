from __future__ import annotations

from dataclasses import dataclass

from app.assistant.prompts import (
    DRIVE_ASK_CHUNK_PROMPT,
    DRIVE_ASK_CHUNK_SUMMARY_PROMPT,
    DRIVE_ASK_PROMPT,
    DRIVE_ASK_REDUCE_PROMPT,
    DRIVE_ASK_REDUCE_SUMMARY_PROMPT,
    DRIVE_ASK_SUMMARY_PROMPT,
    DRIVE_CACHE_NORMALIZE_CHUNK_PROMPT,
    DRIVE_CACHE_NORMALIZE_PROMPT,
    DRIVE_CACHE_NORMALIZE_REDUCE_PROMPT,
)
from app.config import get_settings
from app.integrations.google_drive.question_intent import DriveQuestionKind

_EXCERPT_LABEL = "Extracted text (reorganize without losing facts):"

_MIN_CHUNK_CHARS = 500
_MIN_INPUT_CHARS = 500


@dataclass(frozen=True)
class DriveAskCharLimits:
    single_shot_chars: int
    chunk_chars: int
    reduce_max_chars: int


@dataclass(frozen=True)
class DriveNormalizeCharLimits:
    single_shot_chars: int
    chunk_chars: int
    reduce_max_chars: int


def effective_context_tokens() -> int:
    settings = get_settings()
    provider = settings.llm_provider
    if provider == "local":
        from app.llm.context_sizing import resolved_local_context_size

        return resolved_local_context_size(settings.llm_model_path, settings.llm_context_size)
    return settings.llm_context_size


def max_input_chars(
    *,
    system_prompt: str,
    max_output_tokens: int,
    user_prefix_len: int,
    safety_tokens: int | None = None,
) -> int:
    settings = get_settings()
    chars_per_token = settings.llm_prompt_chars_per_token
    reserve = safety_tokens if safety_tokens is not None else settings.llm_prompt_safety_tokens
    ctx = effective_context_tokens()
    system_tokens = max(1, len(system_prompt) // chars_per_token)
    prefix_tokens = max(1, user_prefix_len // chars_per_token)
    input_tokens = ctx - max_output_tokens - system_tokens - prefix_tokens - reserve
    input_tokens = max(128, input_tokens)
    chars = input_tokens * chars_per_token
    return max(_MIN_INPUT_CHARS, chars)


def _ask_system_prompt(kind: DriveQuestionKind) -> str:
    if kind == "summary":
        return DRIVE_ASK_SUMMARY_PROMPT
    return DRIVE_ASK_PROMPT


def _ask_chunk_prompt(kind: DriveQuestionKind) -> str:
    if kind == "summary":
        return DRIVE_ASK_CHUNK_SUMMARY_PROMPT
    return DRIVE_ASK_CHUNK_PROMPT


def _ask_reduce_prompt(kind: DriveQuestionKind) -> str:
    if kind == "summary":
        return DRIVE_ASK_REDUCE_SUMMARY_PROMPT
    return DRIVE_ASK_REDUCE_PROMPT


def drive_ask_char_limits(
    *,
    kind: DriveQuestionKind,
    question: str,
    name: str,
    max_output_tokens: int,
) -> DriveAskCharLimits:
    settings = get_settings()
    q_len = len(question)
    name_len = len(name)

    single_prefix = name_len + q_len + 96
    single_budget = max_input_chars(
        system_prompt=_ask_system_prompt(kind),
        max_output_tokens=max_output_tokens,
        user_prefix_len=single_prefix,
    )

    chunk_prefix = name_len + q_len + 128
    chunk_budget = max_input_chars(
        system_prompt=_ask_chunk_prompt(kind),
        max_output_tokens=max_output_tokens,
        user_prefix_len=chunk_prefix,
    )

    reduce_prefix = q_len + 320
    reduce_budget = max_input_chars(
        system_prompt=_ask_reduce_prompt(kind),
        max_output_tokens=max_output_tokens,
        user_prefix_len=reduce_prefix,
    )

    return DriveAskCharLimits(
        single_shot_chars=min(settings.google_drive_ask_single_shot_chars, single_budget),
        chunk_chars=max(
            _MIN_CHUNK_CHARS,
            min(settings.google_drive_ask_chunk_chars, chunk_budget),
        ),
        reduce_max_chars=min(settings.google_drive_ask_reduce_max_chars, reduce_budget),
    )


def drive_normalize_char_limits(*, name: str, max_output_tokens: int) -> DriveNormalizeCharLimits:
    settings = get_settings()
    excerpt = _EXCERPT_LABEL
    name_len = len(name)

    single_prefix = name_len + len(excerpt) + 32
    single_budget = max_input_chars(
        system_prompt=DRIVE_CACHE_NORMALIZE_PROMPT,
        max_output_tokens=max_output_tokens,
        user_prefix_len=single_prefix,
    )

    chunk_prefix = name_len + len(excerpt) + 64
    chunk_budget = max_input_chars(
        system_prompt=DRIVE_CACHE_NORMALIZE_CHUNK_PROMPT,
        max_output_tokens=max_output_tokens,
        user_prefix_len=chunk_prefix,
    )

    reduce_prefix = name_len + 256
    reduce_budget = max_input_chars(
        system_prompt=DRIVE_CACHE_NORMALIZE_REDUCE_PROMPT,
        max_output_tokens=max_output_tokens,
        user_prefix_len=reduce_prefix,
    )

    return DriveNormalizeCharLimits(
        single_shot_chars=min(
            settings.google_drive_cache_normalize_single_shot_chars,
            single_budget,
        ),
        chunk_chars=max(
            _MIN_CHUNK_CHARS,
            min(settings.google_drive_cache_normalize_chunk_chars, chunk_budget),
        ),
        reduce_max_chars=min(
            settings.google_drive_cache_normalize_reduce_max_chars,
            reduce_budget,
        ),
    )
