from __future__ import annotations

import json
import re

from app.assistant.prompts import (
    DRIVE_ASK_ANSWER_ALIGNMENT_PROMPT,
    DRIVE_ASK_ANSWER_FIX_PROMPT,
    DRIVE_ASK_NARROW_PROMPT,
)
from app.llm.protocol import LLMClient

_SOURCE_CONTEXT_MAX_CHARS = 12_000
_NONE_MARKERS = frozenset({"NONE", "none", "None", "N/A", "n/a", "N/A."})


def _parse_alignment_payload(raw: str) -> dict[str, object] | None:
    stripped = raw.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        stripped = "\n".join(lines[1:-1] if len(lines) > 2 else lines).strip()
    try:
        payload = json.loads(stripped)
    except json.JSONDecodeError:
        return None
    return payload if isinstance(payload, dict) else None


def _alignment_problems_from_payload(payload: dict[str, object]) -> list[str]:
    problems: list[str] = []
    raw_problems = payload.get("problems", [])
    if isinstance(raw_problems, list):
        problems.extend(str(problem).strip() for problem in raw_problems if str(problem).strip())
    unsupported = payload.get("unsupported_claims", [])
    if isinstance(unsupported, list):
        for claim in unsupported:
            text = str(claim).strip()
            if text:
                problems.append(f"Unsupported claim: {text}")
    if not problems:
        return ["The answer does not address the user's question or source material."]
    return problems


def judge_drive_answer_alignment(
    client: LLMClient,
    question: str,
    answer: str,
    *,
    source_material: str = "",
    grounding_enabled: bool = True,
) -> list[str]:
    q = question.strip()
    content = answer.strip()
    if not q or not content:
        return []
    material = source_material.strip()[:_SOURCE_CONTEXT_MAX_CHARS]
    source_block = (
        f"\n\nFile source material:\n{material}" if material and grounding_enabled else ""
    )
    messages = [
        {"role": "system", "content": DRIVE_ASK_ANSWER_ALIGNMENT_PROMPT},
        {
            "role": "user",
            "content": f"User question:\n{q}\n\nCandidate answer:\n{content}{source_block}",
        },
    ]
    try:
        raw = client.complete(messages=messages, max_tokens=280, temperature=0.0).strip()
    except Exception:
        return []
    payload = _parse_alignment_payload(raw)
    if payload is None or "answers_question" not in payload:
        return []
    answers_question = payload.get("answers_question") is True
    check_grounding = grounding_enabled and bool(material)
    grounded_ok = payload.get("grounded_in_source") is True if check_grounding else True
    if answers_question and grounded_ok:
        return []
    return _alignment_problems_from_payload(payload)


def _line_is_none_marker(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    if stripped in _NONE_MARKERS or stripped.upper() == "NONE":
        return True
    return bool(re.fullmatch(r"n/?a\.?", stripped, flags=re.IGNORECASE))


def _is_none_marker(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return True
    if _line_is_none_marker(stripped):
        return True
    first_line = stripped.splitlines()[0]
    return _line_is_none_marker(first_line)


_FIX_META_PATTERNS = (
    re.compile(r"quality\s+problem", re.IGNORECASE),
    re.compile(r"\bdraft\s+answer\b", re.IGNORECASE),
    re.compile(r"fixes?\s+every\s+listed\s+quality", re.IGNORECASE),
    re.compile(r"none\s+of\s+the\s+given\s+options", re.IGNORECASE),
    re.compile(r"suitable\s+responses?\s+based\s+on\s+the\s+criteria", re.IGNORECASE),
)


def drive_answer_is_unusable(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return True
    if _is_none_marker(stripped):
        return True
    return any(pattern.search(stripped) for pattern in _FIX_META_PATTERNS)


def answer_from_source_material(
    client: LLMClient,
    *,
    question: str,
    file_name: str | None,
    source_material: str,
) -> str:
    q = question.strip()
    material = source_material.strip()[:_SOURCE_CONTEXT_MAX_CHARS]
    if not q or not material:
        return ""
    name = (file_name or "").strip()
    name_line = f"File: {name}\n\n" if name else ""
    if "Recent conversation about this file:" in q or "Interpreted request:" in q:
        ask_section = q
    else:
        ask_section = f"Question: {q}"
    user_message = f"{name_line}File text:\n{material}\n\n{ask_section}"
    try:
        content = client.complete(
            messages=[
                {"role": "system", "content": DRIVE_ASK_NARROW_PROMPT},
                {"role": "user", "content": user_message},
            ],
            max_tokens=480,
            temperature=0.2,
        ).strip()
    except Exception:
        return ""
    if drive_answer_is_unusable(content):
        return ""
    return content


def rewrite_drive_answer_alignment(
    client: LLMClient,
    *,
    question: str,
    answer: str,
    problems: list[str],
    file_name: str | None,
    source_material: str,
) -> str:
    q = question.strip()
    material = source_material.strip()[:_SOURCE_CONTEXT_MAX_CHARS]
    if not q or not material or not problems:
        return answer
    name = (file_name or "").strip()
    name_line = f"File: {name}\n\n" if name else ""
    problem_lines = "\n".join(f"- {line}" for line in problems)
    user_message = (
        f"User question:\n{q}\n\n"
        f"Quality problems:\n{problem_lines}\n\n"
        f"{name_line}"
        f"File source material (only facts you may use):\n{material}\n\n"
        f"Draft answer:\n{answer.strip()}"
    )
    try:
        fixed = client.complete(
            messages=[
                {"role": "system", "content": DRIVE_ASK_ANSWER_FIX_PROMPT},
                {"role": "user", "content": user_message},
            ],
            max_tokens=480,
            temperature=0.2,
        ).strip()
    except Exception:
        return answer
    if not fixed or drive_answer_is_unusable(fixed):
        refreshed = answer_from_source_material(
            client,
            question=q,
            file_name=file_name,
            source_material=material,
        )
        if refreshed:
            return refreshed
        return answer
    return fixed


def polish_drive_answer_alignment(
    client: LLMClient,
    *,
    question: str,
    answer: str,
    file_name: str | None = None,
    source_material: str = "",
    grounding_enabled: bool = True,
) -> tuple[str, bool]:
    """
    Ask the model whether the answer addresses the question and source; rewrite once if not.

    Returns (answer, grounding_failed) where grounding_failed means the reply should not ship as fact.
    """
    stripped = answer.strip()
    if not stripped:
        return answer, False
    material = source_material.strip()
    if not material:
        return stripped, False
    problems = judge_drive_answer_alignment(
        client,
        question,
        stripped,
        source_material=material,
        grounding_enabled=grounding_enabled,
    )
    if not problems:
        return stripped, False
    fixed = rewrite_drive_answer_alignment(
        client,
        question=question,
        answer=stripped,
        problems=problems,
        file_name=file_name,
        source_material=material,
    )
    if drive_answer_is_unusable(fixed):
        return stripped, True
    recheck = judge_drive_answer_alignment(
        client,
        question,
        fixed,
        source_material=material,
        grounding_enabled=grounding_enabled,
    )
    if recheck:
        refreshed = answer_from_source_material(
            client,
            question=question,
            file_name=file_name,
            source_material=material,
        )
        if refreshed and not drive_answer_is_unusable(refreshed):
            second = judge_drive_answer_alignment(
                client,
                question,
                refreshed,
                source_material=material,
                grounding_enabled=grounding_enabled,
            )
            if second:
                return refreshed, True
            return refreshed, False
        return fixed, True
    return fixed, False
