"""Server configuration, read from environment variables only (no hardcoded secrets)."""
from __future__ import annotations

import logging
import os
import secrets
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("freeai.config")

BACKEND_DIR = Path(__file__).resolve().parents[2]
REPO_DIR = BACKEND_DIR.parent


def _csv(name: str) -> list[str]:
    return [x.strip() for x in os.getenv(name, "").split(",") if x.strip()]


@dataclass(frozen=True)
class Settings:
    env: str
    database_url: str
    secret_key: str
    access_token_minutes: int
    data_dir: Path
    workers_config: Path
    models_config: Path
    workflows_dir: Path
    enabled_models: list[str]
    cors_origins: list[str]
    max_upload_mb: int
    rate_limit_per_minute: int
    max_active_jobs_per_user: int
    max_comfy_wait_seconds: int
    llm_base_url: str  # optional OpenAI-compatible endpoint for storyboards (e.g. a free/local one)
    llm_model: str
    llm_api_key: str
    ffmpeg_bin: str = "ffmpeg"
    ffprobe_bin: str = "ffprobe"
    allowed_image_types: tuple[str, ...] = field(default=("image/jpeg", "image/png", "image/webp"))


@lru_cache
def get_settings() -> Settings:
    env = os.getenv("FREEAI_ENV", "development")
    secret = os.getenv("FREEAI_SECRET_KEY", "")
    if not secret:
        if env == "production":
            raise RuntimeError("FREEAI_SECRET_KEY must be set in production")
        secret = secrets.token_urlsafe(48)
        log.warning("FREEAI_SECRET_KEY not set: using a random key, tokens reset on restart")
    data_dir = Path(os.getenv("FREEAI_DATA_DIR", str(BACKEND_DIR / "data"))).resolve()
    return Settings(
        env=env,
        database_url=os.getenv("FREEAI_DATABASE_URL", f"sqlite:///{data_dir}/freeai.db"),
        secret_key=secret,
        access_token_minutes=int(os.getenv("FREEAI_TOKEN_MINUTES", "10080")),
        data_dir=data_dir,
        workers_config=Path(os.getenv("FREEAI_WORKERS_CONFIG", str(BACKEND_DIR / "workers.json"))),
        models_config=Path(os.getenv("FREEAI_MODELS_CONFIG", str(BACKEND_DIR / "app/workflows/models.json"))),
        workflows_dir=Path(os.getenv("FREEAI_WORKFLOWS_DIR", str(BACKEND_DIR / "app/workflows"))),
        enabled_models=_csv("FREEAI_ENABLED_MODELS"),
        cors_origins=_csv("FREEAI_CORS_ORIGINS"),
        max_upload_mb=int(os.getenv("FREEAI_MAX_UPLOAD_MB", "10")),
        rate_limit_per_minute=int(os.getenv("FREEAI_RATE_LIMIT_PER_MINUTE", "240")),
        max_active_jobs_per_user=int(os.getenv("FREEAI_MAX_ACTIVE_JOBS", "2")),
        max_comfy_wait_seconds=int(os.getenv("FREEAI_COMFY_TIMEOUT_SECONDS", "1800")),
        llm_base_url=os.getenv("FREEAI_LLM_BASE_URL", ""),
        llm_model=os.getenv("FREEAI_LLM_MODEL", ""),
        llm_api_key=os.getenv("FREEAI_LLM_API_KEY", ""),
        ffmpeg_bin=os.getenv("FFMPEG_BIN", "ffmpeg"),
        ffprobe_bin=os.getenv("FFPROBE_BIN", "ffprobe"),
    )
