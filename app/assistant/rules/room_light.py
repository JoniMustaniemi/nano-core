from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from app.common.spoken_numbers import replace_spoken_numbers
from app.home.light_catalog import (
    LightTargetAmbiguous,
    LightTargetResolved,
    list_light_fixtures,
    resolve_light_target,
)
from app.voice.transcript_normalize import normalize_light_stt

if TYPE_CHECKING:
    from app.assistant.agent_router import RouteDecision

_ROOM_LIGHT_FIXTURE = r"(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?(?:lighting|(?:light|lamp)s?)"
_LIGHT_DOMAIN_WORD = r"(?:lighting|lights?|lamps?)"
_LIGHT_TOPIC = rf"(?:{_ROOM_LIGHT_FIXTURE}|{_LIGHT_DOMAIN_WORD})"
_LIGHT_CONVERSATIONAL_LEAD_IN = (
    r"(?:let'?s|lets|can we|could we|can you|could you|please|how about|i want to|we should)\s+"
)
_LIGHT_CONTROL_VERBS = r"(?:change|alter|adjust|fix|modify|tweak|update)"
_LIGHT_DISCUSSION_ABOUT = r"(?:talk|chat|speak|think)\s+about"


_DIRECTIONAL_WARMTH_LEVEL = re.compile(
    r"\b(?:warm(?:er)?|cool(?:er)?)\b"
    r"(?:\s*(?:,|to|at|by))?"
    r"\s*"
    r"(\d{1,3})"
    r"\s*%?",
    re.IGNORECASE,
)

_WORD_WARMTH_NUMBERS = {
    "zero": 0,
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
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
    "hundred": 100,
}

_WORD_DIRECTIONAL_WARMTH = re.compile(
    r"\b(?:warm(?:er)?|cool(?:er)?)\b"
    r"(?:\s*(?:,|to|at|by))?"
    r"\s*"
    r"(" + "|".join(sorted(_WORD_WARMTH_NUMBERS, key=len, reverse=True)) + r")"
    r"\b",
    re.IGNORECASE,
)


def _clamp_percent(value: object) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = int(value)
    elif isinstance(value, str) and value.strip().isdigit():
        number = int(value.strip())
    else:
        return None
    return max(0, min(100, number))


