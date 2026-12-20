from __future__ import annotations

from typing import Any, Literal

from app.assistant.orchestrator import AgentOrchestrator
from app.llm.schemas import ChatResponse
from app.runtime.activity import activity
from app.runtime.status_copy import (
    STANDBY_DETAIL_WAITING,
    THINKING_TITLE,
    choose_voice_transcribe_ack_response,
    choose_wake_ack_response,
)
from app.runtime.user_activity import user_activity


class AssistantService:
    def __init__(self, *, orchestrator: AgentOrchestrator | None = None) -> None:
        self.orchestrator = orchestrator or AgentOrchestrator()

    def respond(
        self,
        message: str,
        mode: Literal["chat", "agent"] = "agent",
        *,
        source: Literal["command"] | None = None,
        tool_id: str | None = None,
        arguments: dict[str, Any] | None = None,
    ) -> ChatResponse:
        conversation_id = "chat-default" if mode == "chat" else "default"
        content, speak, room_light = self.orchestrator.respond(
            message,
            conversation_id=conversation_id,
            mode=mode,
            source=source,
            tool_id=tool_id,
            arguments=arguments,
        )
        return ChatResponse(content=content, speak=speak, room_light=room_light)

    def wake_response(self) -> ChatResponse:
        user_activity.touch()
        content = choose_wake_ack_response()
        activity.standby(
            title=content,
            detail=STANDBY_DETAIL_WAITING,
            source="assistant.wake",
        )
        return ChatResponse(content=content)

    def transcribe_ack_response(self) -> ChatResponse:
        user_activity.touch()
        content = choose_voice_transcribe_ack_response()
        activity.standby(
            title=content,
            detail=THINKING_TITLE,
            source="assistant.transcribe_ack",
        )
        return ChatResponse(content=content)
