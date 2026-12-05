from datetime import UTC, datetime

from app.common.types import ProactiveOffer
from app.memory import internal_notes, repository


def test_storage_snapshot_exposes_saved_records(api_client) -> None:
    """
    Verify that storage snapshot exposes saved records.

    Returns:
        None.
    """
    repository.add_chat_message(conversation_id="default", role="user", content="hello")
    offer = ProactiveOffer(
        kind="self_improvement_suggestion",
        title="Improve timers",
        summary="Make timer errors clearer.",
        payload={"goal": "clearer timer errors"},
        created_at=datetime.now(UTC),
    )
    internal_notes.add_internal_note(
        kind=offer.kind,
        title=offer.title,
        content=offer.summary,
        payload_json=offer.to_json(),
        next_attempt_at=datetime.now(UTC),
    )

    storage = api_client.get("/api/storage")

    assert storage.status_code == 200
    payload = storage.json()
    assert payload["chat_messages"][0]["content"] == "hello"
    assert payload["internal_notes"][0]["title"] == "Improve timers"
    assert "notes" not in payload
    assert "reminders" not in payload
