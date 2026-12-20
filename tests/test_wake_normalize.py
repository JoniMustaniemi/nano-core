from __future__ import annotations

import pytest

from app.voice.wake_normalize import (
    detect_wake_phrase,
    normalize_wake_only_utterance,
    normalize_wake_transcript,
)


@pytest.mark.parametrize(
    "heard",
    [
        "i dunno",
        "i know",
        "i no",
        "no no",
        "no know",
        "na no",
        "hay nano",
        "hey no no",
    ],
)
def test_normalize_wake_only_maps_phonetic_garbage(heard: str) -> None:
    assert normalize_wake_only_utterance(heard) == "hey nano"
    assert detect_wake_phrase(heard) is True


def test_normalize_wake_he_no() -> None:
    assert normalize_wake_transcript("he no") == "hey nano"


def test_detect_wake_phrase_from_alias() -> None:
    assert detect_wake_phrase("hay nanna") is True


def test_detect_wake_phrase_rejects_unrelated() -> None:
    assert detect_wake_phrase("turn on the lights") is False


def test_normalize_skips_long_command_like_i_dont_know_weather() -> None:
    phrase = "I don't know the weather today"
    assert normalize_wake_only_utterance(phrase) == phrase.lower()
    assert detect_wake_phrase(phrase) is False


@pytest.mark.parametrize(
    "heard",
    [
        "hmm i dunno",
        "well um hmm oh i dunno",
        "i dun no",
        "i donno",
    ],
)
def test_normalize_wake_maps_phonetic_suffix_in_longer_idle_clip(heard: str) -> None:
    assert normalize_wake_only_utterance(heard) == "hey nano"
    assert detect_wake_phrase(heard) is True
