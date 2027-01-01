from __future__ import annotations

from app.integrations.google_drive.chunking import iter_text_chunks
from app.integrations.google_drive.relevant_excerpt import (
    narrow_relevant_excerpt,
    select_relevant_chunks,
)


def test_narrow_relevant_excerpt_finds_name_and_salary_lines() -> None:
    body = "\n".join(
        [
            "Header row",
            "Name | Salary",
            "Alice | 4000",
            "Joni Virtanen | 5200",
            "Bob | 4100",
            "Footer notes about the office.",
        ]
    )
    filler = "Unrelated budget section.\n" * 40
    body = filler + body + "\n" + filler
    excerpt = narrow_relevant_excerpt(body, "paljonko on jonin palkka", max_chars=500)
    assert "Joni" in excerpt
    assert "5200" in excerpt
    assert len(excerpt) <= 500


def test_select_relevant_chunks_prefers_late_topic() -> None:
    early = "Items and Magic menus favorites.\n" * 80
    sneaking = "SNEAKING\nThe Sneak Reticle eye icon shows detection.\n" * 5
    text = early + sneaking
    all_chunks, _ = iter_text_chunks(text, size=400, overlap=40, max_chunks=None)
    selected, dropped = select_relevant_chunks(
        all_chunks,
        "explain how sneaking works",
        max_chunks=3,
    )
    assert dropped is True
    joined = "\n".join(selected)
    assert "Sneak" in joined or "SNEAKING" in joined
