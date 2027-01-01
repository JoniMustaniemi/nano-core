from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query, Response
from googleapiclient.errors import HttpError
from pydantic import BaseModel, Field

from app.assistant.flows.drive_ask import DriveAskFlow, DriveAskLlmError
from app.config import get_settings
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
from app.integrations.google_drive.ask_jobs import (
    DriveAskJobSnapshot,
    read_drive_ask_job,
    schedule_drive_cached_ask,
)
from app.integrations.google_drive.cache_jobs import schedule_drive_cache_normalization
from app.integrations.google_drive.client import MIME_PDF
from app.integrations.google_drive.context_store import (
    DriveCacheMeta,
    DriveCacheMissingError,
    clear_cache,
    load_cache_meta,
    load_cache_raw_content,
    load_cache_text,
    replace_cache,
)
from app.integrations.google_drive.listing import (
    GoogleDriveFileNotInLibraryFolderError,
    GoogleDriveLibraryFolderNotFoundError,
    assert_file_in_library_folder,
    list_selectable_files,
)
from app.integrations.google_drive.mime_resolve import effective_mime_type
from app.integrations.google_drive.pdf_export import read_pdf_text_from_drive
from app.integrations.google_drive.text_files import GoogleDriveWriteError
from app.integrations.google_drive.user_copy import drive_http_detail, drive_user_text
from app.llm.schemas import ChatResponse

router = APIRouter(prefix="/drive", tags=["drive"])
logger = logging.getLogger(__name__)

_drive_ask_flow = DriveAskFlow()


class DriveFileMetadataResponse(BaseModel):
    id: str
    name: str
    mime_type: str
    size: int | None = None


class DriveLibraryFile(BaseModel):
    id: str
    name: str
    mime_type: str
    modified_time: str = ""


class DriveLibraryResponse(BaseModel):
    files: list[DriveLibraryFile]
    next_page_token: str | None = None


class DriveTextExportInfo(BaseModel):
    text_file_id: str
    text_file_name: str
    created: bool


class DriveCacheResponse(BaseModel):
    file_id: str
    name: str
    mime_type: str
    cached_at: str
    truncated: bool
    size: int | None = None
    normalization_applied: bool = False
    normalization_pending: bool = False
    normalization_error: str | None = None
    normalization_method: str | None = None
    normalization_phase: str | None = None
    normalization_step: int | None = None
    normalization_total: int | None = None
    text_export: DriveTextExportInfo | None = None


class DriveCachePutRequest(BaseModel):
    file_id: str = Field(min_length=1)


class DriveAskRequest(BaseModel):
    question: str = Field(min_length=1)
    file_url: str | None = None


class DriveAskStatusResponse(BaseModel):
    status: str
    question: str | None = None
    content: str | None = None
    detail: str | None = None
    job_id: int | None = None
    phase: str | None = None
    step: int | None = None
    total: int | None = None
    speak: bool = False


def _ask_status_response(snapshot: DriveAskJobSnapshot) -> DriveAskStatusResponse:
    job_id = snapshot.job_id or snapshot.generation or None
    return DriveAskStatusResponse(
        status=snapshot.status,
        question=snapshot.question,
        content=snapshot.content,
        detail=snapshot.detail,
        job_id=job_id if job_id else None,
        phase=snapshot.phase,
        step=snapshot.step,
        total=snapshot.total,
        speak=False,
    )


def _cache_response(
    meta: DriveCacheMeta,
    *,
    text_export: DriveTextExportInfo | None = None,
) -> DriveCacheResponse:
    return DriveCacheResponse(
        file_id=meta.file_id,
        name=meta.name,
        mime_type=meta.mime_type,
        cached_at=meta.cached_at,
        truncated=meta.truncated,
        size=meta.size,
        normalization_applied=meta.normalization_applied,
        normalization_pending=meta.normalization_pending,
        normalization_error=meta.normalization_error,
        normalization_method=meta.normalization_method,
        normalization_phase=meta.normalization_phase,
        normalization_step=meta.normalization_step,
        normalization_total=meta.normalization_total,
        text_export=text_export,
    )


