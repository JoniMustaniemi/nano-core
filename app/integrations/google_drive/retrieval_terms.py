from __future__ import annotations

from collections.abc import Sequence

from app.integrations.google_drive.relevant_excerpt import (
    document_anchored_topics,
    document_search_tokens,
    salient_content_tokens,
)


def prioritize_retrieval_terms(
    question: str,
    content: str,
    terms: Sequence[str],
) -> tuple[str, ...]:
    """
    Prefer terms that appear in the file; keep user salient words; drop LLM guesses
    that do not occur in the cached text.
    """
    corpus = content.strip()
    q = question.strip()
    if not corpus or not terms:
        merged = document_search_tokens(q, extra_terms=terms)
        return tuple(merged)

    lowered = corpus.lower()
    user_salient = {token.lower() for token in salient_content_tokens(q, max_tokens=12)}
    in_document: list[str] = []
    user_carry: list[str] = []
    seen: set[str] = set()

    def add(token: str, bucket: list[str]) -> None:
        key = token.lower()
        if not key or key in seen:
            return
        seen.add(key)
        bucket.append(token)

    for token in terms:
        key = token.lower()
        if key in lowered:
            add(token, in_document)
        elif key in user_salient:
            add(token, user_carry)

    for token in salient_content_tokens(q, max_tokens=12):
        key = token.lower()
        if key in lowered:
            add(token, in_document)
        elif key in user_salient:
            add(token, user_carry)

    for token in document_anchored_topics(q, corpus, extra_terms=terms):
        add(token, in_document)

    if in_document:
        return tuple(in_document)
    ordered = user_carry
    if ordered:
        return tuple(ordered)
    return tuple(document_search_tokens(q, extra_terms=terms))
