from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.api.chat import _assistant_respond_kwargs, _chat_request_field


class LegacyChatRequest(BaseModel):
    message: str = Field(min_length=1)
    mode: Literal["chat", "agent"] = "agent"


def test_chat_request_field_missing_on_legacy_model() -> None:
    request = LegacyChatRequest(message="Turn off the room light", mode="agent")
    assert _chat_request_field(request, "source") is None
    assert _chat_request_field(request, "tool_id") is None
    assert _assistant_respond_kwargs(request) == {"mode": "agent"}


def test_chat_request_field_reads_command_fields_when_present() -> None:
    from app.llm.schemas import ChatRequest

    request = ChatRequest(
        message="Set the room light",
        mode="agent",
        source="command",
        tool_id="set_room_light",
        arguments={"brightness": 40},
    )
    kwargs = _assistant_respond_kwargs(request)
    assert kwargs["mode"] == "agent"
    assert kwargs["source"] == "command"
    assert kwargs["tool_id"] == "set_room_light"
    assert kwargs["arguments"] == {"brightness": 40}
