from __future__ import annotations

from app.integrations.google_drive.keyword_context import keyword_context_excerpt
from app.integrations.google_drive.question_context import (
    compose_retrieval_question,
    introduces_new_topic,
    is_follow_up_question,
    should_attach_conversation_context,
)


def test_follow_up_detects_pronouns() -> None:
    assert is_follow_up_question("nice. how do i level it?")
    assert not is_follow_up_question("tell me about smithing")


def test_compose_retrieval_question_includes_prior_turn() -> None:
    context = "User: tell me about smithing\nAssistant: Smithing uses forges."
    merged = compose_retrieval_question("how do i level it?", context)
    assert "smithing" in merged.lower()
    assert "Current question" in merged


def test_alchemy_after_horses_does_not_attach_horse_context() -> None:
    context = (
        "User: are there horses in skyrim?\n"
        "Assistant: Yes, horses are at stables.\n"
        "User: i lost my horse\n"
        "Assistant: Buy a new one at the stable."
    )
    question = "thx! im interested in alchemy. can you tell me how that is done?"
    assert introduces_new_topic(question, context)
    assert not should_attach_conversation_context(question, context)
    merged = compose_retrieval_question(question, context)
    assert merged == question
    assert "horse" not in merged.lower()


def test_follow_up_search_finds_smithing_section() -> None:
    body = "Menus.\n" * 80 + "SMITHING\nImprove at forge and grindstone.\n"
    context = "User: tell me about smithing"
    merged = compose_retrieval_question("how do i level it?", context)
    excerpt = keyword_context_excerpt(body, merged, max_chars=1200)
    assert "SMITHING" in excerpt or "forge" in excerpt.lower()
