from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    mode: Literal["chat", "agent"] = "agent"
    source: Literal["command"] | None = None
    tool_id: str | None = None
    arguments: dict[str, Any] | None = None


class RoomLightUiState(BaseModel):
    on: bool | None = None
    brightness: int | None = Field(default=None, ge=0, le=100)
    warmth: int | None = Field(default=None, ge=0, le=100)


class ChatResponse(BaseModel):
    content: str
    speak: bool = True
    room_light: RoomLightUiState | None = None
