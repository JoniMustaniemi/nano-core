from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from googleapiclient.errors import HttpError

from app.integrations.google_drive import (
    DriveAgentMessageInvalidReference,
    DriveAgentMessageOk,
    GoogleDriveAuthenticationError,
    GoogleDriveBinaryNotSupportedError,
    GoogleDriveIdError,
    GoogleDriveNotFoundError,
    extract_drive_file_reference,
    format_file_content,
    format_file_metadata,
    parse_drive_agent_message,
    parse_drive_file_id,
    read_file_content,
)
from app.tools import get_tool


def test_parse_drive_file_id_accepts_bare_id() -> None:
    file_id = "1a2b3c4d5e6f7g8h9i0j"
    assert parse_drive_file_id(file_id) == file_id


def test_parse_drive_file_id_from_file_url() -> None:
    url = "https://drive.google.com/file/d/abc123XYZ/view?usp=sharing"
    assert parse_drive_file_id(url) == "abc123XYZ"


def test_parse_drive_file_id_from_spreadsheets_edit_url() -> None:
    file_id = "1t-pLnIYjSfCiJbO7jGLzjb4xxvElZ_IC6foemXfCKz8"
    url = f"https://docs.google.com/spreadsheets/d/{file_id}/edit?gid=2037511110#gid=2037511110"
    assert parse_drive_file_id(url) == file_id


def test_parse_drive_file_id_from_document_edit_url() -> None:
    url = "https://docs.google.com/document/d/docId123456/edit"
    assert parse_drive_file_id(url) == "docId123456"


def test_parse_drive_file_id_from_presentation_edit_url() -> None:
    url = "https://docs.google.com/presentation/d/slideId123456/edit"
    assert parse_drive_file_id(url) == "slideId123456"


def test_parse_drive_agent_message_spreadsheets_edit_url() -> None:
    file_id = "1t-pLnIYjSfCiJbO7jGLzjb4xxvElZ_IC6foemXfCKz8"
    url = f"https://docs.google.com/spreadsheets/d/{file_id}/edit?gid=1"
    parsed = parse_drive_agent_message(f"{url}\n\nwhat is this file about?")
    assert isinstance(parsed, DriveAgentMessageOk)
    assert parsed.file_id == file_id
    assert parsed.question == "what is this file about?"


def test_parse_drive_file_id_from_open_url() -> None:
    url = "https://drive.google.com/open?id=openId123456"
    assert parse_drive_file_id(url) == "openId123456"


def test_parse_drive_file_id_rejects_folder_url() -> None:
    url = "https://drive.google.com/drive/folders/folderId123"
    with pytest.raises(GoogleDriveIdError, match="folder"):
        parse_drive_file_id(url)


def test_extract_drive_file_reference_from_url_and_finnish_question() -> None:
    message = "https://drive.google.com/file/d/abc123XYZ/view?usp=sharing\n\nMitä tässä sanotaan?"
    assert extract_drive_file_reference(message) == "abc123XYZ"


def test_extract_drive_file_reference_from_bare_id_first_line() -> None:
    file_id = "abcdefghijklmnop"
    message = f"{file_id}\n\nMitä tässä sanotaan?"
    assert extract_drive_file_reference(message) == file_id


def test_extract_drive_file_reference_ignores_folder_first_line() -> None:
    message = "https://drive.google.com/drive/folders/folderId123\n\nMitä tässä sanotaan?"
    assert extract_drive_file_reference(message) is None


def test_extract_drive_file_reference_question_only() -> None:
    assert extract_drive_file_reference("Mitä tässä sanotaan?") is None


def test_parse_drive_agent_message_file_url_and_finnish_question() -> None:
    message = "https://drive.google.com/file/d/abc123XYZ/view\n\nMitä tässä sanotaan?"
    parsed = parse_drive_agent_message(message)
    assert isinstance(parsed, DriveAgentMessageOk)
    assert parsed.file_id == "abc123XYZ"
    assert parsed.question == "Mitä tässä sanotaan?"


def test_parse_drive_agent_message_bare_id() -> None:
    file_id = "abcdefghijklmnop"
    parsed = parse_drive_agent_message(f"{file_id}\n\nSummarize this.")
    assert isinstance(parsed, DriveAgentMessageOk)
    assert parsed.file_id == file_id
    assert parsed.question == "Summarize this."


def test_parse_drive_agent_message_search_url_invalid() -> None:
    message = "https://drive.google.com/drive/search?q=test\n\nWhat is here?"
    parsed = parse_drive_agent_message(message)
    assert isinstance(parsed, DriveAgentMessageInvalidReference)


def test_parse_drive_agent_message_folder_invalid() -> None:
    message = "https://drive.google.com/drive/folders/folderId123\n\nWhat is here?"
    parsed = parse_drive_agent_message(message)
    assert isinstance(parsed, DriveAgentMessageInvalidReference)


def test_parse_drive_agent_message_question_only_not_ask() -> None:
    assert parse_drive_agent_message("Mitä tässä sanotaan?") is None


def test_parse_drive_agent_message_unrelated_double_newline_not_ask() -> None:
    assert parse_drive_agent_message("Hello\n\nHow are you?") is None


