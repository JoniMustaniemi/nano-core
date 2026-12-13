from __future__ import annotations

from unittest.mock import MagicMock

import httpx
import pytest

from app.config import get_settings
from app.tools.registry import get_tool


@pytest.fixture
def enable_awox_bridge(monkeypatch: pytest.MonkeyPatch) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("AWOX_BRIDGE_ENABLED", "true")
    monkeypatch.setenv("AWOX_BRIDGE_BASE_URL", "http://127.0.0.1:8087")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_turn_room_light_off_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    get_settings.cache_clear()
    monkeypatch.setenv("AWOX_BRIDGE_ENABLED", "false")
    get_settings.cache_clear()
    tool = get_tool("turn_room_light_off")
    assert tool is not None
    result = tool.handler({})
    assert "not enabled" in result.lower()
    get_settings.cache_clear()


def test_turn_room_light_on_posts_to_bridge(
    monkeypatch: pytest.MonkeyPatch,
    enable_awox_bridge: None,
) -> None:
    response = MagicMock()
    response.raise_for_status = MagicMock()
    response.content = b'{"ok": true}'
    response.json.return_value = {"ok": True}
    mock_post = MagicMock(return_value=response)
    monkeypatch.setattr("app.integrations.awox_bridge.client.httpx.post", mock_post)

    tool = get_tool("turn_room_light_on")
    assert tool is not None
    result = tool.handler({})
    assert result == "The room light is on."
    mock_post.assert_called_once()
    assert mock_post.call_args.args[0] == "http://127.0.0.1:8087/on"


def test_turn_room_light_off_bridge_unreachable(
    monkeypatch: pytest.MonkeyPatch,
    enable_awox_bridge: None,
) -> None:
    def raise_error(*args: object, **kwargs: object) -> None:
        raise httpx.ConnectError("refused")

    monkeypatch.setattr("app.integrations.awox_bridge.client.httpx.post", raise_error)

    tool = get_tool("turn_room_light_off")
    assert tool is not None
    result = tool.handler({})
    assert "could not reach" in result.lower()


def test_set_room_light_white(
    monkeypatch: pytest.MonkeyPatch,
    enable_awox_bridge: None,
) -> None:
    response = MagicMock()
    response.raise_for_status = MagicMock()
    response.content = b'{"ok": true}'
    response.json.return_value = {"ok": True}
    mock_post = MagicMock(return_value=response)
    monkeypatch.setattr("app.integrations.awox_bridge.client.httpx.post", mock_post)

    tool = get_tool("set_room_light")
    assert tool is not None
    result = tool.handler({"warmth": 60, "brightness": 40})
    assert "adjusted" in result.lower()
    mock_post.assert_called_once()
    assert mock_post.call_args.kwargs["json"] == {"temperature": 60, "brightness": 40}
