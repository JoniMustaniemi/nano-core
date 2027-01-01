from __future__ import annotations

from app.integrations.google_drive.chunking import iter_text_chunks
from app.integrations.google_drive.relevant_excerpt import (
    document_anchored_topics,
    document_search_tokens,
    excerpt_covers_document_topics,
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


def test_document_anchored_topics_any_phrasing() -> None:
    body = "Menus and items.\n" * 40 + "SMITHING\nForge ore into weapons.\n"
    question = "hey can you tell me how smithing is doen please"
    assert "smithing" in document_search_tokens(question)
    anchors = document_anchored_topics(question, body)
    assert any("smith" in token for token in anchors)


def test_excerpt_covers_document_topics_for_casual_question() -> None:
    body = "Intro.\n" * 80 + "SMITHING\nYou improve smithing at forges.\n"
    excerpt = narrow_relevant_excerpt(
        body,
        "random words smithing stuff idk",
        max_chars=600,
    )
    assert excerpt_covers_document_topics(
        excerpt,
        "random words smithing stuff idk",
        body,
    )


def test_select_relevant_chunks_pins_anchored_topic() -> None:
    early = "Crimes and bounty.\n" * 90
    smithing = "SMITHING\nImprove at the forge and grindstone.\n" * 4
    text = early + smithing
    all_chunks, _ = iter_text_chunks(text, size=400, overlap=40, max_chunks=None)
    selected, dropped = select_relevant_chunks(
        all_chunks,
        "whatever smithing lol",
        max_chunks=3,
        content=text,
        anchor_tokens=document_anchored_topics("whatever smithing lol", text),
    )
    assert dropped is True
    joined = "\n".join(selected)
    assert "SMITHING" in joined or "forge" in joined.lower()
