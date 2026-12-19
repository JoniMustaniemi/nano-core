from __future__ import annotations

from app.voice.wake_normalize import detect_wake_phrase, normalize_wake_transcript


def test_normalize_wake_he_no() -> None:
    assert normalize_wake_transcript("he no") == "hey nano"


def test_detect_wake_phrase_from_alias() -> None:
    assert detect_wake_phrase("hay nanna") is True


def test_detect_wake_phrase_rejects_unrelated() -> None:
    assert detect_wake_phrase("turn on the lights") is False
