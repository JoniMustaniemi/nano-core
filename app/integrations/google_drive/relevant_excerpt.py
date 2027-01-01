from __future__ import annotations

import re
from collections.abc import Sequence

_MIN_TOKEN_LEN = 3
_SCORE_STOPWORDS = frozenset(
    {
        "about",
        "explain",
        "from",
        "have",
        "help",
        "how",
        "into",
        "like",
        "that",
        "this",
        "what",
        "when",
        "where",
        "which",
        "who",
        "why",
        "with",
        "work",
        "works",
        "your",
        "the",
        "and",
        "for",
        "are",
        "does",
        "can",
    }
)

_TOPIC_STOPWORDS = _SCORE_STOPWORDS | frozenset(
    {
        "tell",
        "hey",
        "please",
        "could",
        "would",
        "should",
        "there",
        "they",
        "them",
        "then",
        "than",
        "just",
        "also",
        "been",
        "being",
        "will",
        "done",
        "doen",
    }
)


def _question_tokens(question: str) -> list[str]:
    raw = re.findall(r"[\wåäöÅÄÖ]+", question.lower())
    seen: set[str] = set()
    tokens: list[str] = []
    for token in raw:
        if len(token) < _MIN_TOKEN_LEN:
            continue
        candidates = [token]
        if len(token) >= 5:
            candidates.append(token[:4])
        for piece in candidates:
            if piece in seen:
                continue
            seen.add(piece)
            tokens.append(piece)
    return tokens


def _scoring_tokens(question: str) -> list[str]:
    tokens = _question_tokens(question)
    filtered = [token for token in tokens if token not in _SCORE_STOPWORDS]
    return filtered or tokens


_CONTENT_STOPWORDS = _TOPIC_STOPWORDS | frozenset(
    {
        "you",
        "your",
        "yours",
        "file",
        "doc",
        "docs",
        "document",
        "nano",
        "drive",
        "google",
        "cached",
        "cache",
        "section",
        "chapter",
        "page",
        "pages",
        "part",
        "parts",
        "thing",
        "things",
        "stuff",
        "something",
        "anything",
        "someone",
        "anyone",
        "here",
        "there",
        "really",
        "very",
        "quite",
        "maybe",
        "know",
        "want",
        "need",
        "give",
        "said",
        "says",
        "mean",
        "means",
    }
)


def salient_content_tokens(question: str, *, max_tokens: int = 16) -> list[str]:
    """
    Content-bearing terms from the user question, independent of sentence template.
    """
    text = question.strip()
    if not text:
        return []
    candidates: list[str] = []
    for token in _question_tokens(text):
        if token in _CONTENT_STOPWORDS:
            continue
        candidates.append(token)
    for word in re.findall(r"[\wåäöÅÄÖ]+", text.lower()):
        if len(word) < _MIN_TOKEN_LEN or word in _CONTENT_STOPWORDS:
            continue
        if word not in candidates:
            candidates.append(word)
    seen: set[str] = set()
    ordered: list[str] = []
    for token in sorted(candidates, key=len, reverse=True):
        key = token.lower()
        if key in seen:
            continue
        seen.add(key)
        ordered.append(token)
        if len(ordered) >= max(1, max_tokens):
            break
    return ordered


def document_search_tokens(
    question: str,
    *,
    extra_terms: Sequence[str] = (),
) -> list[str]:
    """Merged search terms for keyword excerpt and chunk scoring."""
    merged: list[str] = []
    seen: set[str] = set()
    boosted = [str(term) for term in extra_terms if str(term).strip()]
    for token in boosted + salient_content_tokens(question) + _scoring_tokens(question):
        key = token.lower()
        if key in seen:
            continue
        seen.add(key)
        merged.append(token)
    return merged


def document_anchored_topics(
    question: str,
    content: str,
    *,
    max_topics: int = 12,
    extra_terms: Sequence[str] = (),
) -> list[str]:
    """Salient question terms that literally appear in the cached file."""
    text = content.strip()
    if not text:
        return []
    lowered = text.lower()
    anchors: list[str] = []
    seen: set[str] = set()
    for token in document_search_tokens(question, extra_terms=extra_terms):
        key = token.lower()
        if key in seen:
            continue
        if key in lowered:
            seen.add(key)
            anchors.append(token)
        if len(anchors) >= max(1, max_topics):
            break
    return anchors


def primary_focus_tokens(
    question: str,
    *,
    max_tokens: int = 6,
    extra_terms: Sequence[str] = (),
) -> list[str]:
    """Top salient terms (used for chunk pinning when full file is unavailable)."""
    merged = list(extra_terms) + salient_content_tokens(question, max_tokens=max_tokens)
    seen: set[str] = set()
    ordered: list[str] = []
    for token in merged:
        key = str(token).lower()
        if key in seen:
            continue
        seen.add(key)
        ordered.append(str(token))
        if len(ordered) >= max_tokens:
            break
    return ordered


def answer_reflects_document_topics(
    question: str,
    answer: str,
    content: str,
    *,
    extra_terms: Sequence[str] = (),
) -> bool:
    anchors = document_anchored_topics(question, content, extra_terms=extra_terms)
    if not anchors:
        return True
    lowered = answer.lower()
    return any(token.lower() in lowered for token in anchors)


