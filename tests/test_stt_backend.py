from __future__ import annotations

from types import SimpleNamespace

import app.voice.stt as stt_module
from app.voice.stt import SpeechToTextError, get_stt_backend, warm_stt


def test_get_stt_backend_returns_singleton(monkeypatch) -> None:
    get_stt_backend.cache_clear()
    instances: list[object] = []

    class FakeBackend:
        def transcribe_wav(self, wav_bytes: bytes) -> str:
            return "ok"

    def factory(_model_path: str) -> object:
        backend = FakeBackend()
        instances.append(backend)
        return backend

    monkeypatch.setattr(stt_module, "VoskSpeechToText", factory)
    monkeypatch.setattr(
        "app.config.get_settings",
        lambda: SimpleNamespace(stt_backend="vosk", stt_model_path="./models/fake"),
    )

    first = get_stt_backend()
    second = get_stt_backend()

    assert first is second
    assert len(instances) == 1
    get_stt_backend.cache_clear()


def test_warm_stt_skips_when_model_missing(monkeypatch, tmp_path) -> None:
    get_stt_backend.cache_clear()
    missing = tmp_path / "no-vosk-model"
    monkeypatch.setattr(
        "app.config.get_settings",
        lambda: SimpleNamespace(stt_backend="vosk", stt_model_path=str(missing)),
    )
    assert warm_stt() is False
    get_stt_backend.cache_clear()


def test_warm_stt_succeeds_when_silent_clip_has_no_speech(monkeypatch, tmp_path) -> None:
    get_stt_backend.cache_clear()
    model_dir = tmp_path / "vosk"
    model_dir.mkdir()

    class FakeBackend:
        def transcribe_wav(self, wav_bytes: bytes) -> str:
            raise SpeechToTextError("No speech detected in audio.")

    def factory(_model_path: str) -> object:
        return FakeBackend()

    monkeypatch.setattr(stt_module, "VoskSpeechToText", factory)
    monkeypatch.setattr(
        "app.config.get_settings",
        lambda: SimpleNamespace(stt_backend="vosk", stt_model_path=str(model_dir)),
    )

    assert warm_stt() is True
    get_stt_backend.cache_clear()
