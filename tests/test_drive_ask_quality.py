from __future__ import annotations

from app.assistant.flows.drive_ask_quality import (
    count_answer_needs_rewrite,
    looks_like_broken_finnish,
    summary_answer_needs_retry,
)


def test_broken_finnish_pattern() -> None:
    assert looks_like_broken_finnish("Työpaikkaa listattuun on 34 työpaikkoja.")


def test_count_rewrite_when_no_digit() -> None:
    question = "kuinka monta työpaikkaa on listattuna?"
    assert count_answer_needs_rewrite(question, "Monia työpaikkoja.")


def test_summary_retry_short_answer() -> None:
    question = "mitä tämä dokumentti sisältää?"
    assert summary_answer_needs_retry(question, "Lyhyt.")
    assert not summary_answer_needs_retry(question, "A" * 130 + ". Toinen lause kuvaa asiaa.")
