from datetime import UTC, datetime

from app.common.types import ProactiveOffer
from app.memory import internal_notes


def test_internal_note_lifecycle() -> None:
    offer = ProactiveOffer(
        kind="self_improvement_suggestion",
        title="Improve timers",
        summary="Make timer errors clearer.",
        payload={"goal": "clearer timer errors"},
        created_at=datetime.now(UTC),
    )
    note = internal_notes.add_internal_note(
        kind=offer.kind,
        title=offer.title,
        content=offer.summary,
        payload_json=offer.to_json(),
        next_attempt_at=datetime.now(UTC),
    )
    assert note.id is not None

    due = internal_notes.list_due_internal_notes(now=datetime.now(UTC))
    assert len(due) == 1

    internal_notes.mark_internal_note_delivered(note.id or 0)
    due_after = internal_notes.list_due_internal_notes(now=datetime.now(UTC))
    assert not due_after
