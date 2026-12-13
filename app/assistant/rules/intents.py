from __future__ import annotations

import re

DIRECT_ANSWER_TRIGGERS: tuple[str, ...] = ("help",)

CAPABILITY_QUESTION_TRIGGERS: tuple[str, ...] = (
    "what can you do",
    "what do you do",
    "what are your capabilities",
    "what are you able to do",
    "capabilities",
)

IDENTITY_OR_CAPABILITY_TRIGGERS: tuple[str, ...] = CAPABILITY_QUESTION_TRIGGERS + (
    "who are you",
    "what are you",
    "introduce yourself",
)

IDENTITY_QUESTION_TRIGGERS: tuple[str, ...] = (
    "who are you",
    "introduce yourself",
    "what are you",
    "tell me about yourself",
    "tell me about himself",
    "tell me about herself",
    "tell me about itself",
    "tell me who you are",
    "who is nano",
    "what is nano",
)

IDENTITY_QUESTION_PATTERNS: tuple[str, ...] = (
    r"\bwho are you\b",
    r"\bintroduce yourself\b",
    r"\bwhat are you\b",
    r"\btell me about (?:yourself|himself|herself|itself)\b",
    r"\btell me who you are\b",
    r"\bwho is nano\b",
    r"\bwhat is nano\b",
)

WIPE_REQUEST_TRIGGERS: tuple[str, ...] = (
    "wipe",
    "erase",
    "clear",
    "reset",
    "delete",
    "remove",
    "purge",
    "forget",
)

WIPE_TARGET_TRIGGERS: tuple[str, ...] = (
    "database",
    "memory",
    "data",
    "local",
    "stored",
    "everything",
    "yourself",
    "your self",
)

INTERNAL_NOTE_LIST_PATTERNS: tuple[str, ...] = (
    r"\b(?:list|show|tell(?: me)?(?: about)?|read|what(?:'s| are)?)\b.*\binternal notes?\b",
    r"\binternal notes?\b.*\b(?:list|show|tell|read|what)\b",
    r"\bwhat\b.*\b(?:follow[\s-]?up|deferred)\b.*\bnotes?\b",
    r"\bwhat\b.*\bnotes?\b.*\b(?:follow[\s-]?up|discuss later|saved for later)\b",
    r"\bwhat do you want to discuss\b",
    r"\bwhat are you saving to discuss\b",
)

SYSTEM_ANALYSIS_PATTERNS: tuple[str, ...] = (
    r"\bsystem\s+analysis\b",
    r"\banalyze\s+(?:my\s+)?system\b",
    r"\brun\s+(?:a\s+)?system\s+analysis\b",
    r"\bcan\s+you\s+run\s+(?:a\s+)?system\s+analysis\b",
    r"\bcheck\s+(?:my\s+)?system\s+specs?\b",
    r"\bwhat\s+are\s+my\s+system\s+specs\b",
    r"\bhow\s+much\s+memory\b",
)

REBOOT_REQUEST_PATTERNS: tuple[str, ...] = (
    r"\breboot\b.*\b(?:pi|raspberry|raspberry pi|device|system)\b",
    r"\b(?:pi|raspberry|raspberry pi)\b.*\breboot\b",
    r"\brestart\b.*\b(?:pi|raspberry|raspberry pi|device|system)\b",
    r"\b(?:pi|raspberry|raspberry pi)\b.*\brestart\b",
    r"^\s*reboot(?:\s+the\s+(?:pi|raspberry pi))?\s*\.?$",
)

SERVICE_RESTART_REQUEST_PATTERNS: tuple[str, ...] = (
    r"\brestart\b.*\b(?:yourself|nano|nano-?core|service|server)\b",
    r"\b(?:yourself|nano)\b.*\brestart\b",
    r"^\s*restart(?:\s+(?:yourself|nano|nano-core|the\s+service|the\s+server))?\s*\.?$",
)

UPDATE_REQUEST_PATTERNS: tuple[str, ...] = (
    r"\bcheck\b.*\b(?:for\s+)?updates?\b",
    r"\b(?:install|apply|run)\b.*\bupdate\b",
    r"\bupdate\b.*\b(?:nano|yourself|nano-?core|software)\b",
    r"^\s*update(?:\s+(?:nano|yourself|nano-core))?\s*\.?$",
)

_SERVICE_RESTART_EXCLUSIONS: tuple[str, ...] = (
    "pi",
    "raspberry",
    "device",
    "system",
)


