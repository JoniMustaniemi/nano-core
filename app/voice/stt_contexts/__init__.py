from __future__ import annotations

from app.voice.stt_contexts.light import register_light_context
from app.voice.stt_contexts.registry import (
    SttContext,
    list_stt_contexts,
    matched_priority_tier,
    normalize_stt_contexts,
    register_stt_context,
    reset_stt_contexts,
    utterance_has_any_context,
    utterance_matches_context,
)

register_light_context()

__all__ = [
    "SttContext",
    "list_stt_contexts",
    "matched_priority_tier",
    "normalize_stt_contexts",
    "register_stt_context",
    "reset_stt_contexts",
    "utterance_has_any_context",
    "utterance_matches_context",
]
