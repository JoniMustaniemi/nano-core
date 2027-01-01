from __future__ import annotations

import re
from typing import Literal

DriveQuestionKind = Literal["summary", "narrow", "default"]

_COUNT_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bkuinka\s+monta\b",
        r"\bmonessako\b",
        r"\bmontako\b",
        r"\bpaljonko\b",
        r"\bhow\s+many\b",
        r"\bhow\s+much\b",
        r"\bcount\b",
        r"\bnumber\s+of\b",
    )
)

_NARROW_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bonko\b",
        r"\bvoiko\b",
        r"\bentä\b",
        r"\bmissä\b",
        r"\bmilloin\b",
        r"\bkenen\b",
        r"\bkuka\b",
        r"\bwhich\b",
        r"\bwhen\b",
        r"\bwhere\b",
        r"\bis\s+there\b",
        r"\bdoes\b",
        r"\bdo\b",
        r"\bwhat\s+is\s+(?:a|an|the)\b",
        r"\bwhat\s+are\b",
        r"\bwhat'?s\s+(?:a|an)\b",
        r"\bwhat\s+kind\b",
        r"\bwhat\s+type\b",
        r"\bmitä\s+on\b",
        r"\bmitä\s+ovat\b",
        r"\bmitä\s+tarkoittaa\b",
        r"\bdefine\b",
        r"\bdefinition\b",
        r"\bexplain\s+how\b",
        r"\bhow\s+do(?:es)?\b.+\bwork\b",
        r"\bhow\s+(?:to|can\s+i)\b",
        r"\bselitä\s+miten\b",
        r"\bselitä\s+kuinka\b",
        r"\bmiten\b.+\btoimii\b",
    )
)

_SUMMARY_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bmitä\b.*\bsisält",
        r"\bmitä\b.*\b(kertoo|kuvailee|käsittelee)\b",
        r"\bmistä\b.*\b(kertoo|käsittelee)\b",
        r"\bdokumentti\b.*\bsisält",
        r"\byhteenveto\b",
        r"\btiivistelmä\b",
        r"\btiivistä\b",
        r"\bluettele\b.*\b(kohdat|aiheet|osion)\b",
        r"\bwhat\b.*\b(contain|about|cover)\b",
        r"\bsummar(y|ize)\b",
        r"\boverview\b",
        r"\bwhat\s+is\s+this\s+(doc|file|document)\b",
        r"\btarkoitus\b",
        r"\brakenne\b",
    )
)


def is_drive_count_question(question: str) -> bool:
    text = question.strip()
    if not text:
        return False
    return any(pattern.search(text) for pattern in _COUNT_PATTERNS)


def is_drive_narrow_factual_question(question: str) -> bool:
    text = question.strip()
    if not text:
        return False
    if is_drive_count_question(text):
        return True
    return any(pattern.search(text) for pattern in _NARROW_PATTERNS)


def is_drive_summary_question(question: str) -> bool:
    text = question.strip()
    if not text:
        return False
    if is_drive_narrow_factual_question(text):
        return False
    return any(pattern.search(text) for pattern in _SUMMARY_PATTERNS)


def classify_drive_question(question: str) -> DriveQuestionKind:
    if is_drive_summary_question(question):
        return "summary"
    if is_drive_narrow_factual_question(question):
        return "narrow"
    return "default"
