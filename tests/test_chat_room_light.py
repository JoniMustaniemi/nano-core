from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from helpers.agent_fixtures import ShouldNotBeCalledClient, agent_respond, patch_agent
from helpers.voice_announce import silence_announce_voice
from starlette.testclient import TestClient


@pytest.fixture
def enable_awox_bridge(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("AWOX_BRIDGE_ENABLED", "true")
    monkeypatch.setenv("AWOX_BRIDGE_BASE_URL", "http://127.0.0.1:8087")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _mock_bridge_post(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    response = MagicMock()
    response.raise_for_status = MagicMock()
    response.status_code = 200
    response.content = b'{"ok": true}'
    response.json.return_value = {"ok": True}
    mock_post = MagicMock(return_value=response)
    monkeypatch.setattr("app.integrations.awox_bridge.client.httpx.post", mock_post)
    return mock_post


def test_chat_turn_room_light_off_without_llm(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    enable_awox_bridge: None,
) -> None:
    client = ShouldNotBeCalledClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path, announce=lambda text: None)
    silence_announce_voice(monkeypatch)
    mock_post = _mock_bridge_post(monkeypatch)

    response = api_client.post(
        "/api/chat",
        json={"message": "Turn off the room light", "mode": "agent"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["content"] == "The room light is off."
    assert payload["speak"] is True
    assert payload["room_light"] == {"on": False, "brightness": None, "warmth": None}
    mock_post.assert_called_once()
    assert mock_post.call_args.args[0] == "http://127.0.0.1:8087/off"


def test_chat_turn_room_light_on_without_llm(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    enable_awox_bridge: None,
) -> None:
    client = ShouldNotBeCalledClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path, announce=lambda text: None)
    silence_announce_voice(monkeypatch)
    mock_post = _mock_bridge_post(monkeypatch)

    response = api_client.post(
        "/api/chat",
        json={"message": "Turn on the room light", "mode": "agent"},
    )

    assert response.status_code == 200
    assert response.json()["content"] == "The room light is on."
    mock_post.assert_called_once()
    assert mock_post.call_args.args[0] == "http://127.0.0.1:8087/on"


def test_chat_turn_room_light_off_command_source(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    enable_awox_bridge: None,
) -> None:
    client = ShouldNotBeCalledClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path, announce=lambda text: None)
    silence_announce_voice(monkeypatch)
    mock_post = _mock_bridge_post(monkeypatch)

    response = api_client.post(
        "/api/chat",
        json={
            "message": "Turn off the room light",
            "mode": "agent",
            "source": "command",
            "tool_id": "turn_room_light_off",
            "arguments": {},
        },
    )

    assert response.status_code == 200
    assert response.json()["content"] == "The room light is off."
    mock_post.assert_called_once()
    assert mock_post.call_args.args[0] == "http://127.0.0.1:8087/off"


def test_chat_room_light_command_source_with_arguments(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    enable_awox_bridge: None,
) -> None:
    client = ShouldNotBeCalledClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path, announce=lambda text: None)
    silence_announce_voice(monkeypatch)
    mock_post = _mock_bridge_post(monkeypatch)

    response = api_client.post(
        "/api/chat",
        json={
            "message": "Set brightness",
            "mode": "agent",
            "source": "command",
            "tool_id": "set_room_light",
            "arguments": {"brightness": 30},
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert "brightness 30%" in payload["content"].lower()
    assert payload["room_light"] == {
        "on": True,
        "brightness": 30,
        "warmth": None,
    }
    mock_post.assert_called_once()
    assert mock_post.call_args.kwargs["json"] == {"percent": 30}


def test_chat_orphan_brightness_without_light_word(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    enable_awox_bridge: None,
) -> None:
    client = ShouldNotBeCalledClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path, announce=lambda text: None)
    silence_announce_voice(monkeypatch)
    mock_post = _mock_bridge_post(monkeypatch)

    response = api_client.post(
        "/api/chat",
        json={"message": "brightness 100", "mode": "agent"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert "brightness 100%" in payload["content"].lower()
    assert payload["room_light"] == {"on": True, "brightness": 100, "warmth": None}
    mock_post.assert_called_once()
    assert mock_post.call_args.kwargs["json"] == {"percent": 100}


def test_chat_orphan_warmth_without_light_word(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    enable_awox_bridge: None,
) -> None:
    client = ShouldNotBeCalledClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path, announce=lambda text: None)
    silence_announce_voice(monkeypatch)
    mock_post = _mock_bridge_post(monkeypatch)

    response = api_client.post(
        "/api/chat",
        json={"message": "warmth 40", "mode": "agent"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert "warmth 40%" in payload["content"].lower()
    assert payload["room_light"]["warmth"] == 40
    mock_post.assert_called_once()
    assert mock_post.call_args.args[0].endswith("/white")
    assert mock_post.call_args.kwargs["json"] == {
        "temperature": 40,
        "brightness": 100,
    }


def test_chat_orphan_warmer_level_without_light_word(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    enable_awox_bridge: None,
) -> None:
    client = ShouldNotBeCalledClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path, announce=lambda text: None)
    silence_announce_voice(monkeypatch)
    mock_post = _mock_bridge_post(monkeypatch)

    response = api_client.post(
        "/api/chat",
        json={"message": "warmer 20", "mode": "agent"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert "warmth 20%" in payload["content"].lower()
    assert payload["room_light"]["warmth"] == 20
    mock_post.assert_called_once()


def test_chat_orphan_cooler_level_with_filler_words(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    enable_awox_bridge: None,
) -> None:
    client = ShouldNotBeCalledClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path, announce=lambda text: None)
    silence_announce_voice(monkeypatch)
    mock_post = _mock_bridge_post(monkeypatch)

    response = api_client.post(
        "/api/chat",
        json={"message": "cooler at 20", "mode": "agent"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["room_light"]["warmth"] == 20
    mock_post.assert_called_once()


def test_chat_orphan_cool_level_without_light_word(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    enable_awox_bridge: None,
) -> None:
    client = ShouldNotBeCalledClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path, announce=lambda text: None)
    silence_announce_voice(monkeypatch)
    mock_post = _mock_bridge_post(monkeypatch)

    response = api_client.post(
        "/api/chat",
        json={"message": "cool 50", "mode": "agent"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert "warmth 50%" in payload["content"].lower()
    assert payload["room_light"]["warmth"] == 50
    mock_post.assert_called_once()


def test_chat_multi_fixture_disambiguation_then_select(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    enable_awox_bridge: None,
) -> None:
    from app.home.light_catalog import LightFixture, set_light_fixtures_for_tests

    set_light_fixtures_for_tests(
        (
            LightFixture(id="room", label="room light", aliases=("room",)),
            LightFixture(id="bedroom", label="bedroom lamp", aliases=("bedroom",)),
        )
    )
    client = ShouldNotBeCalledClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path, announce=lambda text: None)
    silence_announce_voice(monkeypatch)
    mock_post = _mock_bridge_post(monkeypatch)

    first = api_client.post(
        "/api/chat",
        json={"message": "brightness 60", "mode": "agent"},
    )
    assert first.status_code == 200
    first_body = first.json()
    assert "which light" in first_body["content"].lower()
    mock_post.assert_not_called()

    second = api_client.post(
        "/api/chat",
        json={"message": "room", "mode": "agent"},
    )
    assert second.status_code == 200
    assert "brightness 60%" in second.json()["content"].lower()
    mock_post.assert_called_once()

    set_light_fixtures_for_tests(None)


def test_agent_respond_voice_phrase_without_llm(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
    enable_awox_bridge: None,
) -> None:
    client = ShouldNotBeCalledClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path, announce=lambda text: None)
    _mock_bridge_post(monkeypatch)

    content = agent_respond("Turn on the room light")

    assert content == "The room light is on."


def test_chat_room_light_disabled_bridge_message(
    api_client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path,
) -> None:
    from app.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("AWOX_BRIDGE_ENABLED", "false")
    get_settings.cache_clear()

    client = ShouldNotBeCalledClient()
    patch_agent(monkeypatch, client=client, tmp_path=tmp_path, announce=lambda text: None)
    silence_announce_voice(monkeypatch)

    response = api_client.post(
        "/api/chat",
        json={"message": "Turn off the room light", "mode": "agent"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert "not enabled" in payload["content"].lower()
    assert payload.get("room_light") is None
    get_settings.cache_clear()
