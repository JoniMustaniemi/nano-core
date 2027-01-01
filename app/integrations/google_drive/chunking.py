from __future__ import annotations


def iter_text_chunks(
    text: str,
    *,
    size: int,
    overlap: int,
    max_chunks: int | None,
) -> tuple[list[str], bool]:
    """
    Split text into overlapping chunks for map-reduce Drive Q&A.

    Returns:
        Chunks and whether additional text was dropped due to max_chunks.
    """
    if not text:
        return [], False
    if size <= 0:
        raise ValueError("chunk size must be positive")
    overlap = max(0, min(overlap, size - 1))
    chunk_cap = max(1, max_chunks) if max_chunks is not None else None

    if len(text) <= size:
        return [text], False

    chunks: list[str] = []
    start = 0
    length = len(text)
    dropped = False

    while start < length:
        if chunk_cap is not None and len(chunks) >= chunk_cap:
            dropped = True
            break
        end = min(start + size, length)
        if end < length:
            end = _prefer_break(text, start, end)
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= length:
            break
        next_start = end - overlap
        if next_start <= start:
            next_start = end
        start = next_start

    return chunks, dropped


def _prefer_break(text: str, start: int, end: int) -> int:
    """Prefer breaking at paragraph or line boundary in the last 20% of the window."""
    window_start = start + int((end - start) * 0.8)
    segment = text[window_start:end]
    para = segment.rfind("\n\n")
    if para >= 0:
        return window_start + para + 2
    line = segment.rfind("\n")
    if line >= 0:
        return window_start + line + 1
    return end
