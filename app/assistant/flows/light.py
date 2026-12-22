from __future__ import annotations

from typing import Any

from app.assistant.light_level_fallback import (
    LIGHT_LEVEL_FALLBACK_ACTIONS,
    LIGHT_LEVEL_INVALID_BEFORE_BUTTONS,
    light_level_third_attempt_message,
)
from app.assistant.pending import PendingInteraction, pending_interactions
from app.assistant.response_source import (
    ResponseSource,
    confirmation_source,
    follow_up_source,
)
from app.assistant.rules import is_rejection_message
from app.assistant.rules.room_light import (
    _LIGHT_INTENT_CLARIFICATION,
    parse_light_follow_up_command,
    parse_light_level_args,
)
from app.assistant.tool_executor import ToolExecutor
from app.home.light_catalog import (
    LightTargetResolved,
    fixtures_matching_message,
    format_light_choice_prompt,
    list_light_fixtures,
    resolve_light_target,
)
from app.runtime.activity import activity
from app.runtime.status_copy import NEEDS_DETAIL_TITLE

_LIGHT_TARGET_DETAIL = "Waiting for which light to adjust."
_LIGHT_LEVEL_DETAIL = "Waiting for how to adjust the light."
_LIGHT_CANCELLED = "Light adjustment cancelled."


def clear_light_level_follow_up(conversation_id: str) -> None:
    """Drop light_level pending state (including invalid_attempts) after a resolved command."""
    pending = pending_interactions.get(conversation_id)
    if pending is not None and pending.kind == "light_level":
        pending_interactions.clear(conversation_id)


class LightInteractionHandler:
    """Handle light target disambiguation and light-intent follow-ups."""

    def __init__(self, *, tool_executor: ToolExecutor) -> None:
        self.tool_executor = tool_executor

    def start_level_clarification(
        self,
        *,
        conversation_id: str,
        user_message: str,
    ) -> ResponseSource:
        pending_interactions.set(
            conversation_id=conversation_id,
            kind="light_level",
            payload={"invalid_attempts": 0},
        )
        activity.standby(
            title=NEEDS_DETAIL_TITLE,
            detail=_LIGHT_LEVEL_DETAIL,
            source="assistant.flows.light",
        )
        return follow_up_source(
            user_message=user_message,
            facts=_LIGHT_INTENT_CLARIFICATION,
            conversation_id=conversation_id,
        )

    def handle_direct_request(
        self,
        *,
        message: str,
        conversation_id: str,
        user_message: str,
    ) -> ResponseSource | None:
        args = parse_light_level_args(message)
        target = resolve_light_target(message)
        if isinstance(target, LightTargetResolved):
            return self.tool_executor.run(
                user_message=user_message,
                conversation_id=conversation_id,
                tool_name="set_room_light",
                args={**args, "light_id": target.light_id},
            )
        candidate_ids = tuple(f.id for f in list_light_fixtures())
        return self._start_disambiguation(
            conversation_id=conversation_id,
            user_message=user_message,
            args=args,
            candidate_ids=candidate_ids,
        )

    def handle_pending(
        self,
        *,
        pending: PendingInteraction,
        message: str,
        conversation_id: str,
        user_message: str,
    ) -> ResponseSource | None:
        if pending.kind == "light_level":
            return self._handle_light_level_pending(
                message=message,
                conversation_id=conversation_id,
                user_message=user_message,
            )

        if pending.kind != "light_target":
            return None

        if is_rejection_message(message):
            pending_interactions.clear(conversation_id)
            return confirmation_source(
                user_message=user_message,
                facts=_LIGHT_CANCELLED,
                conversation_id=conversation_id,
            )

        payload = pending.payload
        args: dict[str, Any] = dict(payload.get("args") or {})
        candidate_ids: list[str] = list(payload.get("candidates") or [])
        matched = fixtures_matching_message(message)
        matched = tuple(f for f in matched if f.id in candidate_ids)

        light_id: str | None = None
        if len(matched) == 1:
            light_id = matched[0].id
        elif len(candidate_ids) == 1:
            light_id = candidate_ids[0]

        if light_id is None:
            prompt = format_light_choice_prompt(candidate_ids)
            return follow_up_source(
                user_message=user_message,
                facts=f"I did not catch that. {prompt}",
                conversation_id=conversation_id,
            )

        pending_interactions.clear(conversation_id)
        return self.tool_executor.run(
            user_message=user_message,
            conversation_id=conversation_id,
            tool_name="set_room_light",
            args={**args, "light_id": light_id},
        )

    def _handle_light_level_pending(
        self,
        *,
        message: str,
        conversation_id: str,
        user_message: str,
    ) -> ResponseSource:
        if is_rejection_message(message):
            pending_interactions.clear(conversation_id)
            return confirmation_source(
                user_message=user_message,
                facts=_LIGHT_CANCELLED,
                conversation_id=conversation_id,
            )

        pending = pending_interactions.get(conversation_id)
        payload = dict((pending.payload if pending else {}) or {})
        command = parse_light_follow_up_command(message)
        if command is None:
            invalid_attempts = int(payload.get("invalid_attempts", 0)) + 1
            payload["invalid_attempts"] = invalid_attempts
            pending_interactions.set(
                conversation_id=conversation_id,
                kind="light_level",
                payload=payload,
            )
            if invalid_attempts >= LIGHT_LEVEL_INVALID_BEFORE_BUTTONS:
                return follow_up_source(
                    user_message=user_message,
                    facts=light_level_third_attempt_message(),
                    conversation_id=conversation_id,
                    light_follow_up_actions=LIGHT_LEVEL_FALLBACK_ACTIONS,
                )
            return follow_up_source(
                user_message=user_message,
                facts=f"I did not catch that. {_LIGHT_INTENT_CLARIFICATION}",
                conversation_id=conversation_id,
            )

        clear_light_level_follow_up(conversation_id)
        return self.tool_executor.run(
            user_message=user_message,
            conversation_id=conversation_id,
            tool_name=command.tool_name,
            args=command.tool_args,
        )

    def _start_disambiguation(
        self,
        *,
        conversation_id: str,
        user_message: str,
        args: dict[str, Any],
        candidate_ids: tuple[str, ...],
    ) -> ResponseSource:
        pending_interactions.set(
            conversation_id=conversation_id,
            kind="light_target",
            payload={
                "operation": "set",
                "args": args,
                "candidates": list(candidate_ids),
            },
        )
        activity.standby(
            title=NEEDS_DETAIL_TITLE,
            detail=_LIGHT_TARGET_DETAIL,
            source="assistant.flows.light",
        )
        prompt = format_light_choice_prompt(candidate_ids)
        return follow_up_source(
            user_message=user_message,
            facts=prompt,
            conversation_id=conversation_id,
        )
