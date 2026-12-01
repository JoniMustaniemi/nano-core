from __future__ import annotations

from fastapi import APIRouter, HTTPException, Response
from googleapiclient.errors import HttpError
from pydantic import BaseModel, Field

from app.assistant.flows.drive_ask import DriveAskFlow
from app.integrations.google_drive import (
    GoogleDriveAccessError,
    GoogleDriveAuthenticationError,
    GoogleDriveBinaryNotSupportedError,
    GoogleDriveIdError,
    GoogleDriveNotFoundError,
    get_file_metadata,
    parse_drive_file_id,
    read_file_content,
)
from app.llm.schemas import ChatResponse

router = APIRouter(prefix="/drive", tags=["drive"])

_DRIVE_ASK_INVALID_FILE_URL_DETAIL = (
    "Could not parse a Google Drive file ID from that URL. "
    "Use a direct file link like https://drive.google.com/file/d/{id}/view or a file ID."
)

_drive_ask_flow = DriveAskFlow()


class DriveFileMetadataResponse(BaseModel):
    id: str
    name: str
    mime_type: str
    size: int | None = None


class DriveAskRequest(BaseModel):
    file_url: str = Field(min_length=1)
    question: str = Field(min_length=1)


def drive_error_to_http(exc: BaseException) -> HTTPException:
    if isinstance(exc, GoogleDriveAuthenticationError):
        return HTTPException(status_code=503, detail=str(exc))
    if isinstance(exc, GoogleDriveNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, GoogleDriveAccessError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, GoogleDriveBinaryNotSupportedError):
        return HTTPException(status_code=415, detail=str(exc))
    if isinstance(exc, HttpError):
        return HTTPException(
            status_code=502,
            detail=f"Google Drive API request failed: {exc}",
        )
    if isinstance(exc, GoogleDriveIdError):
        return HTTPException(status_code=400, detail=str(exc))
    raise exc


@router.get("/files/{file_id}", response_model=DriveFileMetadataResponse)
def read_drive_file_metadata(file_id: str) -> DriveFileMetadataResponse:
    try:
        metadata = get_file_metadata(file_id)
    except (
        GoogleDriveAuthenticationError,
        GoogleDriveNotFoundError,
        GoogleDriveAccessError,
        HttpError,
    ) as exc:
        raise drive_error_to_http(exc) from exc

    size = metadata.get("size")
    return DriveFileMetadataResponse(
        id=str(metadata.get("id") or file_id),
        name=str(metadata.get("name") or ""),
        mime_type=str(metadata.get("mimeType") or ""),
        size=int(size) if isinstance(size, int) else None,
    )


@router.get("/files/{file_id}/content")
def read_drive_file_content(file_id: str) -> Response:
    try:
        name, content, truncated = read_file_content(file_id)
    except (
        GoogleDriveAuthenticationError,
        GoogleDriveNotFoundError,
        GoogleDriveAccessError,
        GoogleDriveBinaryNotSupportedError,
        HttpError,
    ) as exc:
        raise drive_error_to_http(exc) from exc

    headers: dict[str, str] = {}
    if truncated:
        headers["X-Content-Truncated"] = "true"
    headers["X-File-Name"] = name
    return Response(content=content, media_type="text/plain; charset=utf-8", headers=headers)


@router.post("/ask", response_model=ChatResponse)
def ask_drive_file(request: DriveAskRequest) -> ChatResponse:
    try:
        file_id = parse_drive_file_id(request.file_url)
    except GoogleDriveIdError as exc:
        raise HTTPException(
            status_code=400,
            detail=_DRIVE_ASK_INVALID_FILE_URL_DETAIL,
        ) from exc

    try:
        content = _drive_ask_flow.answer(file_id=file_id, question=request.question)
    except (
        GoogleDriveAuthenticationError,
        GoogleDriveNotFoundError,
        GoogleDriveAccessError,
        GoogleDriveBinaryNotSupportedError,
        HttpError,
    ) as exc:
        raise drive_error_to_http(exc) from exc

    return ChatResponse(content=content, speak=False)
