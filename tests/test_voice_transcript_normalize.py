from __future__ import annotations

import pytest
from helpers.agent_fixtures import ShouldNotBeCalledClient, agent_respond, patch_agent
from helpers.voice_announce import silence_announce_voice

from app.voice.transcript_normalize import normalize_voice_command


def test_normalize_satellite_brightness() -> None:
    assert normalize_voice_command("satellite brightness 50") == "set light brightness 50"


def test_normalize_satellite_room_light() -> None:
    assert normalize_voice_command("satellite the room light to 40%") == "set the room light to 40%"


def test_normalize_set_lite() -> None:
    assert normalize_voice_command("set lite brightness 30") == "set light brightness 30"


def test_normalize_worm_warmth_level() -> None:
    assert normalize_voice_command("worm 40") == "warmth 40"


def test_normalize_worth_warmth_level() -> None:
    assert normalize_voice_command("worth 55") == "warmth 55"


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
