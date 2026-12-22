from __future__ import annotations

_SMALL_NUMBER_WORDS: dict[str, int] = {
    "zero": 0,
    "oh": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}

_TENS_NUMBER_WORDS: dict[str, int] = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}

_ARTICLE_ALONE: frozenset[str] = frozenset({"a", "an", "and"})


def words_to_number(raw: str) -> int | None:
    """
    Parse a spoken English number phrase (e.g. ``twenty one``, ``one hundred``).
    """
    cleaned = raw.replace("-", " ")
    tokens = [token for token in cleaned.split() if token != "and"]
    if not tokens:
        return None
    if tokens == ["a"] or tokens == ["an"]:
        return 1

    total = 0
    current = 0
    for token in tokens:
        if token in {"a", "an"}:
            current += 1
            continue
        if token in _SMALL_NUMBER_WORDS:
            current += _SMALL_NUMBER_WORDS[token]
            continue
        if token in _TENS_NUMBER_WORDS:
            current += _TENS_NUMBER_WORDS[token]
            continue
        if token == "hundred":
            if current == 0:
                current = 1
            current *= 100
            continue
        return None

    total += current
    return total


def _token_is_number_word(token: str) -> bool:
    lowered = token.lower()
    return (
        lowered in _SMALL_NUMBER_WORDS
        or lowered in _TENS_NUMBER_WORDS
        or lowered in _ARTICLE_ALONE
        or lowered == "hundred"
    )


def replace_spoken_numbers(text: str, *, max_value: int | None = 999) -> str:
    """
    Replace sequences of spoken number words with decimal digits.

    Leaves lone articles (``a``, ``an``, ``and``) unchanged so phrases like
    ``set a timer`` still parse correctly.
    """
    words = text.split()
    if not words:
        return text

    out: list[str] = []
    index = 0
    while index < len(words):
        matched = False
        max_end = min(index + 6, len(words))
        for end in range(max_end, index, -1):
            chunk = words[index:end]
            if len(chunk) == 1 and chunk[0].lower() in _ARTICLE_ALONE:
                break
            phrase = " ".join(word.lower() for word in chunk)
            if not all(_token_is_number_word(word) for word in chunk):
                continue
            value = words_to_number(phrase)
            if value is None:
                continue
            if max_value is not None and value > max_value:
                continue
            out.append(str(value))
            index = end
            matched = True
            break
        if not matched:
            out.append(words[index])
            index += 1

    return " ".join(out)
