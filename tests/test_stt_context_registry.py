from __future__ import annotations

import re

import pytest

from app.voice.stt_contexts import (
    SttContext,
    list_stt_contexts,
    matched_priority_tier,
    normalize_stt_contexts,
    register_stt_context,
    reset_stt_contexts,
    utterance_matches_context,
)
from app.voice.stt_contexts.light import (
    _PRIORITY_BRIGHTNESS,
    _PRIORITY_WARMTH,
    register_light_context,
)
from app.voice.transcript_normalize import normalize_voice_command


@pytest.fixture
def isolated_registry():
    reset_stt_contexts()
    register_light_context()
    yield
    reset_stt_contexts()
    register_light_context()


def test_light_context_does_not_fire_on_timer_only_utterance(isolated_registry) -> None:
    message = "start a timer for five minutes"
    assert not utterance_matches_context(message, "light")
    assert normalize_voice_command(message) == "start a timer for 5 minutes"


def test_timer_only_does_not_get_light_warmth_fixes(isolated_registry) -> None:
    message = "I wouldn't cancel that timer"
    assert not utterance_matches_context(message, "light")
    assert normalize_voice_command(message) == message


def test_light_priority_keyword_early_exit(isolated_registry) -> None:
    brightness_message = "brightness wouldn't 50"
    assert matched_priority_tier(brightness_message, "light") == _PRIORITY_BRIGHTNESS
    assert normalize_stt_contexts(brightness_message) == "brightness warmth 50"

    warmth_message = "50% worth"
    assert matched_priority_tier(warmth_message, "light") == _PRIORITY_WARMTH
    assert normalize_stt_contexts(warmth_message) == "50% warmth"


def test_light_falls_through_to_broad_orphan_matching(isolated_registry) -> None:
    orphan_message = "wal mart 30"
    assert matched_priority_tier(orphan_message, "light") is None
    assert utterance_matches_context(orphan_message, "light")
    assert normalize_stt_contexts(orphan_message) == "warmer 30"


def test_non_light_utterance_has_no_priority_match_or_context(isolated_registry) -> None:
    message = "the weather is warm today"
    assert matched_priority_tier(message, "light") is None
    assert not utterance_matches_context(message, "light")
    assert normalize_stt_contexts(message) == message


def test_dummy_context_registers_without_touching_light(isolated_registry) -> None:
    def matches_broad(prepared: str) -> bool:
        return bool(re.search(r"\bdummycontext\b", prepared))

    def apply_tier(prepared: str) -> str:
        return prepared.replace("misheard-token", "dummy-fixed")

    register_stt_context(
        SttContext(
            name="dummy",
            priority_tiers=((re.compile(r"\bdummycontext\b"), apply_tier),),
            matches_broad=matches_broad,
            apply_broad=apply_tier,
        ),
    )

    names = tuple(context.name for context in list_stt_contexts())
    assert names == ("light", "dummy")

    light_message = "brightness wouldn't 50"
    dummy_message = "dummycontext set misheard-token"
    timer_message = "start timer for two minutes"

    assert utterance_matches_context(light_message, "light")
    assert not utterance_matches_context(dummy_message, "light")
    assert not utterance_matches_context(timer_message, "light")

    assert utterance_matches_context(dummy_message, "dummy")
    assert not utterance_matches_context(light_message, "dummy")
    assert not utterance_matches_context(timer_message, "dummy")

    assert normalize_stt_contexts(dummy_message) == "dummycontext set dummy-fixed"
    assert normalize_stt_contexts(light_message) == "brightness warmth 50"
    assert normalize_stt_contexts(timer_message) == timer_message
