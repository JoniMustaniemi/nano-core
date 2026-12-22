from __future__ import annotations

import random

from app.runtime import status_copy


def test_processing_still_working_pool_has_twenty_five_unique_phrases() -> None:
    pool = status_copy.PROCESSING_STILL_WORKING_RESPONSES
    assert len(pool) == 25
    assert len(set(pool)) == 25
    for line in pool:
        assert line.strip()
        assert len(line) < 120


def test_choose_processing_still_working_response_returns_pool_member() -> None:
    phrase = status_copy.choose_processing_still_working_response()
    assert phrase in status_copy.PROCESSING_STILL_WORKING_RESPONSES


def test_choose_processing_still_working_avoids_repeat_when_possible(
    monkeypatch,
) -> None:
    monkeypatch.setattr(random, "choice", lambda items: items[0])
    avoid = status_copy.PROCESSING_STILL_WORKING_RESPONSES[0]
    pick = status_copy.choose_processing_still_working_response(avoid=avoid)
    assert pick != avoid
    assert pick in status_copy.PROCESSING_STILL_WORKING_RESPONSES


def test_client_copy_includes_processing_still_working_pool() -> None:
    payload = status_copy.client_copy_payload()
    pool = payload.get("processingStillWorkingPool")
    assert isinstance(pool, list)
    assert len(pool) == 25
