from __future__ import annotations

from app.integrations.google_drive.content_outline import outline_hints_for_focus
from app.integrations.google_drive.retrieval_terms import prioritize_retrieval_terms


def test_outline_hints_collects_caps_headings() -> None:
    body = "\n".join(
        [
            "Intro paragraph.",
            "ITEMS",
            "Favorite items.",
            "SMITHING",
            "Forge ore.",
            "SNEAKING",
            "Stealth eye icon.",
        ]
    )
    outline = outline_hints_for_focus(body)
    assert "SMITHING" in outline
    assert "SNEAKING" in outline


def test_prioritize_drops_llm_terms_missing_from_file() -> None:
    body = "SMITHING\nForge and grindstone.\n" + "menus\n" * 20
    terms = prioritize_retrieval_terms(
        "tell me about ducks and smithing",
        body,
        ("ducks", "waterfowl", "smithing", "forge"),
    )
    lowered = {token.lower() for token in terms}
    assert "smithing" in lowered
    assert "ducks" not in lowered
    assert "waterfowl" not in lowered
