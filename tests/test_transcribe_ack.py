from __future__ import annotations

from app.runtime import status_copy


def test_voice_transcribe_ack_pool_has_thirty_five_phrases() -> None:
    assert len(status_copy.VOICE_TRANSCRIBE_ACK_RESPONSES) == 35


def test_choose_voice_transcribe_ack_response_returns_pool_member() -> None:
    phrase = status_copy.choose_voice_transcribe_ack_response()
    assert phrase in status_copy.VOICE_TRANSCRIBE_ACK_RESPONSES


def test_client_copy_includes_transcribe_ack_pool() -> None:
    payload = status_copy.client_copy_payload()
    pool = payload.get("transcribeAckPool")
    assert isinstance(pool, list)
    assert len(pool) == 35
