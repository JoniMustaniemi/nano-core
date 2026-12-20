import logging
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from googleapiclient.errors import HttpError

from app.api.deps import get_assistant_service
from app.assistant.flows.drive_ask import (
    DriveAskFlow,
    DriveAskLlmError,
    drive_ask_user_message_for_error,
)
from app.assistant.service import AssistantService
from app.integrations.google_drive import (
    DriveAgentMessageInvalidReference,
    DriveAgentMessageOk,
    GoogleDriveAccessError,
    GoogleDriveAuthenticationError,
    GoogleDriveBinaryNotSupportedError,
    GoogleDriveNotFoundError,
    parse_drive_agent_message,
)
from app.integrations.google_drive.user_copy import drive_user_text
from app.llm.schemas import ChatRequest, ChatResponse
from app.runtime.activity import activity

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])

_CHAT_ERROR_MESSAGE = "Something went wrong while I was working on that. Please try again."

_drive_ask_flow = DriveAskFlow()

_COMMAND_FIELDS = ("source", "tool_id", "arguments")


def _chat_request_field(request: ChatRequest, name: str) -> Any:
    """Read optional command fast-path fields without assuming an upgraded ChatRequest model."""
    model_fields = getattr(type(request), "model_fields", None)
    if isinstance(model_fields, dict) and name not in model_fields:
        return None
    return getattr(request, name, None)


def _assistant_respond_kwargs(request: ChatRequest) -> dict[str, Any]:
    kwargs: dict[str, Any] = {"mode": request.mode}
    for name in _COMMAND_FIELDS:
        value = _chat_request_field(request, name)
        if value is not None:
            kwargs[name] = value
    return kwargs


def _assistant_respond(assistant: AssistantService, request: ChatRequest) -> ChatResponse:
    kwargs = _assistant_respond_kwargs(request)
    try:
        return assistant.respond(request.message, **kwargs)
    except TypeError:
        trimmed = {"mode": kwargs.get("mode", "agent")}
        if len(kwargs) > 1:
            return assistant.respond(request.message, **trimmed)
        raise


def _try_drive_agent_chat(message: str) -> ChatResponse | None:
    parsed = parse_drive_agent_message(message)
    if parsed is None:
        return None
    if isinstance(parsed, DriveAgentMessageInvalidReference):
        return ChatResponse(content=drive_user_text("invalid_reference_help"), speak=False)
    if not isinstance(parsed, DriveAgentMessageOk):
        return None
    try:
        content = _drive_ask_flow.answer(file_id=parsed.file_id, question=parsed.question)
    except (
        GoogleDriveAuthenticationError,
        GoogleDriveNotFoundError,
        GoogleDriveAccessError,
        GoogleDriveBinaryNotSupportedError,
        HttpError,
        DriveAskLlmError,
    ) as exc:
        return ChatResponse(content=drive_ask_user_message_for_error(exc), speak=False)
    return ChatResponse(content=content, speak=False)


@router.post("/chat", response_model=ChatResponse)
def chat(
    request: ChatRequest,
    assistant: AssistantService = Depends(get_assistant_service),  # noqa: B008
) -> ChatResponse | JSONResponse:
    """Handle chat input and return a response."""
    preview = request.message[:40]
    if len(request.message) > 40:
        preview = f"{preview}…"
    logger.info(
        "Chat accepted mode=%s message_len=%d preview=%r",
        request.mode,
        len(request.message),
        preview,
    )
    try:
        drive_reply = _try_drive_agent_chat(request.message)
        if drive_reply is not None:
            return drive_reply
        return _assistant_respond(assistant, request)
    except Exception:
        logger.exception("Chat request failed for mode=%s", request.mode)
        activity.release_to_idle(source="api.chat")
        return JSONResponse(
            status_code=500,
            content={
                "content": _CHAT_ERROR_MESSAGE,
                "speak": False,
            },
        )


@router.get("/chat/wake", response_model=ChatResponse)
def wake(assistant: AssistantService = Depends(get_assistant_service)) -> ChatResponse:  # noqa: B008
    """Return the wake acknowledgement."""
    return assistant.wake_response()


@router.get("/chat/transcribe-ack", response_model=ChatResponse)
def transcribe_ack(
    assistant: AssistantService = Depends(get_assistant_service),  # noqa: B008
) -> ChatResponse:
    """Return a short phrase while voice input is being transcribed."""
    return assistant.transcribe_ack_response()