def excerpt_covers_document_topics(
    excerpt: str,
    question: str,
    content: str,
    *,
    extra_terms: Sequence[str] = (),
) -> bool:
    if not excerpt.strip():
        return False
    anchors = document_anchored_topics(question, content, extra_terms=extra_terms)
    if anchors:
        lowered = excerpt.lower()
        return any(token.lower() in lowered for token in anchors)
    return excerpt_matches_question(excerpt, question)


def score_text_for_question(
    text: str,
    question: str,
    *,
    content: str = "",
    extra_terms: Sequence[str] = (),
) -> int:
    tokens = document_search_tokens(question, extra_terms=extra_terms)
    if not tokens or not text:
        return 0
    lowered = text.lower()
    base = sum(lowered.count(token) for token in tokens)
    if not content.strip():
        return base
    anchors = {
        token.lower()
        for token in document_anchored_topics(question, content, extra_terms=extra_terms)
    }
    if not anchors:
        return base
    bonus = 0
    for token in tokens:
        if token.lower() in anchors:
            weight = 6 if len(token) >= 6 else 4 if len(token) >= 4 else 2
            bonus += lowered.count(token) * weight
    return base + bonus


def _chunk_indices_for_anchor_tokens(
    chunks: list[str],
    tokens: list[str],
) -> list[int]:
    forced: list[int] = []
    if not tokens:
        return forced
    lowered = [chunk.lower() for chunk in chunks]
    for token in tokens:
        needle = token.lower()
        best_index = -1
        best_hits = 0
        for index, chunk in enumerate(lowered):
            hits = chunk.count(needle)
            if hits > best_hits:
                best_hits = hits
                best_index = index
        if best_index >= 0 and best_hits > 0 and best_index not in forced:
            forced.append(best_index)
    return forced


def _drop_lowest_scoring_chunk(
    chunks: list[str],
    question: str,
    picked_indices: list[int],
    *,
    content: str,
    protected: set[int],
    extra_terms: Sequence[str] = (),
) -> bool:
    lowest_index = -1
    lowest_score = 0
    for pick in picked_indices:
        if pick in protected:
            continue
        score = score_text_for_question(
            chunks[pick],
            question,
            content=content,
            extra_terms=extra_terms,
        )
        if lowest_index < 0 or score < lowest_score:
            lowest_index = pick
            lowest_score = score
    if lowest_index < 0:
        return False
    picked_indices.remove(lowest_index)
    return True


def select_relevant_chunks(
    chunks: list[str],
    question: str,
    *,
    max_chunks: int,
    content: str = "",
    anchor_tokens: list[str] | None = None,
    extra_terms: Sequence[str] = (),
) -> tuple[list[str], bool]:
    """Keep the top-scoring chunks for map-reduce Q&A (stable ties by document order)."""
    cap = max(1, max_chunks)
    if len(chunks) <= cap:
        return chunks, False
    corpus = content.strip()
    anchors = anchor_tokens
    if anchors is None and corpus:
        anchors = document_anchored_topics(question, corpus, extra_terms=extra_terms)
    if not anchors:
        anchors = primary_focus_tokens(question, extra_terms=extra_terms)
    ranked = [
        (
            score_text_for_question(
                chunk,
                question,
                content=corpus,
                extra_terms=extra_terms,
            ),
            index,
            chunk,
        )
        for index, chunk in enumerate(chunks)
    ]
    ranked.sort(key=lambda entry: (-entry[0], entry[1]))
    picked_indices: list[int] = []
    for _score, index, _chunk in ranked:
        if index in picked_indices:
            continue
        picked_indices.append(index)
        if len(picked_indices) >= cap:
            break
    forced = _chunk_indices_for_anchor_tokens(chunks, anchors)
    protected = set(forced)
    for index in forced:
        if index in picked_indices:
            continue
        if len(picked_indices) >= cap and not _drop_lowest_scoring_chunk(
            chunks,
            question,
            picked_indices,
            content=corpus,
            protected=protected,
            extra_terms=extra_terms,
        ):
            continue
        picked_indices.append(index)
    picked_indices.sort()
    return [chunks[index] for index in picked_indices], True


def excerpt_matches_question(excerpt: str, question: str) -> bool:
    if not excerpt.strip():
        return False
    return score_text_for_question(excerpt, question) > 0


def narrow_relevant_excerpt(
    content: str,
    question: str,
    *,
    max_chars: int,
    extra_terms: Sequence[str] = (),
) -> str:
    """
    Build a compact excerpt using keyword context search over the file text.
    """
    from app.integrations.google_drive.keyword_context import keyword_context_excerpt

    return keyword_context_excerpt(
        content,
        question,
        max_chars=max_chars,
        extra_terms=extra_terms,
    )


def keyword_search_excerpt(
    content: str,
    question: str,
    *,
    max_chars: int,
    extra_terms: Sequence[str] = (),
) -> str:
    """Alias for keyword-based context excerpt (PDF / cached plain text)."""
    return narrow_relevant_excerpt(
        content,
        question,
        max_chars=max_chars,
        extra_terms=extra_terms,
    )