def drive_error_to_http(exc: BaseException) -> HTTPException:
    detail = drive_http_detail(exc)
    if isinstance(exc, GoogleDriveAuthenticationError):
        return HTTPException(status_code=503, detail=detail)
    if isinstance(exc, GoogleDriveNotFoundError):
        return HTTPException(status_code=404, detail=detail)
    if isinstance(exc, GoogleDriveAccessError):
        return HTTPException(status_code=403, detail=detail)
    if isinstance(exc, GoogleDriveLibraryFolderNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, GoogleDriveFileNotInLibraryFolderError):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, GoogleDriveBinaryNotSupportedError):
        return HTTPException(status_code=415, detail=detail)
    if isinstance(exc, GoogleDriveWriteError):
        return HTTPException(status_code=403, detail=detail)
    if isinstance(exc, HttpError):
        return HTTPException(status_code=502, detail=detail)
    if isinstance(exc, GoogleDriveIdError):
        return HTTPException(status_code=400, detail=detail)
    if isinstance(exc, DriveCacheMissingError):
        return HTTPException(status_code=404, detail=detail)
    if isinstance(exc, DriveAskLlmError):
        return HTTPException(status_code=503, detail=detail)
    raise exc


@router.get("/library", response_model=DriveLibraryResponse)
def drive_library(
    page_token: str | None = None,
    page_size: int = 50,
) -> DriveLibraryResponse:
    try:
        result = list_selectable_files(page_size=page_size, page_token=page_token)
    except (
        GoogleDriveAuthenticationError,
        GoogleDriveNotFoundError,
        GoogleDriveAccessError,
        GoogleDriveLibraryFolderNotFoundError,
        HttpError,
    ) as exc:
        raise drive_error_to_http(exc) from exc

    files = [
        DriveLibraryFile(
            id=str(item["id"]),
            name=str(item["name"]),
            mime_type=str(item["mime_type"]),
            modified_time=str(item.get("modified_time") or ""),
        )
        for item in result.get("files", [])
    ]
    next_token = result.get("next_page_token")
    return DriveLibraryResponse(
        files=files,
        next_page_token=next_token if isinstance(next_token, str) else None,
    )


@router.get("/cache", response_model=DriveCacheResponse)
def get_drive_cache() -> DriveCacheResponse:
    try:
        meta = load_cache_meta()
    except DriveCacheMissingError as exc:
        raise drive_error_to_http(exc) from exc
    return _cache_response(meta)


@router.get("/cache/content")
def get_drive_cache_content() -> Response:
    try:
        meta = load_cache_meta()
        name, content, truncated = load_cache_text()
    except DriveCacheMissingError as exc:
        raise drive_error_to_http(exc) from exc

    headers: dict[str, str] = {
        "X-File-Name": name,
        "X-Char-Count": str(len(content)),
    }
    if truncated or meta.truncated:
        headers["X-Content-Truncated"] = "true"
    return Response(content=content, media_type="text/plain; charset=utf-8", headers=headers)


@router.get("/cache/raw-content")
def get_drive_cache_raw_content() -> Response:
    """Extracted text before LLM cache normalization (debug / compare to ``/cache/content``)."""
    try:
        meta = load_cache_meta()
        name, content, truncated = load_cache_raw_content()
    except DriveCacheMissingError as exc:
        raise drive_error_to_http(exc) from exc

    headers: dict[str, str] = {
        "X-File-Name": name,
        "X-Char-Count": str(len(content)),
        "X-Cache-Layer": "raw",
    }
    if truncated or meta.truncated:
        headers["X-Content-Truncated"] = "true"
    if meta.normalization_applied:
        headers["X-Normalization-Applied"] = "true"
    return Response(content=content, media_type="text/plain; charset=utf-8", headers=headers)


