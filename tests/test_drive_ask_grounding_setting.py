from __future__ import annotations

from types import SimpleNamespace

from app.config import drive_ask_grounding_enabled


def test_drive_ask_grounding_enabled_defaults_true_when_field_missing() -> None:
    stub = SimpleNamespace()
    assert drive_ask_grounding_enabled(stub) is True


def test_drive_ask_grounding_enabled_reads_setting() -> None:
    assert drive_ask_grounding_enabled(SimpleNamespace(google_drive_ask_grounding=False)) is False
    assert drive_ask_grounding_enabled(SimpleNamespace(google_drive_ask_grounding=True)) is True
