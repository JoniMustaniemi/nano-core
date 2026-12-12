import tempfile
from pathlib import Path

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, create_engine

import app.memory.db as db
from app.assistant.pending import pending_interactions
from app.memory import models  # noqa: F401
from app.runtime.activity import activity
from app.runtime.boot_state import boot_store
from app.runtime.location import location_store


@pytest.fixture(autouse=True)
def isolated_db(monkeypatch: pytest.MonkeyPatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    monkeypatch.setattr(db, "engine", engine)
    monkeypatch.setattr("app.memory.db.engine", engine)
    monkeypatch.setattr("app.memory.db.get_engine", lambda: engine)
    yield
    engine.dispose()


def _clear_scheduled_timer_jobs() -> None:
    from app.scheduler.jobs import scheduler

    for job in list(scheduler.get_jobs()):
        if job.id.startswith("timer:"):
            scheduler.remove_job(job.id)


@pytest.fixture(autouse=True)
def reset_runtime_state() -> None:
    activity.reset()
    pending_interactions.reset()
    location_store.reset()
    boot_store.reset()
    _clear_scheduled_timer_jobs()


@pytest.fixture(autouse=True)
def disable_background_jobs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.main.register_jobs", lambda: None)
    monkeypatch.setattr("app.main.scheduler.start", lambda: None)
    monkeypatch.setattr("app.main.scheduler.shutdown", lambda wait=False: None)


@pytest.fixture(autouse=True)
def isolate_google_calendar_credentials(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    """Point Google Calendar auth files at empty temp paths so tests stay offline."""
    from app.config import get_settings

    credentials_dir = tmp_path_factory.mktemp("google-credentials")
    monkeypatch.setenv("GOOGLE_TOKEN_PATH", str(credentials_dir / "token.json"))
    monkeypatch.setenv("GOOGLE_CREDENTIALS_PATH", str(credentials_dir / "credentials.json"))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def isolate_api_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep API routes open in tests unless a case explicitly sets API_KEY."""
    from app.config import get_settings

    monkeypatch.delenv("API_KEY", raising=False)
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("VOICE_PLAYBACK_MODE", "browser")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def disable_drive_library_folder_scope(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep Drive API tests offline unless a case enables library folder scoping."""
    from app.config import get_settings
    from app.integrations.google_drive.listing import clear_library_folder_cache

    monkeypatch.setenv("GOOGLE_DRIVE_LIBRARY_FOLDER_NAME", "")
    monkeypatch.setenv("GOOGLE_DRIVE_LIBRARY_FOLDER_ID", "")
    get_settings.cache_clear()
    clear_library_folder_cache()
    yield
    get_settings.cache_clear()
    clear_library_folder_cache()


@pytest.fixture(autouse=True)
def stub_local_voice_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never play TTS on the host speaker during tests (default mode is both)."""
    from app.voice.output import get_voice_output

    get_voice_output.cache_clear()
    monkeypatch.setattr("app.voice.service._play_wav_bytes", lambda _data: None)
    yield
    get_voice_output.cache_clear()


@pytest.fixture
def api_client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        yield client


def pytest_configure(config) -> None:
    if config.option.basetemp is None:
        base = Path(tempfile.gettempdir()) / "nano-core-pytest"
        base.mkdir(exist_ok=True)
        config.option.basetemp = str(base)
