from __future__ import annotations

from app.integrations.google_drive.keyword_context import keyword_context_excerpt
from app.integrations.google_drive.question_context import (
    compose_retrieval_question,
    is_follow_up_question,
)


def test_follow_up_detects_pronouns() -> None:
    assert is_follow_up_question("nice. how do i level it?")
    assert not is_follow_up_question("tell me about smithing")


def test_compose_retrieval_question_includes_prior_turn() -> None:
    context = "User: tell me about smithing\nAssistant: Smithing uses forges."
    merged = compose_retrieval_question("how do i level it?", context)
    assert "smithing" in merged.lower()
    assert "Current question" in merged


def test_follow_up_search_finds_smithing_section() -> None:
    body = "Menus.\n" * 80 + "SMITHING\nImprove at forge and grindstone.\n"
    context = "User: tell me about smithing"
    merged = compose_retrieval_question("how do i level it?", context)
    excerpt = keyword_context_excerpt(body, merged, max_chars=1200)
    assert "SMITHING" in excerpt or "forge" in excerpt.lower()