@router.put("/cache", response_model=DriveCacheResponse)
def put_drive_cache(request: DriveCachePutRequest) -> DriveCacheResponse:
    try:
        file_id = parse_drive_file_id(request.file_id)
    except GoogleDriveIdError:
        file_id = request.file_id.strip()

    try:
        assert_file_in_library_folder(file_id)
        metadata = get_file_metadata(file_id)
        mime_type = str(metadata.get("mimeType") or "")
        file_name = str(metadata.get("name") or file_id)
        resolved_mime = effective_mime_type(mime_type, file_name)
        if resolved_mime == MIME_PDF:
            name, content, truncated = read_pdf_text_from_drive(file_id)
        else:
            name, content, truncated = read_file_content(file_id)
    except (
        GoogleDriveAuthenticationError,
        GoogleDriveNotFoundError,
        GoogleDriveAccessError,
        GoogleDriveBinaryNotSupportedError,
        GoogleDriveFileNotInLibraryFolderError,
        GoogleDriveLibraryFolderNotFoundError,
        HttpError,
    ) as exc:
        raise drive_error_to_http(exc) from exc

    raw_content = content
    settings = get_settings()
    normalize_enabled = settings.google_drive_cache_normalize_enabled
    normalization_pending = normalize_enabled

    size_raw = metadata.get("size")
    size = int(size_raw) if isinstance(size_raw, int) else None
    meta = replace_cache(
        file_id=str(metadata.get("id") or file_id),
        name=name,
        mime_type=mime_type,
        content=raw_content,
        truncated=truncated,
        size=size,
        raw_content=raw_content,
        normalization_applied=False,
        normalization_pending=normalization_pending,
    )

    if normalize_enabled:
        schedule_drive_cache_normalization(
            file_id=meta.file_id,
            cached_at=meta.cached_at,
            name=name,
            raw_content=raw_content,
        )

    return _cache_response(load_cache_meta(), text_export=None)


@router.delete("/cache", status_code=204)
def delete_drive_cache() -> None:
    clear_cache()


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


class DrivePdfExportResponse(BaseModel):
    pdf_file_id: str
    pdf_name: str
    text_file_id: str
    text_file_name: str
    created: bool
    truncated: bool


@router.post("/files/{file_id}/export-txt")
def export_drive_pdf_as_txt(file_id: str) -> None:
    """Deprecated: PDF text is cached on the Pi only; Drive ``.txt`` sidecars are not created."""
    del file_id
    raise HTTPException(
        status_code=410,
        detail="Drive PDF text export to a .txt file is no longer available. "
        "Select the PDF in the library to cache text on the Pi.",
    )


@router.get("/ask", response_model=DriveAskStatusResponse)
def get_drive_ask_status(
    job_id: int | None = Query(default=None, ge=1),
) -> DriveAskStatusResponse:
    try:
        snapshot = read_drive_ask_job(job_id=job_id)
    except Exception as exc:
        logger.exception("GET /api/drive/ask failed")
        raise HTTPException(
            status_code=503,
            detail=drive_user_text("llm_failure") if not str(exc).strip() else str(exc),
        ) from exc
    return _ask_status_response(snapshot)


@router.post("/ask", response_model=None)
def ask_drive_file(
    request: DriveAskRequest,
    response: Response,
) -> ChatResponse | DriveAskStatusResponse:
    file_url = (request.file_url or "").strip()
    if file_url:
        try:
            file_id = parse_drive_file_id(file_url)
        except GoogleDriveIdError as exc:
            raise HTTPException(
                status_code=400,
                detail=drive_user_text("invalid_file_url"),
            ) from exc

        try:
            content = _drive_ask_flow.answer(file_id=file_id, question=request.question)
        except (
            GoogleDriveAuthenticationError,
            GoogleDriveNotFoundError,
            GoogleDriveAccessError,
            GoogleDriveBinaryNotSupportedError,
            HttpError,
            DriveAskLlmError,
        ) as exc:
            raise drive_error_to_http(exc) from exc
        return ChatResponse(content=content, speak=False)

    settings = get_settings()
    if settings.google_drive_ask_background:
        try:
            load_cache_meta()
            generation = schedule_drive_cached_ask(
                request.question,
                answer_cached=_drive_ask_flow.answer_cached,
            )
        except DriveCacheMissingError as exc:
            raise drive_error_to_http(exc) from exc
        except Exception as exc:
            logger.exception("POST /api/drive/ask failed")
            raise HTTPException(
                status_code=503,
                detail=str(exc) or drive_user_text("llm_failure"),
            ) from exc
        response.status_code = 202
        return DriveAskStatusResponse(
            status="pending",
            question=request.question.strip(),
            job_id=generation,
            speak=False,
        )

    try:
        content = _drive_ask_flow.answer_cached(request.question)
    except (DriveCacheMissingError, DriveAskLlmError) as exc:
        raise drive_error_to_http(exc) from exc
    except Exception as exc:
        logger.exception("POST /api/drive/ask (sync) failed")
        raise HTTPException(
            status_code=503,
            detail=str(exc) or drive_user_text("llm_failure"),
        ) from exc

    return ChatResponse(content=content, speak=False)