def _contains_term(lowered_message: str, term: str) -> bool:
    if " " in term:
        return term in lowered_message
    return re.search(rf"\b{re.escape(term)}\b", lowered_message) is not None


def needs_reboot_confirmation(message: str) -> bool:
    lowered = " ".join(message.lower().split())
    return any(re.search(pattern, lowered) for pattern in REBOOT_REQUEST_PATTERNS)


def needs_service_restart_confirmation(message: str) -> bool:
    lowered = " ".join(message.lower().split())
    if any(term in lowered for term in _SERVICE_RESTART_EXCLUSIONS):
        return False
    return any(re.search(pattern, lowered) for pattern in SERVICE_RESTART_REQUEST_PATTERNS)


def needs_update_confirmation(message: str) -> bool:
    lowered = " ".join(message.lower().split())
    return any(re.search(pattern, lowered) for pattern in UPDATE_REQUEST_PATTERNS)


def is_identity_question(message: str) -> bool:
    """
    Return whether the message asks who Nano is.

    Args:
        message: User message or prompt text.

    Returns:
        True when the user is asking about Nano's identity.
    """
    lowered = " ".join(message.lower().split())
    if any(trigger in lowered for trigger in IDENTITY_QUESTION_TRIGGERS):
        return True
    return any(re.search(pattern, lowered) for pattern in IDENTITY_QUESTION_PATTERNS)


def is_capability_question(message: str) -> bool:
    """
    Return whether the message asks what Nano can do.

    Args:
        message: User message or prompt text.

    Returns:
        True when the user is asking about capabilities.
    """
    lowered = message.lower()
    return any(trigger in lowered for trigger in CAPABILITY_QUESTION_TRIGGERS)


def should_answer_without_tools(message: str) -> bool:
    """
    Return whether answer without tools.

    Args:
        message: User message or prompt text.

    Returns:
        True when the condition is met; otherwise false.
    """
    lowered = message.lower()
    return any(trigger in lowered for trigger in DIRECT_ANSWER_TRIGGERS)


_ROOM_LIGHT_FIXTURE = r"(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?(?:light|lamp)s?"


def is_turn_room_light_on_request(message: str) -> bool:
    """
    Return whether the user wants the room BLE light turned on.

    Args:
        message: User message or prompt text.

    Returns:
        True when the message is an explicit on request, not incidental mention of lights.
    """
    lowered = " ".join(message.lower().split())
    patterns = (
        rf"\bturn\s+on\s+{_ROOM_LIGHT_FIXTURE}\b",
        r"\blights?\s+on\b",
    )
    return any(re.search(pattern, lowered) for pattern in patterns)


def is_turn_room_light_off_request(message: str) -> bool:
    """
    Return whether the user wants the room BLE light turned off.

    Args:
        message: User message or prompt text.

    Returns:
        True when the message is an explicit off request.
    """
    lowered = " ".join(message.lower().split())
    patterns = (
        rf"\bturn\s+off\s+{_ROOM_LIGHT_FIXTURE}\b",
        r"\blights?\s+off\b",
    )
    return any(re.search(pattern, lowered) for pattern in patterns)


def is_set_room_light_request(message: str) -> bool:
    """
    Return whether the user wants to dim or change white tone on the room light.

    Args:
        message: User message or prompt text.

    Returns:
        True when the message adjusts the room light, not e.g. a story about a status light.
    """
    lowered = " ".join(message.lower().split())
    if not re.search(rf"\b{_ROOM_LIGHT_FIXTURE}\b", lowered):
        return False
    control_patterns = (
        rf"\bset\s+{_ROOM_LIGHT_FIXTURE}\b",
        r"\b(?:dim|brighten)\s+(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?(?:light|lamp)s?\b",
        r"\b(?:room\s+)?(?:light|lamp)\s+(?:to\s+)?\d+\s*%",
        r"\b\d+\s*%\s*brightness\b",
        r"\b(?:warm|cool)(?:er)?\s+(?:white\s+)?(?:room\s+)?(?:light|lamp)s?\b",
        r"\b(?:warmth|brightness)\b",
    )
    return any(re.search(pattern, lowered) for pattern in control_patterns)


