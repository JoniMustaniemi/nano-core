from __future__ import annotations

import re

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


def score_text_for_question(text: str, question: str) -> int:
    tokens = _scoring_tokens(question)
    if not tokens or not text:
        return 0
    lowered = text.lower()
    return sum(lowered.count(token) for token in tokens)


def select_relevant_chunks(
    chunks: list[str],
    question: str,
    *,
    max_chunks: int,
) -> tuple[list[str], bool]:
    """Keep the top-scoring chunks for map-reduce Q&A (stable ties by document order)."""
    cap = max(1, max_chunks)
    if len(chunks) <= cap:
        return chunks, False
    ranked = [
        (score_text_for_question(chunk, question), index, chunk)
        for index, chunk in enumerate(chunks)
    ]
    ranked.sort(key=lambda entry: (-entry[0], entry[1]))
    selected = ranked[:cap]
    selected.sort(key=lambda entry: entry[1])
    return [chunk for _, _, chunk in selected], True


def excerpt_matches_question(excerpt: str, question: str) -> bool:
    if not excerpt.strip():
        return False
    return score_text_for_question(excerpt, question) > 0


def narrow_relevant_excerpt(
    content: str,
    question: str,
    *,
    max_chars: int,
) -> str:
    """
    Build a compact excerpt using keyword context search over the file text.
    """
    from app.integrations.google_drive.keyword_context import keyword_context_excerpt

    return keyword_context_excerpt(content, question, max_chars=max_chars)


def keyword_search_excerpt(
    content: str,
    question: str,
    *,
    max_chars: int,
) -> str:
    """Alias for keyword-based context excerpt (PDF / cached plain text)."""
    return narrow_relevant_excerpt(content, question, max_chars=max_chars)
