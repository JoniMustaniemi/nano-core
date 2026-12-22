from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

SttMatchFn = Callable[[str], bool]
SttApplyFn = Callable[[str], str]

PriorityTier = tuple[re.Pattern[str], SttApplyFn]


@dataclass(frozen=True, slots=True)
class SttContext:
    """
    One utterance-scoped ASR normalization domain (lights, timers, …).

    ``priority_tiers`` is checked in order; the first matching keyword runs that tier's
    ``apply`` and skips remaining tiers. If no tier matches, ``matches_broad`` decides
    whether ``apply_broad`` runs.
    """

    name: str
    priority_tiers: tuple[PriorityTier, ...]
    apply_broad: SttApplyFn
    matches_broad: SttMatchFn | None = None


_contexts: list[SttContext] = []


def register_stt_context(context: SttContext) -> None:
    """Register a context. Later entries do not override earlier ones; each is independent."""
    if any(existing.name == context.name for existing in _contexts):
        raise ValueError(f"STT context {context.name!r} is already registered")
    _contexts.append(context)


def list_stt_contexts() -> tuple[SttContext, ...]:
    return tuple(_contexts)


def reset_stt_contexts() -> None:
    """Clear all contexts (tests only)."""
    _contexts.clear()


def _prepare(message: str) -> str:
    return " ".join(message.lower().split())


def matched_priority_tier(message: str, context_name: str) -> re.Pattern[str] | None:
    """Return the priority keyword pattern that matched first (tests/diagnostics)."""
    prepared = _prepare(message)
    for context in _contexts:
        if context.name != context_name:
            continue
        for keyword_pattern, _ in context.priority_tiers:
            if keyword_pattern.search(prepared):
                return keyword_pattern
        return None
    return None


def _context_matches(context: SttContext, prepared: str) -> bool:
    for keyword_pattern, _ in context.priority_tiers:
        if keyword_pattern.search(prepared):
            return True
    if context.matches_broad is not None:
        return context.matches_broad(prepared)
    return False


def _context_apply(context: SttContext, prepared: str) -> str:
    for keyword_pattern, tier_apply in context.priority_tiers:
        if keyword_pattern.search(prepared):
            return tier_apply(prepared)
    if context.matches_broad is not None and context.matches_broad(prepared):
        return context.apply_broad(prepared)
    return prepared


def utterance_matches_context(message: str, name: str) -> bool:
    prepared = _prepare(message)
    if not prepared:
        return False
    for context in _contexts:
        if context.name == name and _context_matches(context, prepared):
            return True
    return False


def utterance_has_any_context(message: str) -> bool:
    prepared = _prepare(message)
    if not prepared:
        return False
    return any(_context_matches(context, prepared) for context in _contexts)


def normalize_stt_contexts(message: str, *, only: str | None = None) -> str:
    """
    Apply every matching registered context (or a single context when ``only`` is set).
    """
    lowered = _prepare(message)
    if not lowered:
        return lowered
    for context in _contexts:
        if only is not None and context.name != only:
            continue
        if _context_matches(context, lowered):
            lowered = _context_apply(context, lowered)
    return lowered
