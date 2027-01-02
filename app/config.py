from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.drive_limits import (
    ASK_MAX_CHUNKS as DRIVE_ASK_MAX_CHUNKS,
)
from app.drive_limits import (
    MAX_EXPORT_BYTES as DRIVE_MAX_EXPORT_BYTES,
)
from app.drive_limits import (
    MAX_PDF_DOWNLOAD_BYTES as DRIVE_MAX_PDF_DOWNLOAD_BYTES,
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "Nano Core"
    app_env: str = "development"
    nano_version: str = ""
    database_url: str = "sqlite:///./data/nano_core.sqlite3"
    workspace_root: str = "."
    llm_provider: Literal["local", "auto", "ollama", "llama_cpp", "llama_cpp_server"] = "local"
    llm_model_path: str = "./models/qwen2.5-1.5b-instruct-q5_k_m.gguf"
    llm_base_url: str = "http://localhost:11434"
    llm_model: str = "local-assistant"
    llm_timeout_seconds: int = Field(default=60, ge=1)
    llm_context_size: int = Field(default=32768, ge=512)
    llm_max_tokens: int = Field(default=512, ge=1)
    llm_prompt_chars_per_token: int = Field(default=3, ge=2, le=8)
    llm_prompt_safety_tokens: int = Field(default=256, ge=64)
    llm_temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    voice_backend: Literal["glados"] = "glados"
    voice_glados_repo_path: str = "./vendor/GLaDOS-TTS"
    voice_sample_rate: int = Field(default=22050, ge=8000)
    chat_history_limit: int = Field(default=12, ge=0)
    timer_poll_interval_seconds: int = Field(default=30, ge=5)
    health_check_interval_seconds: int = Field(default=1800, ge=60)
    health_test_failure_enabled: bool = False
    health_test_failure_detail: str = "Intentional health-check failure for testing."
    database_size_warning_bytes: int = Field(default=50_000_000, ge=1)
    proactive_conversation_id: str = "agent-default"
    google_credentials_path: str = "./credentials.json"
    google_token_path: str = "./token.json"
    google_calendar_timezone: str = "Europe/Helsinki"
    google_calendar_ids: str = "primary"
    google_drive_max_export_bytes: int = Field(default=DRIVE_MAX_EXPORT_BYTES, ge=1)
    google_drive_max_pdf_download_bytes: int = Field(default=DRIVE_MAX_PDF_DOWNLOAD_BYTES, ge=1)
    google_drive_cache_dir: str = "./data/drive_context"
    google_drive_ask_chunk_chars: int = Field(default=3500, ge=500)
    google_drive_ask_chunk_overlap: int = Field(default=200, ge=0)
    google_drive_ask_max_chunks: int = Field(default=DRIVE_ASK_MAX_CHUNKS, ge=1)
    google_drive_ask_single_shot_chars: int = Field(default=6000, ge=500)
    google_drive_ask_reduce_max_chars: int = Field(default=14_000, ge=1000)
    google_drive_locale: Literal["fi", "en"] = "fi"
    google_drive_ask_summary_max_tokens: int = Field(default=768, ge=256)
    google_drive_ask_factual_temperature: float = Field(default=0.25, ge=0.0, le=1.0)
    google_drive_ask_question_focus: bool = True
    google_drive_ask_grounding: bool = True
    google_drive_cache_normalize_enabled: bool = False
    google_drive_cache_normalize_background: bool = False
    google_drive_ask_background: bool = True
    google_drive_cache_normalize_single_shot_chars: int = Field(default=6000, ge=500)
    google_drive_cache_normalize_chunk_chars: int = Field(default=3000, ge=500)
    google_drive_cache_normalize_chunk_overlap: int = Field(default=200, ge=0)
    google_drive_cache_normalize_max_chunks: int = Field(default=32, ge=1)
    google_drive_cache_normalize_max_tokens: int = Field(default=2048, ge=256)
    google_drive_cache_normalize_reduce_max_chars: int = Field(default=14_000, ge=1000)
    api_key: str = ""
    cors_allowed_origins: list[str] = Field(default_factory=list)
    auto_update_on_start: bool = False
    auto_update_branch: str = "main"
    auto_update_install: bool = False
    update_check_enabled: bool = False
    update_check_interval_seconds: int = Field(default=21600, ge=60)
    reboot_enabled: bool = False
    service_restart_enabled: bool = False
    service_unit_name: str = "nano-core"
    api_bind_host: str = "0.0.0.0"
    api_bind_port: int = Field(default=8080, ge=1, le=65535)
    voice_input_enabled: bool = False
    voice_input_device: str = ""
    voice_output_device: str = ""
    stt_backend: Literal["vosk"] = "vosk"
    stt_model_path: str = "./models/vosk-model-en-us-0.22-lgraph"
    voice_wake_phrase: str = "hey nano"
    voice_command_timeout_seconds: float = Field(default=5.0, ge=1.0)
    voice_playback_mode: Literal["local", "browser", "both"] = "both"
    weather_units: Literal["metric"] = "metric"
    weather_timeout_seconds: int = Field(default=10, ge=1)
    awox_bridge_enabled: bool = False
    awox_bridge_base_url: str = "http://127.0.0.1:8087"
    awox_bridge_api_key: str = ""
    awox_bridge_timeout_seconds: int = Field(default=30, ge=1)

    @field_validator("cors_allowed_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        if value is None or value == "":
            return []
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        if isinstance(value, list):
            return [str(origin).strip() for origin in value if str(origin).strip()]
        return []


@lru_cache
def get_settings() -> Settings:
    """
    Get settings.

    Returns:
        Settings result.
    """
    return Settings()


def drive_ask_grounding_enabled(settings: Settings | None = None) -> bool:
    """Whether Drive ask runs source-grounding checks (safe default if setting missing on old deploys)."""
    target = settings or get_settings()
    return bool(getattr(target, "google_drive_ask_grounding", True))
