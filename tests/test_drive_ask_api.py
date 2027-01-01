from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.integrations.google_drive import (
    GoogleDriveAccessError,
    GoogleDriveAuthenticationError,
    GoogleDriveNotFoundError,
)
from app.integrations.google_drive.ask_jobs import reset_drive_ask_job
from app.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def isolated_drive_cache(tmp_path, monkeypatch: pytest.MonkeyPatch):
    cache_dir = tmp_path / "drive_context"
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("GOOGLE_DRIVE_CACHE_NORMALIZE_BACKGROUND", "false")
    get_settings.cache_clear()
    yield cache_dir
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def sync_drive_ask_background(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_DRIVE_ASK_BACKGROUND", "false")
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def clear_drive_ask_job() -> None:
    reset_drive_ask_job()
    yield
    reset_drive_ask_job()


@pytest.fixture
def mock_drive_ask(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    flow = MagicMock()
    flow.answer.return_value = "Summary from file."
    monkeypatch.setattr("app.api.drive._drive_ask_flow", flow)
    monkeypatch.setattr("app.api.chat._drive_ask_flow", flow)
    return flow


def test_post_drive_ask_success(
    client: TestClient,
    mock_drive_ask: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.api.drive.parse_drive_file_id",
        lambda _url: "abc123XYZ",
    )

    response = client.post(
        "/api/drive/ask",
        json={
            "file_url": "https://drive.google.com/file/d/abc123XYZ/view",
            "question": "What is this about?",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["content"] == "Summary from file."
    assert payload["speak"] is False
    mock_drive_ask.answer.assert_called_once_with(
        file_id="abc123XYZ",
        question="What is this about?",
    )


def test_post_drive_ask_invalid_search_url(client: TestClient) -> None:
    response = client.post(
        "/api/drive/ask",
        json={
            "file_url": "https://drive.google.com/drive/search?q=test",
            "question": "What is here?",
        },
    )
    assert response.status_code == 400
    detail = response.json()["detail"].lower()
    assert "drive" in detail or "tunnistetta" in detail


def test_post_drive_ask_auth_error(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flow = MagicMock()
    flow.answer.side_effect = GoogleDriveAuthenticationError("token.json is missing.")
    monkeypatch.setattr("app.api.drive._drive_ask_flow", flow)
    monkeypatch.setattr(
        "app.api.drive.parse_drive_file_id",
        lambda _url: "abc1234567890",
    )

    response = client.post(
        "/api/drive/ask",
        json={
            "file_url": "https://drive.google.com/file/d/abc1234567890/view",
            "question": "Summarize",
        },
    )
    assert response.status_code == 503
    assert "auth-google" in response.json()["detail"]


def test_post_drive_ask_not_found(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flow = MagicMock()
    flow.answer.side_effect = GoogleDriveNotFoundError("File not found.")
    monkeypatch.setattr("app.api.drive._drive_ask_flow", flow)
    monkeypatch.setattr(
        "app.api.drive.parse_drive_file_id",
        lambda _url: "missingfile1",
    )

    response = client.post(
        "/api/drive/ask",
        json={
            "file_url": "https://drive.google.com/file/d/missingfile1/view",
            "question": "Summarize",
        },
    )
    assert response.status_code == 404


def test_post_drive_ask_forbidden(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flow = MagicMock()
    flow.answer.side_effect = GoogleDriveAccessError("Access denied.")
    monkeypatch.setattr("app.api.drive._drive_ask_flow", flow)
    monkeypatch.setattr(
        "app.api.drive.parse_drive_file_id",
        lambda _url: "abc1234567890",
    )

    response = client.post(
        "/api/drive/ask",
        json={
            "file_url": "https://drive.google.com/file/d/abc1234567890/view",
            "question": "Summarize",
        },
    )
    assert response.status_code == 403


def test_post_chat_drive_ask_short_circuit(
    client: TestClient,
    mock_drive_ask: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    respond = MagicMock()
    monkeypatch.setattr(
        "app.assistant.service.AssistantService.respond",
        respond,
    )

    message = "https://drive.google.com/file/d/abc123XYZ/view\n\nMitä tässä sanotaan?"
    response = client.post("/api/chat", json={"message": message, "mode": "agent"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["content"] == "Summary from file."
    assert payload["speak"] is False
    respond.assert_not_called()


def test_post_chat_drive_search_url_no_agent(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    respond = MagicMock()
    monkeypatch.setattr(
        "app.assistant.service.AssistantService.respond",
        respond,
    )

    message = "https://drive.google.com/drive/search?q=test\n\nWhat is here?"
    response = client.post("/api/chat", json={"message": message, "mode": "agent"})
    assert response.status_code == 200
    content = response.json()["content"].lower()
    assert "drive" in content or "tiedosto" in content
    respond.assert_not_called()


def test_post_chat_unrelated_still_uses_assistant(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.llm.schemas import ChatResponse

    respond = MagicMock(return_value=ChatResponse(content="Hi.", speak=True))
    monkeypatch.setattr(
        "app.assistant.service.AssistantService.respond",
        respond,
    )

    response = client.post(
        "/api/chat",
        json={"message": "How are you?", "mode": "agent"},
    )
    assert response.status_code == 200
    respond.assert_called_once()


def test_post_drive_ask_llm_error_503(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.assistant.flows.drive_ask import DriveAskLlmError
    from app.integrations.google_drive.user_copy import drive_user_text

    flow = MagicMock()
    flow.answer_cached.side_effect = DriveAskLlmError(drive_user_text("llm_failure"))
    monkeypatch.setattr("app.api.drive._drive_ask_flow", flow)

    response = client.post(
        "/api/drive/ask",
        json={"question": "What?"},
    )
    assert response.status_code == 503
    assert response.json()["detail"] == drive_user_text("llm_failure")


def test_post_drive_ask_from_cache_only(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    flow = MagicMock()
    flow.answer_cached.return_value = "From cache."
    monkeypatch.setattr("app.api.drive._drive_ask_flow", flow)

    response = client.post(
        "/api/drive/ask",
        json={"question": "What is this?"},
    )
    assert response.status_code in {200, 404}
    if response.status_code == 200:
        flow.answer_cached.assert_called_once()


def test_get_drive_ask_status_idle(client: TestClient) -> None:
    response = client.get("/api/drive/ask")
    assert response.status_code == 200
    assert response.json()["status"] == "idle"


def test_post_drive_ask_background_pending(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    isolated_drive_cache,
) -> None:
    from unittest.mock import MagicMock

    from app.integrations.google_drive import replace_cache

    monkeypatch.setenv("GOOGLE_DRIVE_ASK_BACKGROUND", "true")
    get_settings.cache_clear()
    replace_cache(
        file_id="abc1234567890",
        name="Notes",
        mime_type="text/plain",
        content="hello",
        truncated=False,
    )
    monkeypatch.setattr(
        "app.integrations.google_drive.ask_jobs.run_background",
        lambda _fn, **_: MagicMock(),
    )

    response = client.post("/api/drive/ask", json={"question": "What is this?"})
    assert response.status_code == 202
    payload = response.json()
    assert payload["status"] == "pending"
    assert payload["question"] == "What is this?"
    assert payload.get("job_id")

    status = client.get("/api/drive/ask", params={"job_id": payload["job_id"]})
    body = status.json()
    assert body["status"] == "pending"
    assert body.get("phase") == "starting"


def test_post_drive_ask_background_completes(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    isolated_drive_cache,
) -> None:
    from app.integrations.google_drive import replace_cache

    monkeypatch.setenv("GOOGLE_DRIVE_ASK_BACKGROUND", "true")
    get_settings.cache_clear()
    replace_cache(
        file_id="abc1234567890",
        name="Notes",
        mime_type="text/plain",
        content="hello",
        truncated=False,
    )
    flow = MagicMock()
    flow.answer_cached.return_value = "Background answer."
    monkeypatch.setattr("app.api.drive._drive_ask_flow", flow)
    monkeypatch.setattr(
        "app.integrations.google_drive.ask_jobs.run_background",
        lambda fn, **_: fn(),
    )

    post = client.post("/api/drive/ask", json={"question": "Salary?"})
    assert post.status_code == 202

    job_id = post.json().get("job_id")
    poll = client.get("/api/drive/ask", params={"job_id": job_id})
    assert poll.status_code == 200
    body = poll.json()
    assert body["status"] == "ready"
    assert body["content"] == "Background answer."


def test_ask_job_persisted_on_disk(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    isolated_drive_cache,
) -> None:
    from app.integrations.google_drive import replace_cache

    monkeypatch.setenv("GOOGLE_DRIVE_ASK_BACKGROUND", "true")
    get_settings.cache_clear()
    replace_cache(
        file_id="abc1234567890",
        name="Notes",
        mime_type="text/plain",
        content="hello",
        truncated=False,
    )
    flow = MagicMock()
    flow.answer_cached.return_value = "Disk answer."
    monkeypatch.setattr("app.api.drive._drive_ask_flow", flow)
    monkeypatch.setattr(
        "app.integrations.google_drive.ask_jobs.run_background",
        lambda fn, **_: fn(),
    )

    post = client.post("/api/drive/ask", json={"question": "Q?"})
    assert post.status_code == 202
    job_path = isolated_drive_cache / "ask_job.json"
    assert job_path.is_file()

    reset_drive_ask_job()
    poll = client.get("/api/drive/ask", params={"job_id": post.json()["job_id"]})
    assert poll.json()["status"] == "idle"


def test_get_drive_ask_handler_exception_returns_503(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def boom(**_kwargs: object) -> object:
        raise RuntimeError("poll broke")

    monkeypatch.setattr("app.api.drive.read_drive_ask_job", boom)

    response = client.get("/api/drive/ask")
    assert response.status_code == 503
    assert response.json()["detail"]
