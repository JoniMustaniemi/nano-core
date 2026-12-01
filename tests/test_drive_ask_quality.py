from __future__ import annotations

from app.assistant.flows.drive_ask_quality import summary_answer_needs_retry


def test_summary_retry_short_answer() -> None:
    question = "mitä tämä dokumentti sisältää?"
    assert summary_answer_needs_retry(question, "Lyhyt.")
    assert not summary_answer_needs_retry(question, "A" * 130 + ". Toinen lause kuvaa asiaa.")
