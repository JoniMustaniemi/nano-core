from __future__ import annotations

import app.voice.stt_contexts  # noqa: F401  — registers default STT contexts
from app.common.spoken_numbers import replace_spoken_numbers
from app.voice.stt_contexts.light import (
    apply_light_voice_replacements,
    utterance_has_light_domain_context,
)
from app.voice.stt_contexts.registry import normalize_stt_contexts, utterance_has_any_context


def normalize_light_stt(text: str) -> str:
    """Apply light-context STT fixes when the utterance matches the light domain."""
    return normalize_stt_contexts(text, only="light")


def apply_warmth_direction_stt_fixes(text: str) -> str:
    """Backward-compatible alias for ``normalize_light_stt``."""
    return normalize_light_stt(text)


def normalize_voice_command(transcript: str) -> str:
    """
    Apply domain-specific fixes for common Vosk mis-hearings on voice commands.

    Context-specific corrections are driven by the STT context registry.
    """
    cleaned = " ".join(transcript.split())
    if not cleaned:
        return cleaned
    cleaned = replace_spoken_numbers(cleaned)
    if not utterance_has_any_context(cleaned):
        return cleaned

    normalized = normalize_stt_contexts(cleaned)
    if utterance_has_light_domain_context(cleaned):
        normalized = apply_light_voice_replacements(normalized)
    return normalized