def parse_light_level_args(message: str, *, follow_up: bool = False) -> dict[str, int]:
    """
    Extract brightness and warmth percentages from a light level adjustment message.

    When ``follow_up`` is true, the user is answering a light-intent clarification prompt,
    so pronoun phrases (``dim them``, ``make it brighter``) count without repeating ``light``.
    """
    lowered = replace_spoken_numbers(normalize_light_stt(message))
    args: dict[str, int] = {}

    directional_warmth = _DIRECTIONAL_WARMTH_LEVEL.search(lowered)
    if directional_warmth is not None:
        clamped = _clamp_percent(int(directional_warmth.group(1)))
        if clamped is not None:
            args["warmth"] = clamped

    if "warmth" not in args:
        word_directional = _WORD_DIRECTIONAL_WARMTH.search(lowered)
        if word_directional is not None:
            clamped = _clamp_percent(_WORD_WARMTH_NUMBERS.get(word_directional.group(1).lower()))
            if clamped is not None:
                args["warmth"] = clamped

    if "warmth" not in args:
        warmth_numeric_patterns = (
            r"\bwarmth\s+(?:to\s+)?(\d{1,3})\s*%?",
            r"\b(?:the\s+)?warm(?:th)?\s+to\s+(\d{1,3})\s*%?",
            r"\b(\d{1,3})\s*%\s*warmth\b",
            r"\bwarm(?:er)?\s+(?:to\s+)?(\d{1,3})\s*%?",
            r"\bcool(?:er)?\s+(?:to\s+)?(\d{1,3})\s*%?",
            r"\b(?:warm|cool)\s+(\d{1,3})\s*%?",
            r"\b(\d{1,3})\s*%\s*(?:warm|cool)\b",
            r"\btone\s+(?:to\s+)?(\d{1,3})\s*%?",
            r"\bwarm\s+white\s+(?:to\s+)?(\d{1,3})\s*%?",
        )
        for pattern in warmth_numeric_patterns:
            match = re.search(pattern, lowered)
            if match is not None:
                clamped = _clamp_percent(int(match.group(1)))
                if clamped is not None:
                    args["warmth"] = clamped
                break

    brightness_patterns = (
        r"\b(\d{1,3})\s*%\s*brightness\b",
        r"\bbrightness\s+(?:to\s+)?(\d{1,3})\s*%?",
        r"\bset\s+(?:the\s+)?brightness\s+to\s+(\d{1,3})\s*%?",
        r"\b(?:light|lamp)s?\s+to\s+(\d{1,3})\s*%",
        r"\blights?\s+to\s+(\d{1,3})\s*%",
        rf"\bset\s+{_ROOM_LIGHT_FIXTURE}\s+to\s+(\d{{1,3}})\s*%",
        r"\blighting\s+to\s+(\d{1,3})\s*%",
    )
    for pattern in brightness_patterns:
        match = re.search(pattern, lowered)
        if match is not None:
            clamped = _clamp_percent(int(match.group(1)))
            if clamped is not None:
                args["brightness"] = clamped
            break

    if "brightness" not in args:
        if re.search(
            rf"\bdim\s+(?:the\s+)?(?:(?:room|ceiling)\s+)?{_LIGHT_DOMAIN_WORD}\b",
            lowered,
        ):
            args["brightness"] = 25
        elif re.search(r"\b(?:increase|raise|brighten)\s+(?:the\s+)?brightness\b", lowered):
            args["brightness"] = 100

    if "warmth" not in args:
        lights_tone = re.search(
            r"\b(?:set|make|turn|adjust)?\s*(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?lights?\s+"
            r"(?:to\s+)?(?:a\s+)?(?:more\s+)?(warmer|warm(?:er)?|cooler|cool(?:er)?)\b",
            lowered,
        )
        if lights_tone is not None:
            args["warmth"] = 100 if lights_tone.group(1).lower().startswith("warm") else 0
        elif re.search(
            r"\b(?:warm|warmer)\s+(?:the\s+)?(?:(?:room|ceiling)\s+)?(?:light|lamp)s?\b",
            lowered,
        ):
            args["warmth"] = 100
        elif re.search(
            r"\b(?:cool|cooler)\s+(?:the\s+)?(?:(?:room|ceiling)\s+)?(?:light|lamp)s?\b",
            lowered,
        ):
            args["warmth"] = 0
        elif re.search(
            r"\bset\s+(?:the\s+)?light\s+(?:to\s+)?(?:a\s+)?(?:more\s+)?(warmer|warm(?:er)?|cooler|cool(?:er)?)\b",
            lowered,
        ):
            tone = re.search(
                r"\bset\s+(?:the\s+)?light\s+(?:to\s+)?(warmer|warm(?:er)?|cooler|cool(?:er)?)\b",
                lowered,
            )
            if tone is not None:
                args["warmth"] = 100 if tone.group(1).lower().startswith("warm") else 0
        elif re.search(
            r"\b(?:set|make)\s+(?:the\s+)?lights?\s+(?:to\s+)?(warmer|warm(?:er)?|cooler|cool(?:er)?)\b",
            lowered,
        ):
            tone = re.search(
                r"\b(?:set|make)\s+(?:the\s+)?lights?\s+(?:to\s+)?(warmer|warm(?:er)?|cooler|cool(?:er)?)\b",
                lowered,
            )
            if tone is not None:
                args["warmth"] = 100 if tone.group(1).lower().startswith("warm") else 0
        elif re.search(r"\bwarm(?:er)?\s+(?:white\s+)?(?:room\s+)?(?:light|lamp)s?\b", lowered):
            args["warmth"] = 100
        elif re.search(r"\bcool(?:er)?\s+(?:white\s+)?(?:room\s+)?(?:light|lamp)s?\b", lowered):
            args["warmth"] = 0
        elif re.search(r"^\s*(?:make it\s+)?(?:warmer|warm\s+white)\s*\.?$", lowered):
            args["warmth"] = 100
        elif re.search(r"^\s*(?:make it\s+)?(?:cooler|cool\s+white|coolness)\s*\.?$", lowered):
            args["warmth"] = 0
        elif (
            re.search(r"\bcool(?:er)?\b", lowered)
            and not _DIRECTIONAL_WARMTH_LEVEL.search(lowered)
            and not _WORD_DIRECTIONAL_WARMTH.search(lowered)
            and not re.search(rf"\b{_ROOM_LIGHT_FIXTURE}\b", lowered)
        ):
            args["warmth"] = 0
        elif re.search(r"\b(?:warmer|warmth)\b", lowered):
            if (
                not re.search(r"\bwarmth\s+\d", lowered)
                and not _DIRECTIONAL_WARMTH_LEVEL.search(lowered)
                and not _WORD_DIRECTIONAL_WARMTH.search(lowered)
            ):
                args["warmth"] = 100

    if follow_up:
        _apply_light_follow_up_level_heuristics(lowered, args)

    return args


