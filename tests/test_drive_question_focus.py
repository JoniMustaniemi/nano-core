from __future__ import annotations

from app.integrations.google_drive.keyword_context import keyword_context_excerpt
from app.integrations.google_drive.question_focus import (
    _terms_from_payload,
    sanitize_retrieval_terms,
)
from app.integrations.google_drive.relevant_excerpt import document_anchored_topics


def test_sanitize_retrieval_terms_strips_filler() -> None:
    terms = sanitize_retrieval_terms(["how", "smithing", "tell me about forge"])
    assert "smithing" in terms
    assert "forge" in terms
    assert "how" not in terms


def test_terms_from_payload_parses_search_terms() -> None:
    terms = _terms_from_payload(
        {
            "user_intent": "how crafting metal weapons works",
            "search_terms": ["smithing", "grindstone", "tempering"],
        }
    )
    assert "smithing" in terms
    assert "grindstone" in terms


def test_llm_terms_anchor_vague_user_phrasing() -> None:
    body = "Menus.\n" * 60 + "SMITHING\nForge and grindstone improve Smithing.\n"
    vague = "hey can you tell me about that metal crafting skill thing"
    llm_terms = ("smithing", "forge", "grindstone", "crafting")
    anchors = document_anchored_topics(vague, body, extra_terms=llm_terms)
    assert any("smith" in token for token in anchors)
    excerpt = keyword_context_excerpt(body, vague, max_chars=800, extra_terms=llm_terms)
    assert "SMITHING" in excerpt or "Smithing" in excerpt
