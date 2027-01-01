from __future__ import annotations

from app.integrations.google_drive.keyword_context import (
    has_keyword_context_hits,
    keyword_context_excerpt,
)


def test_keyword_context_finds_late_section_in_long_manual() -> None:
    early = "Items and Magic menus let you map favorites.\n" * 120
    sneaking = (
        "SNEAKING\n"
        "The Sneak Reticle is an eye that reflects whether you can be detected.\n"
        "Stealth factors include line of sight, darkness, movement, and sound.\n"
    )
    body = early + sneaking + early
    assert has_keyword_context_hits(body, "explain how sneaking works")
    excerpt = keyword_context_excerpt(body, "explain how sneaking works", max_chars=2500)
    assert "Sneak" in excerpt or "SNEAKING" in excerpt
    assert len(excerpt) <= 2500


def test_keyword_context_empty_when_no_terms_match() -> None:
    body = "Only unrelated filler about menus.\n" * 40
    assert not has_keyword_context_hits(body, "explain how sneaking works")
    assert keyword_context_excerpt(body, "explain how sneaking works", max_chars=2000) == ""