def test_format_file_metadata() -> None:
    result = format_file_metadata(
        {"id": "abc", "name": "Notes", "mimeType": "text/plain", "size": 42}
    )
    assert "Notes" in result
    assert "text/plain" in result
    assert "42 bytes" in result


def test_format_file_content_truncated() -> None:
    result = format_file_content("Doc", "hello", truncated=True)
    assert "(truncated)" in result
    assert "Doc" in result


def test_read_file_content_exports_google_doc(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = MagicMock()
    service.files().get().execute.return_value = {
        "id": "doc1",
        "name": "My Doc",
        "mimeType": "application/vnd.google-apps.document",
    }
    monkeypatch.setattr(
        "app.integrations.google_drive.client.get_drive_service",
        lambda: service,
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.client._download_export",
        lambda _file_id, _mime, _limit: (b"exported text", False),
    )

    name, content, truncated = read_file_content("doc1")
    assert name == "My Doc"
    assert content == "exported text"
    assert truncated is False


def test_read_file_content_truncates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = MagicMock()
    service.files().get().execute.return_value = {
        "id": "doc1",
        "name": "My Doc",
        "mimeType": "application/vnd.google-apps.document",
    }
    monkeypatch.setattr(
        "app.integrations.google_drive.client.get_drive_service",
        lambda: service,
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.client._download_export",
        lambda _file_id, _mime, _limit: (b"abcdef", True),
    )

    _, content, truncated = read_file_content("doc1")
    assert truncated is True
    assert content == "abcdef"


def test_read_file_content_pdf(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = MagicMock()
    service.files().get().execute.return_value = {
        "id": "pdf1",
        "name": "Spec.pdf",
        "mimeType": "application/pdf",
    }
    monkeypatch.setattr(
        "app.integrations.google_drive.client.get_drive_service",
        lambda: service,
    )

    monkeypatch.setattr(
        "app.integrations.google_drive.pdf_export.read_pdf_text_from_drive",
        lambda _file_id: ("Spec.pdf", "Extracted PDF body", False),
    )

    name, content, truncated = read_file_content("pdf1")
    assert name == "Spec.pdf"
    assert content == "Extracted PDF body"
    assert truncated is False


def test_read_file_content_octet_stream_xml(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = MagicMock()
    service.files().get().execute.return_value = {
        "id": "xml1",
        "name": "config.xml",
        "mimeType": "application/octet-stream",
    }
    monkeypatch.setattr(
        "app.integrations.google_drive.client.get_drive_service",
        lambda: service,
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.client._download_media",
        lambda _file_id, _limit: (b"<root>ok</root>", False),
    )

    name, content, truncated = read_file_content("xml1")
    assert name == "config.xml"
    assert content == "<root>ok</root>"
    assert truncated is False


def test_read_file_content_docx(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = MagicMock()
    service.files().get().execute.return_value = {
        "id": "docx1",
        "name": "Brief.docx",
        "mimeType": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }
    monkeypatch.setattr(
        "app.integrations.google_drive.client.get_drive_service",
        lambda: service,
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.client._download_media",
        lambda _file_id, _limit: (b"docx-bytes", False),
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.client.extract_office_text",
        lambda _data, _mime: "Office body",
    )

    name, content, truncated = read_file_content("docx1")
    assert name == "Brief.docx"
    assert content == "Office body"
    assert truncated is False


def test_read_file_content_binary_unsupported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    service = MagicMock()
    service.files().get().execute.return_value = {
        "id": "bin1",
        "name": "photo.png",
        "mimeType": "image/png",
        "size": "100",
    }
    monkeypatch.setattr(
        "app.integrations.google_drive.client.get_drive_service",
        lambda: service,
    )

    with pytest.raises(GoogleDriveBinaryNotSupportedError):
        read_file_content("bin1")


def test_get_file_metadata_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    response = MagicMock(status=404)

    def raise_http(*_args: object, **_kwargs: object) -> None:
        raise HttpError(response, b"not found")

    service = MagicMock()
    service.files().get().execute.side_effect = raise_http
    monkeypatch.setattr(
        "app.integrations.google_drive.client.get_drive_service",
        lambda: service,
    )

    with pytest.raises(GoogleDriveNotFoundError):
        from app.integrations.google_drive import get_file_metadata

        get_file_metadata("missing")


def test_read_google_drive_file_tool_registered() -> None:
    tool = get_tool("read_google_drive_file")
    assert tool is not None
    assert tool.name == "read_google_drive_file"


def test_read_google_drive_file_tool_requires_id_or_url() -> None:
    tool = get_tool("read_google_drive_file")
    assert tool is not None
    result = tool.handler({})
    assert "file_id or url" in result.lower()


def test_read_google_drive_file_tool_auth_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tool = get_tool("read_google_drive_file")
    assert tool is not None

    def raise_auth(_file_id: str) -> tuple[str, str, bool]:
        raise GoogleDriveAuthenticationError("token.json is missing.")

    monkeypatch.setattr("app.tools.drive_tools.read_file_content", raise_auth)

    result = tool.handler({"file_id": "abc1234567890"})
    assert result == "token.json is missing."
