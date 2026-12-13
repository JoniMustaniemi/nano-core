from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    mode: Literal["chat", "agent"] = "agent"
    source: Literal["command"] | None = None
    tool_id: str | None = None
    arguments: dict[str, Any] | None = None


class ChatResponse(BaseModel):
    content: str
    speak: bool = True