def is_health_check_request(message: str) -> bool:
    """
    Return whether health check request.

    Args:
        message: User message or prompt text.

    Returns:
        True when the condition is met; otherwise false.
    """
    lowered = " ".join(message.lower().split())
    explicit_patterns = (
        r"\bcheck\s+(?:your|my)\s+health\b",
        r"\bhealth\s+check\b",
        r"\brun\s+(?:a\s+)?(?:health\s+)?diagnostics?\b",
        r"\bdiagnostics?\s+check\b",
        r"\bcheck\s+diagnostics?\b",
        r"\bcheck\s+yourself\b",
        r"\bself\s+check\b",
        r"\bsystem\s+check\b",
    )
    return any(re.search(pattern, lowered) for pattern in explicit_patterns)


def is_system_analysis_request(message: str) -> bool:
    """
    Return whether the user wants Nano's system analysis report.

    Args:
        message: User message or prompt text.

    Returns:
        True when the message requests system analysis.
    """
    lowered = " ".join(message.lower().split())
    return any(re.search(pattern, lowered) for pattern in SYSTEM_ANALYSIS_PATTERNS)


def is_internal_note_list_request(message: str) -> bool:
    """
    Return whether the user is asking about Nano's internal follow-up notes.

    Args:
        message: User message or prompt text.

    Returns:
        True when the message asks for internal notes.
    """
    lowered = " ".join(message.lower().split())
    return any(re.search(pattern, lowered) for pattern in INTERNAL_NOTE_LIST_PATTERNS)


def needs_wipe_confirmation(message: str) -> bool:
    """
    Return whether wipe confirmation.

    Args:
        message: User message or prompt text.

    Returns:
        True when the condition is met; otherwise false.
    """
    lowered = message.lower()
    return any(_contains_term(lowered, trigger) for trigger in WIPE_REQUEST_TRIGGERS) and any(
        _contains_term(lowered, trigger) for trigger in WIPE_TARGET_TRIGGERS
    )


def tool_matches_request(message: str, tool_name: str) -> bool:
    """
    Build tool metadata for matches request.

    Args:
        message: User message or prompt text.
        tool_name: Registered tool name.

    Returns:
        True when the condition is met; otherwise false.
    """
    from app.assistant.rules.tools import get_tool_rule
    from app.timers.parsing import (
        is_clear_all_timers_request,
        is_stopwatch_rename_request,
        is_stopwatch_start_request,
        is_stopwatch_stop_request,
        is_timer_cancel_request,
        is_timer_rename_request,
        is_timer_start_request,
        is_timer_status_request,
    )

    lowered = message.lower()
    rule = get_tool_rule(tool_name)
    if rule is None:
        return True
    if tool_name == "run_python" and re.search(r"\d+\s*[\+\-\*/]\s*\d+", lowered):
        return True
    if tool_name == "start_timer":
        return is_timer_start_request(message)
    if tool_name == "start_stopwatch":
        return is_stopwatch_start_request(message)
    if tool_name == "stop_stopwatches":
        return is_stopwatch_stop_request(message)
    if tool_name == "rename_timer":
        return is_timer_rename_request(message)
    if tool_name == "rename_stopwatch":
        return is_stopwatch_rename_request(message)
    if tool_name == "clear_all_timers":
        return is_clear_all_timers_request(message)
    if tool_name == "list_timers":
        return is_timer_status_request(message)
    if tool_name == "cancel_timers":
        return is_timer_cancel_request(message)
    if tool_name == "check_health":
        return is_health_check_request(message)
    if tool_name == "analyze_system":
        return is_system_analysis_request(message)
    if tool_name == "list_internal_notes":
        return is_internal_note_list_request(message)
    if tool_name == "read_google_drive_file":
        from app.integrations.google_drive.ids import extract_drive_file_reference

        return extract_drive_file_reference(message) is not None or any(
            keyword in lowered for keyword in rule.keywords
        )
    if tool_name == "turn_room_light_on":
        return is_turn_room_light_on_request(message)
    if tool_name == "turn_room_light_off":
        return is_turn_room_light_off_request(message)
    if tool_name == "set_room_light":
        return is_set_room_light_request(message)
    return any(keyword in lowered for keyword in rule.keywords)


def message_contains_drive_file_reference(message: str) -> bool:
    """
    Return whether the message includes a Google Drive file URL or ID (nano-ui Ask prefix).
    """
    from app.integrations.google_drive.ids import extract_drive_file_reference

    return extract_drive_file_reference(message) is not None


def message_matches_any_tool_intent(message: str) -> bool:
    """
    Return whether the message matches any registered tool intent.

    Args:
        message: User message or prompt text.

    Returns:
        True when any registered tool's keywords or intent rules match.
    """
    from app.tools.registry import list_tools

    return any(tool_matches_request(message, tool.name) for tool in list_tools())
