from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

_BRIDGE_DISABLED_MESSAGE = (
    "Room light control is not enabled. Set AWOX_BRIDGE_ENABLED=true in Nano's .env "
    "and ensure the awox-mesh bridge is running on the Pi."
)
_BRIDGE_UNAVAILABLE_MESSAGE = (
    "I could not reach the room light bridge. Check that awox-mesh is running "
    "(systemctl --user status awox-mesh) and try again."
)


class AwoxBridgeDisabledError(Exception):
    """Raised when light control is disabled in configuration."""


class AwoxBridgeError(Exception):
    """Raised when the bridge request fails."""


def _require_enabled() -> None:
    if not get_settings().awox_bridge_enabled:
        raise AwoxBridgeDisabledError(_BRIDGE_DISABLED_MESSAGE)


def _request_headers() -> dict[str, str]:
    settings = get_settings()
    headers: dict[str, str] = {}
    if settings.awox_bridge_api_key:
        headers["X-API-Key"] = settings.awox_bridge_api_key
    return headers


def _base_url() -> str:
    return get_settings().awox_bridge_base_url.rstrip("/")


def _timeout() -> float:
    return float(get_settings().awox_bridge_timeout_seconds)


def post_bridge(path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """
    POST to the awox-mesh HTTP bridge.

    Args:
        path: Path beginning with / (e.g. /on).
        body: Optional JSON body.

    Returns:
        Parsed JSON object when the response body is JSON; otherwise empty dict.

    Raises:
        AwoxBridgeDisabledError: When bridge integration is turned off.
        AwoxBridgeError: On network errors or non-success HTTP status.
    """
    _require_enabled()
    url = f"{_base_url()}{path}"
    started = time.perf_counter()
    try:
        response = httpx.post(
            url,
            json=body,
            headers=_request_headers(),
            timeout=_timeout(),
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        elapsed = time.perf_counter() - started
        logger.warning(
            "awox bridge POST %s failed after %.2fs: %s",
            path,
            elapsed,
            exc,
        )
        raise AwoxBridgeError(_BRIDGE_UNAVAILABLE_MESSAGE) from exc
    elapsed = time.perf_counter() - started
    logger.info(
        "awox bridge POST %s -> %s in %.2fs",
        path,
        response.status_code,
        elapsed,
    )

    if not response.content:
        return {}
    try:
        payload = response.json()
    except ValueError as exc:
        raise AwoxBridgeError("The light bridge returned an unexpected response.") from exc
    if not isinstance(payload, dict):
        return {}
    if payload.get("ok") is False:
        detail = payload.get("detail") or payload.get("error") or "request failed"
        raise AwoxBridgeError(f"The light bridge could not complete that: {detail}")
    return payload


def turn_on() -> None:
    """Turn the configured room light on."""
    post_bridge("/on")


def turn_off() -> None:
    """Turn the configured room light off."""
    post_bridge("/off")


def set_brightness(percent: int) -> None:
    """Set brightness without changing white temperature."""
    post_bridge("/brightness", {"percent": percent})


def set_white(*, temperature_percent: int, brightness_percent: int) -> None:
    """Set tunable white temperature and brightness (EGLO-ZM-TW)."""
    post_bridge(
        "/white",
        {
            "temperature": temperature_percent,
            "brightness": brightness_percent,
        },
    )