def _apply_light_follow_up_level_heuristics(lowered: str, args: dict[str, int]) -> None:
    if "brightness" not in args:
        if re.search(
            r"\b(?:dim|dimmer)\s+(?:them|it|that)?\b|^\s*(?:dim|dimmer)\s*\.?$",
            lowered,
        ):
            args["brightness"] = 25
        elif re.search(
            r"\bmake\s+it\s+(?:dimmer|darker)\b|\bturn\s+(?:them|it)\s+down\b|\blower\b",
            lowered,
        ):
            args["brightness"] = 25
        elif re.search(
            r"\b(?:make\s+it\s+)?brighter\b|\bbrighten\b|"
            r"\bturn\s+(?:them|it)\s+up\b|^\s*brighter\s*\.?$",
            lowered,
        ):
            args["brightness"] = 75

    if "warmth" not in args:
        if re.search(
            r"\bmake\s+it\s+(?:warmer|warm)\b|^\s*(?:warmer|warm)\s*\.?$",
            lowered,
        ):
            args["warmth"] = 100
        elif re.search(
            r"\bmake\s+it\s+(?:cooler|cool)\b|^\s*(?:cooler|cool)\s*\.?$",
            lowered,
        ):
            args["warmth"] = 0


_FOLLOW_UP_TURN_OFF_PATTERNS: tuple[str, ...] = (
    r"\b(?:turn|switch|shut)\s+(?:them|it|that|the\s+lights?)?\s*off\b",
    r"\b(?:turn|switch)\s+off\b",
    r"\bkill\s+(?:the\s+)?lights?\b",
    r"\blights?\s+off\b",
    r"^\s*off\s*\.?$",
)

_FOLLOW_UP_TURN_ON_PATTERNS: tuple[str, ...] = (
    r"\b(?:turn|switch)\s+(?:them|it|that|the\s+lights?)?\s*on\b",
    r"\b(?:turn|switch)\s+on\b",
    r"\blights?\s+on\b",
    r"^\s*on\s*\.?$",
)


def parse_light_follow_up_turn_off(message: str) -> bool:
    """Whether a follow-up reply means turn the light off (flexible phrasing)."""
    lowered = replace_spoken_numbers(normalize_light_stt(message))
    lowered = " ".join(lowered.lower().split())
    return any(re.search(pattern, lowered) for pattern in _FOLLOW_UP_TURN_OFF_PATTERNS)


def parse_light_follow_up_turn_on(message: str) -> bool:
    """Whether a follow-up reply means turn the light on (flexible phrasing)."""
    lowered = replace_spoken_numbers(normalize_light_stt(message))
    lowered = " ".join(lowered.lower().split())
    return any(re.search(pattern, lowered) for pattern in _FOLLOW_UP_TURN_ON_PATTERNS)


@dataclass(frozen=True, slots=True)
class LightFollowUpCommand:
    tool_name: Literal["turn_room_light_on", "turn_room_light_off", "set_room_light"]
    tool_args: dict[str, Any]


def parse_light_follow_up_command(message: str) -> LightFollowUpCommand | None:
    """
    Map a reply after the light-intent clarification prompt to a concrete tool invocation.
    """
    if parse_light_follow_up_turn_off(message):
        return LightFollowUpCommand(tool_name="turn_room_light_off", tool_args={})
    if parse_light_follow_up_turn_on(message):
        return LightFollowUpCommand(tool_name="turn_room_light_on", tool_args={})

    level_args = parse_light_level_args(message, follow_up=True)
    if not level_args:
        return None

    target = resolve_light_target(message)
    tool_args: dict[str, Any] = dict(level_args)
    if isinstance(target, LightTargetResolved):
        tool_args["light_id"] = target.light_id
    else:
        fixtures = list_light_fixtures()
        if len(fixtures) == 1:
            tool_args["light_id"] = fixtures[0].id

    return LightFollowUpCommand(tool_name="set_room_light", tool_args=tool_args)


def parse_set_room_light_args(message: str) -> dict[str, int]:
    """Alias for parse_light_level_args (backward compatible)."""
    return parse_light_level_args(message)


