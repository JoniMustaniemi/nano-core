from __future__ import annotations

import json

from app.assistant.flows.drive_ask_align import (
    judge_drive_answer_alignment,
    polish_drive_answer_alignment,
)


class _AlignClient:
    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls = 0

    def complete(self, messages, max_tokens=None, temperature=None):  # noqa: ANN001
        if not self._responses:
            return ""
        self.calls += 1
        return self._responses.pop(0)


_ALIGN_OK = {
    "answers_question": True,
    "grounded_in_source": True,
    "problems": [],
    "unsupported_claims": [],
}


def test_polish_skips_when_alignment_passes() -> None:
    client = _AlignClient(
        [
            json.dumps(_ALIGN_OK),
        ]
    )
    draft = "Sneaking uses the eye reticle: open means visible, closed means hidden."
    result, grounding_failed = polish_drive_answer_alignment(
        client,
        question="explain how sneaking works",
        answer=draft,
        source_material="SNEAKING: Sneak Reticle eye icon...",
    )
    assert result == draft
    assert not grounding_failed
    assert client.calls == 1


def test_polish_rewrites_when_misaligned() -> None:
    judge = json.dumps(
        {
            "answers_question": False,
            "problems": ["Answer discusses menus instead of sneaking."],
        }
    )
    fixed = "Sneaking is shown by the eye reticle closing when you are hidden."
    client = _AlignClient([judge, fixed, json.dumps(_ALIGN_OK)])
    draft = "The Items and Magic menus let you set favorites."
    material = "SNEAKING\nThe Sneak Reticle shows whether you are hidden."
    result, grounding_failed = polish_drive_answer_alignment(
        client,
        question="explain how sneaking works",
        answer=draft,
        source_material=material,
    )
    assert result == fixed
    assert not grounding_failed
    assert client.calls == 3


def test_judge_drive_answer_alignment_invalid_json_returns_no_problems() -> None:
    client = _AlignClient(["not json"])
    assert judge_drive_answer_alignment(client, "what is sneaking", "some text") == []


def test_polish_replaces_none_meta_fix_with_source_answer() -> None:
    judge = json.dumps(
        {
            "answers_question": False,
            "problems": ["Answer does not explain favorites."],
        }
    )
    bad_fix = (
        "NONE\n"
        "The draft answer is not a direct fix for the listed quality problems. "
        "Therefore, none of the given options are suitable responses based on the criteria."
    )
    refreshed = (
        "In Items and Magic menus, select an item and press Y to mark it as a favorite. "
        "Use M or Q to open and cycle the favorites list while playing."
    )
    material = (
        "FAVORITES\n"
        "Define favorites in Items and Magic menus by pressing Y on a selection. "
        "Pull up favorites with M or Q while playing."
    )
    client = _AlignClient([judge, bad_fix, refreshed, json.dumps(_ALIGN_OK)])
    draft = "The Items menu has many categories unrelated to favorites."
    result, grounding_failed = polish_drive_answer_alignment(
        client,
        question="explain how favorites work",
        answer=draft,
        source_material=material,
    )
    assert result == refreshed
    assert not grounding_failed
    assert client.calls == 4
