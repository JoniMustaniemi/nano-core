from __future__ import annotations

import pytest

from app.home.light_catalog import (
    LightFixture,
    LightTargetAmbiguous,
    LightTargetResolved,
    format_light_choice_prompt,
    resolve_light_target,
    set_light_fixtures_for_tests,
)


@pytest.fixture(autouse=True)
def _reset_catalog() -> None:
    yield
    set_light_fixtures_for_tests(None)


def test_resolve_single_fixture_defaults_to_room() -> None:
    result = resolve_light_target("brightness 100")
    assert isinstance(result, LightTargetResolved)
    assert result.light_id == "room"


def test_resolve_two_fixtures_ambiguous_without_name() -> None:
    set_light_fixtures_for_tests(
        (
            LightFixture(id="room", label="room light", aliases=("room",)),
            LightFixture(id="bedroom", label="bedroom lamp", aliases=("bedroom",)),
        )
    )
    result = resolve_light_target("brightness 80")
    assert isinstance(result, LightTargetAmbiguous)
    assert set(result.candidate_ids) == {"room", "bedroom"}


def test_resolve_two_fixtures_named_match() -> None:
    set_light_fixtures_for_tests(
        (
            LightFixture(id="room", label="room light", aliases=("room",)),
            LightFixture(id="bedroom", label="bedroom lamp", aliases=("bedroom",)),
        )
    )
    result = resolve_light_target("bedroom brightness 80")
    assert isinstance(result, LightTargetResolved)
    assert result.light_id == "bedroom"


def test_format_light_choice_prompt_two_labels() -> None:
    text = format_light_choice_prompt(("room", "bedroom"))
    assert "room light" in text.lower()
    assert "bedroom" in text.lower()
