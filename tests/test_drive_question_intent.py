from __future__ import annotations

from app.integrations.google_drive.question_intent import (
    classify_drive_question,
    is_drive_count_question,
    is_drive_summary_question,
)


def test_summary_question_finnish() -> None:
    assert is_drive_summary_question("mitä tämä dokumentti sisältää?")
    assert classify_drive_question("Anna yhteenveto dokumentista") == "summary"


def test_count_is_not_summary() -> None:
    assert is_drive_count_question("kuinka monta työpaikkaa on listattuna?")
    assert not is_drive_summary_question("kuinka monta työpaikkaa on listattuna?")
    assert classify_drive_question("kuinka monta työpaikkaa on listattuna?") == "narrow"
    assert classify_drive_question("paljonko on jonin palkka") == "narrow"


def test_default_question() -> None:
    assert classify_drive_question("Kuka on vastuussa?") == "narrow"
    assert classify_drive_question("Selitä kohta 3") == "default"


def test_definition_question_is_narrow() -> None:
    assert classify_drive_question("what is a grindstone") == "narrow"
    assert classify_drive_question("what kind of penalties?") == "narrow"
    assert classify_drive_question("explain how sneaking works") == "narrow"
    assert classify_drive_question("what is this file about") == "summary"
