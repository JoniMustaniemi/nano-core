from __future__ import annotations

import json
from typing import Any

from app.assistant.direct_tool_commands import ROOM_LIGHT_FAST_PATH_TOOLS
from app.assistant.response_source import ResponseSource, tool_error_source, tool_result_source
from app.assistant.tool_runner import ToolRunner
from app.llm.schemas import RoomLightUiState
from app.runtime.activity import activity
from app.runtime.room_light_ui_state import record_room_light_tool_success
from app.runtime.status_copy import failed_tool_title, ran_tool_title

_SILENT_TOOL_NAMES = frozenset({"rename_timer", "rename_stopwatch"})


def _room_light_tool_applied(tool_name: str, content: str) -> bool:
    normalized = " ".join(str(content or "").strip().lower().split())
    if tool_name == "turn_room_light_on":
        return normalized == "the room light is on."
    if tool_name == "turn_room_light_off":
        return normalized == "the room light is off."
    if tool_name == "set_room_light":
        return normalized.startswith("adjusted the room light")
    return False


class ToolExecutor:
    """
    Execute tools and return structured response sources.
    """

    def __init__(self, *, tool_runner: ToolRunner | None = None) -> None:
        """
        Initialize the tool executor.

        Args:
            tool_runner: Tool runner used to execute registered tools.
        """
        self.tool_runner = tool_runner or ToolRunner()

    def run(
        self,
        *,
        user_message: str,
        conversation_id: str,
        tool_name: str,
        args: dict[str, Any] | None = None,
    ) -> ResponseSource:
        """
        Execute a tool and return a structured response source.

        Args:
            user_message: Original user message.
            conversation_id: Conversation identifier.
            tool_name: Registered tool name.
            args: Tool argument dictionary.

        Returns:
            Tool result or error response source.
        """
        tool_args = args or {}
        result = self.tool_runner.execute(tool_name, tool_args)
        if result.ok:
            activity.log(
                title=ran_tool_title(tool_name),
                detail="Done.",
                source="assistant.tool_executor",
            )
        else:
            activity.log(
                title=failed_tool_title(tool_name),
                detail=_tool_failure_detail(result),
                source="assistant.tool_executor",
            )
        silent = (
            tool_name in _SILENT_TOOL_NAMES
            or (tool_name == "cancel_timers" and tool_args.get("timer_id") not in (None, ""))
            or (tool_name == "stop_stopwatches" and tool_args.get("stopwatch_id") not in (None, ""))
        )
        skip_enrichment = tool_name in ROOM_LIGHT_FAST_PATH_TOOLS
        room_light: RoomLightUiState | None = None
        if (
            result.ok
            and tool_name in ROOM_LIGHT_FAST_PATH_TOOLS
            and _room_light_tool_applied(tool_name, result.content)
        ):
            room_light = record_room_light_tool_success(tool_name, tool_args)
        if result.ok:
            return tool_result_source(
                user_message=user_message,
                facts="" if silent else result.content,
                tool_name=tool_name,
                conversation_id=conversation_id,
                persist=not silent,
                speak=not silent,
                skip_enrichment=skip_enrichment,
                room_light=room_light,
            )
        error_facts = _silent_tool_error_facts(result.content) if silent else result.content
        return tool_error_source(
            user_message=user_message,
            facts=error_facts,
            tool_name=tool_name,
            conversation_id=conversation_id,
            persist=not silent,
            speak=not silent,
            skip_enrichment=skip_enrichment,
        )


def _silent_tool_error_facts(content: str) -> str:
    if content.strip().startswith("{"):
        try:
            payload = json.loads(content)
        except json.JSONDecodeError:
            return content
        if isinstance(payload, dict):
            error = str(payload.get("error", "")).strip()
            if error:
                return error
    return content


def _tool_failure_detail(result: Any) -> str:
    if isinstance(result.content, str) and result.content.strip().startswith("{"):
        try:
            payload = json.loads(result.content)
        except json.JSONDecodeError:
            return "The tool reported a failure."
        if isinstance(payload, dict):
            error = str(payload.get("error", "")).strip()
            if error:
                return error
    return "The tool reported a failure."
