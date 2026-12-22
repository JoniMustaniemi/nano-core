from __future__ import annotations

import pytest
from helpers.agent_fixtures import ShouldNotBeCalledClient, agent_respond, patch_agent
from helpers.voice_announce import silence_announce_voice

from app.assistant.rules.room_light import parse_set_room_light_args
from app.voice.transcript_normalize import (
    normalize_voice_command,
    utterance_has_light_domain_context,
)


def test_normalize_satellite_brightness() -> None:
    assert normalize_voice_command("satellite brightness 50") == "set light brightness 50"


def test_normalize_satellite_room_light() -> None:
    assert normalize_voice_command("satellite the room light to 40%") == "set the room light to 40%"


def test_normalize_satellite_room_light_preserves_level_adjectives() -> None:
    assert normalize_voice_command("satellite the room light warmer") == "set the room light warmer"
    assert normalize_voice_command("satellite the room light cooler") == "set the room light cooler"
    assert normalize_voice_command("satellite the room light") == "set the room light"


def test_make_the_light_warmer_not_rewritten_to_set_room_light() -> None:
    assert normalize_voice_command("make the light warmer") == "make the light warmer"


def test_normalize_set_lite() -> None:
    assert normalize_voice_command("set lite brightness 30") == "set light brightness 30"


def test_normalize_worm_warmth_level() -> None:
    assert normalize_voice_command("worm 40") == "warmth 40"


def test_normalize_worth_warmth_level() -> None:
    assert normalize_voice_command("worth 55") == "warmth 55"


def test_normalize_warmth_parameter_mishearings() -> None:
    assert normalize_voice_command("womth 30") == "warmth 30"
    assert normalize_voice_command("wharmth 45") == "warmth 45"
    assert normalize_voice_command("walmth to 60") == "warmth to 60"
    assert normalize_voice_command("warmt 25") == "warmth 25"
    assert normalize_voice_command("womp 10") == "warmth 10"
    assert normalize_voice_command("warm th 40") == "warmth 40"
    assert normalize_voice_command("50% worth") == "50% warmth"
    assert normalize_voice_command("set the worm to 70") == "set the warmth to 70"
    assert normalize_voice_command("set the wouldn't to 70") == "set the warmth to 70"
    assert normalize_voice_command("wouldn't 40") == "warmth 40"
    assert normalize_voice_command("wwarmth five") == "warmth 5"


def test_normalize_walmart_as_warmer() -> None:
    assert normalize_voice_command("walmarts 20") == "warmer 20"
    assert normalize_voice_command("wal mart 30") == "warmer 30"
    assert normalize_voice_command("warmmer") == "warmer"
    assert normalize_voice_command("wormer 15") == "warmer 15"
    assert normalize_voice_command("warner 20") == "warmer 20"
    assert normalize_voice_command("watermel 25") == "warmer 25"
    assert normalize_voice_command("farmer 20") == "warmer 20"
    assert normalize_voice_command("former 30") == "warmer 30"
    assert normalize_voice_command("Burma 15") == "warmer 15"
    assert normalize_voice_command("Baltimore 25") == "warmer 25"
    assert normalize_voice_command("Larimer 40") == "warmer 40"


def test_normalize_coaler_as_cooler() -> None:
    assert normalize_voice_command("coaler 40") == "cooler 40"


def test_skips_unrelated_satellite_topic() -> None:
    raw = "tell me about satellites in orbit"
    assert normalize_voice_command(raw) == raw


def test_light_domain_context_detection() -> None:
    assert utterance_has_light_domain_context("brightness 50")
    assert utterance_has_light_domain_context("set the room light warmer")
    assert utterance_has_light_domain_context("wouldn't 40")
    assert not utterance_has_light_domain_context("I wouldn't do that")
    assert not utterance_has_light_domain_context("the weather is warm today")


def test_light_context_multi_parameter_utterances() -> None:
    assert normalize_voice_command("brightness wouldn't 50") == "brightness warmth 50"
    assert normalize_voice_command("brightness wouldn't fifty") == "brightness warmth 50"
    assert normalize_voice_command("make the light warm") == "make the light warmer"
    assert parse_set_room_light_args(normalize_voice_command("make the light warm")) == {
        "warmth": 100
    }
    assert parse_set_room_light_args("set the light brightness 60 and wouldn't 30") == {
        "brightness": 60,
        "warmth": 30,
    }


def test_non_light_utterances_skip_warmth_mishearing_fixes() -> None:
    assert normalize_voice_command("I wouldn't do that") == "I wouldn't do that"
    assert normalize_voice_command("wouldn't you agree") == "wouldn't you agree"
    assert normalize_voice_command("the worm turned") == "the worm turned"


def test_agent_respond_satellite_brightness_without_llm(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    from app.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("AWOX_BRIDGE_ENABLED", "true")
    monkeypatch.setenv("AWOX_BRIDGE_BASE_URL", "http://127.0.0.1:8087")
    get_settings.cache_clear()

    from unittest.mock import MagicMock

    response = MagicMock()
    response.raise_for_status = MagicMock()
    mock_post = MagicMock(return_value=response)
    monkeypatch.setattr("app.integrations.awox_bridge.client.httpx.post", mock_post)

    client = ShouldNotBeCalledClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path, announce=lambda text: None)
    silence_announce_voice(monkeypatch)

    normalized = normalize_voice_command("satellite brightness 100")
    content = agent_respond(normalized)

    assert "brightness 100%" in content.lower()
    mock_post.assert_called_once()
    get_settings.cache_clear()
