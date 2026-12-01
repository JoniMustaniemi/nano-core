from __future__ import annotations

import pytest

from app.integrations.google_drive.chunking import iter_text_chunks


def test_single_chunk_when_small() -> None:
    text = "hello world"
    chunks, dropped = iter_text_chunks(text, size=100, overlap=10, max_chunks=5)
    assert chunks == [text]
    assert dropped is False


def test_empty_text() -> None:
    chunks, dropped = iter_text_chunks("", size=100, overlap=0, max_chunks=3)
    assert chunks == []
    assert dropped is False


def test_overlap_and_sizes() -> None:
    text = "a" * 250 + "\n\n" + "b" * 250
    chunks, dropped = iter_text_chunks(text, size=200, overlap=50, max_chunks=10)
    assert len(chunks) >= 2
    assert all(len(c) <= 200 for c in chunks)
    assert dropped is False


def test_prefers_paragraph_break() -> None:
    part1 = "x" * 150
    part2 = "y" * 150
    text = part1 + "\n\n" + part2
    chunks, _ = iter_text_chunks(text, size=180, overlap=0, max_chunks=5)
    assert len(chunks) == 2
    assert "x" in chunks[0]
    assert "y" in chunks[1]


def test_max_chunks_trims_and_sets_dropped() -> None:
    text = "word " * 5000
    chunks, dropped = iter_text_chunks(text, size=500, overlap=0, max_chunks=3)
    assert len(chunks) == 3
    assert dropped is True


def test_invalid_size_raises() -> None:
    with pytest.raises(ValueError):
        iter_text_chunks("x", size=0, overlap=0, max_chunks=1)
