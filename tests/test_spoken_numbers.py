from __future__ import annotations

from app.common.spoken_numbers import replace_spoken_numbers, words_to_number
from app.voice.transcript_normalize import normalize_voice_command


def test_words_to_number() -> None:
    cases = [
        ("zero", 0),
        ("oh", 0),
        ("one", 1),
        ("a", 1),
        ("an", 1),
        ("hundred", 100),
        ("one hundred", 100),
        ("five hundred", 500),
        ("twenty one", 21),
        ("twenty-one", 21),
        ("not a number", None),
        ("", None),
    ]
    for raw, expected in cases:
        assert words_to_number(raw) == expected


def test_replace_spoken_numbers_light_levels() -> None:
    assert replace_spoken_numbers("warmth zero") == "warmth 0"
    assert replace_spoken_numbers("warmth five") == "warmth 5"
    assert replace_spoken_numbers("brightness twenty five") == "brightness 25"
    assert replace_spoken_numbers("warmer twenty") == "warmer 20"


def test_replace_spoken_numbers_leaves_articles() -> None:
    assert replace_spoken_numbers("set a timer for five minutes") == "set a timer for 5 minutes"
    assert replace_spoken_numbers("cancel timer two") == "cancel timer 2"


def test_normalize_voice_command_spoken_warmth() -> None:
    assert normalize_voice_command("warmth zero") == "warmth 0"
    assert normalize_voice_command("warmth five") == "warmth 5"