def is_set_room_light_request(message: str) -> bool:
    """
    Return whether the user wants to dim or change white tone on a controllable light.
    """
    lowered = " ".join(message.lower().split())
    level_args = parse_light_level_args(message)
    if level_args:
        return True

    if not re.search(rf"\b{_ROOM_LIGHT_FIXTURE}\b", lowered):
        return False
    control_patterns = (
        rf"\b(?:set|satellite)\s+{_ROOM_LIGHT_FIXTURE}\b",
        rf"\b(?:dim|brighten)\s+(?:the\s+)?(?:room\s+)?(?:ceiling\s+)?{_LIGHT_DOMAIN_WORD}\b",
        rf"\b(?:room\s+)?{_LIGHT_DOMAIN_WORD}\s+(?:to\s+)?\d+\s*%",
        r"\b\d+\s*%\s*brightness\b",
        rf"\b(?:warm|cool)(?:er)?\s+(?:white\s+)?(?:room\s+)?{_LIGHT_DOMAIN_WORD}\b",
        r"\b(?:warmth|brightness)\b",
    )
    return any(re.search(pattern, lowered) for pattern in control_patterns)


_LIGHT_WORD = re.compile(rf"\b{_LIGHT_DOMAIN_WORD}\b", re.IGNORECASE)

_LIGHT_INTENT_CLARIFICATION = (
    "Tell me how to adjust the light: brightness, warmth, warmer, cooler, "
    "or say turn the light off."
)


def mentions_light_word(message: str) -> bool:
    """True when the utterance names lights, lamps, or lighting (not e.g. highlighting)."""
    lowered = " ".join(message.lower().split())
    return bool(_LIGHT_WORD.search(lowered))


def mentions_conversational_light_intent(message: str) -> bool:
    """
    True for conversational openers about room lighting (talk/discuss/adjust the lighting).
    """
    lowered = " ".join(message.lower().split())
    if not mentions_light_word(message):
        return False
    patterns = (
        rf"\b{_LIGHT_DISCUSSION_ABOUT}\s+{_LIGHT_TOPIC}\b",
        rf"(?:{_LIGHT_CONVERSATIONAL_LEAD_IN})?discuss(?:\s+about)?\s+{_LIGHT_TOPIC}\b",
        rf"(?:{_LIGHT_CONVERSATIONAL_LEAD_IN})?{_LIGHT_CONTROL_VERBS}\s+{_LIGHT_TOPIC}\b",
        rf"(?:{_LIGHT_CONVERSATIONAL_LEAD_IN}){_LIGHT_DISCUSSION_ABOUT}\s+{_LIGHT_TOPIC}\b",
    )
    return any(re.search(pattern, lowered) for pattern in patterns)


def is_actionable_light_request(message: str) -> bool:
    """True when the message is a concrete on/off/level light command."""
    from app.assistant.rules.intents import (
        is_turn_room_light_off_request,
        is_turn_room_light_on_request,
    )

    return (
        is_turn_room_light_on_request(message)
        or is_turn_room_light_off_request(message)
        or is_set_room_light_request(message)
    )


def needs_light_intent_clarification(message: str) -> bool:
    """
    True when the user mentioned a light but did not state a runnable light action.

    Pairs with the light STT context (``_PRIORITY_LIGHT``) so vague light talk routes
    to a follow-up prompt instead of the confused / no-protocol path.
    """
    lowered = " ".join(message.lower().split())
    if not mentions_light_word(message):
        return False
    if is_actionable_light_request(message):
        return False
    if mentions_conversational_light_intent(message):
        return True
    # Indicator / narrative mentions, not room-light control intent.
    if re.search(r"\bstatus\s+lights?\b", lowered):
        return False
    if re.search(r"\b(?:tell|write|read)\s+(?:me\s+)?(?:a\s+)?story\b", lowered):
        return False
    return True


def plan_light_intent_clarification_route(message: str) -> RouteDecision:
    """Ask how to adjust the light when the user's intent is underspecified."""
    from app.assistant.agent_router import RouteDecision

    _ = message
    return RouteDecision(mode="interaction", interaction="light_level")


def plan_set_room_light_route(message: str) -> RouteDecision:
    """
    Build a route decision for a set-light request (tool run or disambiguation prompt).
    """
    from app.assistant.agent_router import RouteDecision

    args: dict[str, Any] = dict(parse_light_level_args(message))
    target = resolve_light_target(message)
    if isinstance(target, LightTargetResolved):
        args["light_id"] = target.light_id
        return RouteDecision(
            mode="tool",
            tool_name="set_room_light",
            tool_args=args,
        )
    if isinstance(target, LightTargetAmbiguous):
        return RouteDecision(mode="interaction", interaction="light_target")
    return RouteDecision(mode="interaction", interaction="light_target")
