from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True, slots=True)
class LightFixture:
    id: str
    label: str
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class LightTargetResolved:
    kind: Literal["resolved"] = "resolved"
    light_id: str = ""


@dataclass(frozen=True, slots=True)
class LightTargetAmbiguous:
    kind: Literal["ambiguous"] = "ambiguous"
    candidate_ids: tuple[str, ...] = ()


LightResolveResult = LightTargetResolved | LightTargetAmbiguous

_DEFAULT_FIXTURES: tuple[LightFixture, ...] = (
    LightFixture(
        id="room",
        label="room light",
        aliases=("room", "ceiling", "room light", "ceiling light", "the room"),
    ),
)

_catalog_override: tuple[LightFixture, ...] | None = None


def list_light_fixtures() -> tuple[LightFixture, ...]:
    """Return registered controllable lights (override in tests)."""
    if _catalog_override is not None:
        return _catalog_override
    return _DEFAULT_FIXTURES


def set_light_fixtures_for_tests(fixtures: tuple[LightFixture, ...] | None) -> None:
    """Replace the fixture catalog (tests only). Pass None to reset."""
    global _catalog_override
    _catalog_override = fixtures


def get_light_fixture(light_id: str) -> LightFixture | None:
    for fixture in list_light_fixtures():
        if fixture.id == light_id:
            return fixture
    return None


def _fixture_search_terms(fixture: LightFixture) -> tuple[str, ...]:
    seen: set[str] = set()
    terms: list[str] = []
    for raw in (fixture.label, *fixture.aliases):
        term = " ".join(raw.lower().split())
        if term and term not in seen:
            seen.add(term)
            terms.append(term)
    return tuple(sorted(terms, key=len, reverse=True))


def message_names_fixture(message: str, fixture: LightFixture) -> bool:
    lowered = " ".join(message.lower().split())
    for term in _fixture_search_terms(fixture):
        if " " in term:
            if term in lowered:
                return True
        elif re.search(rf"\b{re.escape(term)}\b", lowered):
            return True
    return False


def fixtures_matching_message(message: str) -> tuple[LightFixture, ...]:
    return tuple(f for f in list_light_fixtures() if message_names_fixture(message, f))


def resolve_light_target(message: str) -> LightResolveResult:
    """
    Resolve which light the user means.

    Single fixture with no conflicting name → that fixture. Multiple fixtures and no
    unique name in the message → ambiguous (caller must prompt).
    """
    fixtures = list_light_fixtures()
    if not fixtures:
        return LightTargetAmbiguous(candidate_ids=())

    matched = fixtures_matching_message(message)
    if len(matched) == 1:
        return LightTargetResolved(light_id=matched[0].id)
    if len(matched) > 1:
        return LightTargetAmbiguous(candidate_ids=tuple(f.id for f in matched))

    if len(fixtures) == 1:
        return LightTargetResolved(light_id=fixtures[0].id)

    return LightTargetAmbiguous(candidate_ids=tuple(f.id for f in fixtures))


def format_light_choice_prompt(candidate_ids: tuple[str, ...] | list[str]) -> str:
    labels: list[str] = []
    for light_id in candidate_ids:
        fixture = get_light_fixture(light_id)
        labels.append(fixture.label if fixture is not None else light_id)
    if len(labels) == 1:
        return f"Which light did you mean? I have {labels[0]}."
    if len(labels) == 2:
        return f"Which light? {labels[0].capitalize()} or {labels[1]}?"
    joined = ", ".join(labels[:-1]) + f", or {labels[-1]}"
    return f"Which light? {joined.capitalize()}?"
