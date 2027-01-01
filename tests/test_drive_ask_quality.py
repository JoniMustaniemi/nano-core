from __future__ import annotations

from app.assistant.flows.drive_ask_quality import (
    answer_uses_outside_knowledge,
    summary_answer_needs_retry,
)


def test_summary_retry_short_answer() -> None:
    question = "mitä tämä dokumentti sisältää?"
    assert summary_answer_needs_retry(question, "Lyhyt.")
    assert not summary_answer_needs_retry(question, "A" * 130 + ". Toinen lause kuvaa asiaa.")


def test_answer_uses_outside_knowledge_detects_general_reply() -> None:
    general = (
        "A grindstone is a tool used for grinding grain into flour. "
        "While I have no specific information about any particular grindstone mentioned in this "
        "context, these general details should help you understand how they function."
    )
    assert answer_uses_outside_knowledge(general)
    assert answer_uses_outside_knowledge("N/A")
    assert not answer_uses_outside_knowledge(
        "The manual says grindstones improve weapon quality at a forge."
    )
